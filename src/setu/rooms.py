"""Rooms, participants and the per-speaker translation pipeline.

One asyncio process holds many rooms. Each room is independent, so rooms can be
spread over processes by room code (see docs/ARCHITECTURE.md).
"""

import asyncio
import json
import logging
import os
import secrets
import time
from dataclasses import dataclass, field

from fastapi import WebSocket

from setu import diary, guard, store
from setu.engines import MOCK, other_model
from setu.policy import Committer, same_words, sounds_finished
from setu.audio import FRAME_MS, Downsampler, mulaw_encode
from setu.sarvam import LANGS as _SARVAM_LANGS, PRICE

log = logging.getLogger("setu")

LANGS = tuple(_SARVAM_LANGS)      # every language a person can speak in a call
MAX_PEERS = 2                    # one-to-one calls
MAX_ROOMS = int(os.environ.get("SETU_MAX_ROOMS", "200"))
ROOM_BUDGET = float(os.environ.get("SETU_ROOM_BUDGET", "15"))   # credits per room
STT_IDLE_S = 20.0
EARLY = os.environ.get("SETU_EARLY", "1") == "1"    # translate pieces before the sentence ends
REVISE = os.environ.get("SETU_REVISE", "1") == "1"  # then retranslate the whole sentence once
SPECULATE = os.environ.get("SETU_SPECULATE", "0") == "1"  # translate at the pause; off: 1 hit in 10, live partials lag the audio
EARLY_END = os.environ.get("SETU_EARLY_END", "0") == "1"  # end at 240 ms if it sounds finished; off: never fired live
PIECE_DEADLINE = 2.5   # s an early piece may take to translate before it is skipped
LAST_DEADLINE = 6.0    # s for the rest of a sentence and its revision
ROOM_TTL_S = 15 * 60
CODE_ALPHABET = "abcdefghjkmnpqrstuvwxyz23456789"

_STOP = object()

# server -> client binary messages: [kind][speaker slot][payload]
AUDIO, VOICE = 1, 3             # mu-law 16 kHz call audio, translated voice (s16le 24 kHz)


@dataclass(eq=False)
class Peer:
    id: str
    name: str
    lang: str
    ws: WebSocket
    voice: bool = True
    gender: str | None = None   # "m" / "f": the translation's grammar and the voice it is read in
    slot: int = 0
    out: asyncio.Queue = field(default_factory=lambda: asyncio.Queue(maxsize=256))

    # How full a slow client's queue may get before each kind is dropped for it.
    # Call audio goes first; control messages and final captions never drop.
    _LIMITS = {"audio": 160, "droppable": 220}

    def send(self, msg: dict | bytes, droppable: bool = False, kind: str | None = None) -> None:
        """Queue a message for this client without ever blocking the room."""
        limit = self._LIMITS.get(kind or ("droppable" if droppable else ""), None)
        if limit is not None and self.out.qsize() >= limit:
            return
        try:
            self.out.put_nowait(msg)
        except asyncio.QueueFull:
            log.warning("peer %s too slow, disconnecting", self.id)
            asyncio.create_task(self.ws.close(code=1013))

    async def writer(self):
        while True:
            msg = await self.out.get()
            if isinstance(msg, bytes):
                await self.ws.send_bytes(msg)
            else:
                await self.ws.send_text(json.dumps(msg, ensure_ascii=False))

    def public(self) -> dict:
        return {"id": self.id, "name": self.name, "lang": self.lang, "slot": self.slot}


class Room:
    def __init__(self, code: str, engine):
        self.code = code
        self.engine = engine
        self.peers: dict[str, Peer] = {}
        self.pipes: dict[str, "SpeakerPipeline"] = {}
        self.spent = 0.0
        self.created = time.time()
        self.emptied_at: float | None = None
        self.transcript: list[dict] = []
        self.owner_id: int | None = None      # the account that started the call
        self.contact_id: int | None = None    # who they meant to call, if picked from their family

    # --- membership ---------------------------------------------------------
    def add(self, peer: Peer):
        used = {p.slot for p in self.peers.values()}
        peer.slot = next(i for i in range(MAX_PEERS) if i not in used)
        self.peers[peer.id] = peer
        self.pipes[peer.id] = SpeakerPipeline(self, peer)
        self.emptied_at = None
        peer.send({"type": "welcome", "you": peer.public(), "room": self.code,
                   "peers": [p.public() for p in self.peers.values() if p is not peer],
                   "budget": {"spent": round(self.spent, 2), "limit": ROOM_BUDGET}, "mock": MOCK})
        self.broadcast({"type": "peer_joined", "peer": peer.public()}, exclude=peer)
        self.prewarm()

    def prewarm(self):
        """Open the translated-voice socket for each listener now, so the first sentence
        doesn't wait for the connection."""
        for p in self.peers.values():
            for o in self.peers.values():
                if p.voice and o is not p and o.lang != p.lang:
                    asyncio.ensure_future(self.engine.prewarm_tts(p.lang, o.gender))

    async def remove(self, peer: Peer):
        self.peers.pop(peer.id, None)
        pipe = self.pipes.pop(peer.id, None)
        if pipe:
            await pipe.close()
        self.broadcast({"type": "peer_left", "id": peer.id})
        if not self.peers:
            self.emptied_at = time.time()
            if self.transcript:
                call_id = store.save_call(self.code, self.transcript, self.owner_id, self.contact_id)
                self.transcript = []
                if self.owner_id:   # summary and calendar items, in the background
                    asyncio.create_task(diary.summarise_quietly(call_id))

    def broadcast(self, msg: dict, exclude: Peer | None = None, droppable: bool = False):
        for p in self.peers.values():
            if p is not exclude:
                p.send(msg, droppable)

    def update(self, peer: Peer, lang: str | None, voice: bool | None):
        if lang in LANGS:
            peer.lang = lang
            self.pipes[peer.id].lang_changed()
        if voice is not None:
            peer.voice = bool(voice)
        self.broadcast({"type": "peer_updated", "peer": peer.public()})
        self.prewarm()

    # --- credits --------------------------------------------------------------
    def charge(self, credits: float) -> bool:
        """Count estimated spend for this room; False once over its budget."""
        if self.spent + credits > ROOM_BUDGET:
            if self.spent <= ROOM_BUDGET:
                self.spent = ROOM_BUDGET + 1e-9
                self.broadcast({"type": "notice", "level": "warn",
                                "text": "This room has used its translation budget."})
            return False
        self.spent += credits
        return True


class SpeakerPipeline:
    """Mic frames of one speaker -> STT -> translation per listener language -> captions/voice."""

    def __init__(self, room: Room, peer: Peer):
        self.room, self.peer = room, peer
        self.stt = None
        self._stt_q: asyncio.Queue = asyncio.Queue()
        self.down = Downsampler()
        self.utt = 0
        self._photos = 0
        self.last_frame = 0.0
        self._tasks: set[asyncio.Task] = set()
        self._commits: asyncio.Queue = asyncio.Queue()
        self._voice: dict[str, asyncio.Queue] = {}
        self.committer = Committer(peer.lang)
        self._t0: float | None = None             # first partial of the current sentence
        self._t_end: float | None = None          # browser said the speaker paused
        self._ends: dict[int, float] = {}         # utterance -> when its speech ended
        self._first_voice: dict[str, tuple[int, float]] = {}
        self._heard_until = 0.0     # when the listener finishes hearing my translated voice
        self._in_flight = 0         # pieces of mine still being translated (revisions not counted)
        self._voicing = False       # my translated voice is streaming to the listener right now
        self._will_revise: set[int] = set()
        self._pending_entry: dict[int, dict] = {}
        self._finals: dict[int, str] = {}
        self._partial = ""                        # latest partial transcript
        self._prev_final: tuple[str, float] | None = None   # last sentence, for corrections
        self._spec: dict | None = None            # translation started at the pause
        self._ended_early = False
        self.spec_stats = {"hit": 0, "miss": 0}
        self._spawn(self._commit_worker())
        self._spawn(self._idle_reaper())

    def _spawn(self, coro):
        t = asyncio.create_task(coro)
        self._tasks.add(t)
        t.add_done_callback(self._done)
        return t

    def _done(self, t: asyncio.Task):
        self._tasks.discard(t)
        if not t.cancelled() and t.exception():
            log.error("task %s died", t.get_coro().__qualname__, exc_info=t.exception())

    # --- input ----------------------------------------------------------------
    async def frame(self, pcm24k: bytes):
        """One 80 ms mic frame: relay it as call audio, and feed it to STT.
        The raw voice goes only to people who speak the same language; everyone else
        hears the translated voice instead. Never awaits the network, so a slow STT
        handshake can't stall the call."""
        pcm16k = self.down(pcm24k)
        same = [p for p in self.room.peers.values() if p is not self.peer and p.lang == self.peer.lang]
        if same:
            audio = bytes([AUDIO, self.peer.slot]) + mulaw_encode(pcm16k)
            for p in same:
                p.send(audio, kind="audio")
        if not self.room.charge(FRAME_MS / 60000 * PRICE["stt_min"]):
            return
        self.last_frame = time.monotonic()
        if self.stt is None:
            self.stt = self.room.engine.open_stt(self.peer.lang)
            self._stt_q = asyncio.Queue(maxsize=200)
            self._spawn(self._run_stt(self.stt, self._stt_q))
        try:
            self._stt_q.put_nowait(pcm16k)
        except asyncio.QueueFull:
            pass

    async def _run_stt(self, stt, q: asyncio.Queue):
        try:
            await stt.start()
        except Exception as e:
            log.exception("stt start failed")
            self.peer.send({"type": "notice", "level": "error", "text": f"Speech service: {e}"})
            if self.stt is stt:
                self.stt = None
            return
        self._spawn(self._read(stt))
        try:
            while True:
                item = await q.get()
                if item is _STOP:
                    return
                if item is None:
                    await stt.flush()
                else:
                    await stt.send(item)
        except Exception as e:
            log.warning("stt send stopped: %s", e)

    async def speech_end(self):
        """The browser's voice gate says the speaker stopped (400 ms of quiet): finalise now,
        don't wait for VAD. Skipped if the pause already ended the sentence."""
        if self._ended_early:
            self._ended_early = False
            return
        self._t_end = time.monotonic()
        if self.stt:
            self._stt_q.put_nowait(None)

    async def speech_pause(self):
        """240 ms of quiet, before the gate's 400 ms. Two ways to use the gap:
        - start translating what the last partial says will be left, so the translation is
          (nearly) ready when the final transcript lands; used only if the final agrees;
        - if the partial already sounds finished (a full stop, or a closing verb in Hindi or
          Bengali), end the sentence now instead of waiting the remaining 160 ms."""
        words = self._partial.split()
        if not words:
            return
        self._t_end = time.monotonic()
        rest = " ".join(words[self.committer.done:])
        if SPECULATE and rest.strip() and not self._spec:
            listener = next((p for p in self.room.peers.values() if p is not self.peer), None)
            targets = [listener.lang] if listener and listener.lang != self.peer.lang else []
            if targets:
                self._spec = {"rest": rest, "full": self._partial,
                              "rest_jobs": {t: self._spawn(self._translate(rest, t)) for t in targets},
                              "full_jobs": ({t: self._spawn(self._translate(self._partial, t)) for t in targets}
                                            if self.committer.done and REVISE else {})}
        if EARLY_END and len(words) >= 3 and sounds_finished(words[-1], self.peer.lang):
            self._ended_early = True
            if self.stt:
                self._stt_q.put_nowait(None)

    def speech_resume(self):
        """The speaker went on after a pause: the sentence wasn't over."""
        self._ended_early = False
        self._spec = None
        self._t_end = None

    def lang_changed(self):
        self.committer = Committer(self.peer.lang)
        self._spawn(self._close_stt())

    async def _close_stt(self):
        stt, self.stt = self.stt, None
        if stt:
            try:
                self._stt_q.put_nowait(_STOP)
            except asyncio.QueueFull:
                pass
            await stt.close()

    async def _idle_reaper(self):
        while True:
            await asyncio.sleep(5)
            if self.stt and time.monotonic() - self.last_frame > STT_IDLE_S:
                await self._close_stt()

    # --- STT events -----------------------------------------------------------
    async def _read(self, stt):
        try:
            async for ev in stt.events():
                if ev["kind"] == "partial":
                    self._partial = ev["text"]
                    self.room.broadcast(self._caption("partial", ev["text"]), droppable=True)
                    if self._t0 is None:
                        self._t0 = time.monotonic()
                    if EARLY:
                        listener = next((p for p in self.room.peers.values() if p is not self.peer), None)
                        for piece in self.committer.feed(ev["text"], listener.lang if listener else None):
                            self._enqueue(self.utt + 1, piece, last=False)
                else:
                    self.utt += 1
                    now = time.monotonic()
                    # speech end: the browser's voice gate, if it spoke up recently
                    t_end = self._t_end if self._t_end and now - self._t_end < 3 else now
                    self._t_end = self._t0 = None
                    self._ends[self.utt] = t_end
                    # the final source line goes out at once; translation queues behind it
                    self.room.broadcast(self._caption("final", ev["text"], self.utt))
                    early = len(self.committer.parts)
                    rest = self.committer.finish(ev["text"]) if EARLY else ev["text"]
                    self._finals[self.utt] = ev["text"]
                    # "...1.5 লাখ টাকা লাগবে।" then "না না, 2 লাখ।": speech-to-text often makes the
                    # correction its own sentence. Join it to the one before and keep the corrected
                    # value, so the caption and the call record say 2 lakh once.
                    joined = None
                    prev = self._prev_final
                    if prev and now - prev[1] < 10 and guard.opens_with_correction(ev["text"], self.peer.lang):
                        joined, changed = guard.self_correct(f"{prev[0]} {ev['text']}", self.peer.lang)
                        if changed:
                            self._finals[self.utt] = joined
                            for e in reversed(self.room.transcript[-4:]):
                                if e["speaker"] == self.peer.name and e["text"] == prev[0]:
                                    e["superseded"] = True
                                    break
                        else:
                            joined = None
                    self._prev_final = (ev["text"], now)
                    spec, self._spec, self._partial = self._spec, None, ""
                    if (early and REVISE) or joined:
                        self._will_revise.add(self.utt)
                    hit = bool(spec) and same_words(spec["rest"], rest)
                    if spec:
                        self.spec_stats["hit" if hit else "miss"] += 1
                        log.info("speculation %s: %r vs final %r", "hit" if hit else "miss", spec["rest"], rest)
                    self._enqueue(self.utt, rest, last=True, jobs=spec["rest_jobs"] if hit else None)
                    if early and REVISE:
                        reuse = spec["full_jobs"] if spec and spec["full_jobs"] and same_words(spec["full"], ev["text"]) else None
                        self._enqueue(self.utt, ev["text"], last=True, revise=True, jobs=reuse)
                    elif joined:
                        self._enqueue(self.utt, joined, last=True, revise=True)
                    self._voice_timing(self.utt)
        except Exception as e:
            log.warning("stt stream ended: %s", e)
        finally:
            if self.stt is stt:
                self.stt = None

    async def share_photo(self, text: str):
        """Text read off a photo the speaker shared (a prescription, a letter) goes to the other
        person like a sentence they said: shown, translated, and kept in the call's transcript.
        shortcut: translated as if written in the speaker's language; fine for one language, a
        prescription in English read by a Hindi speaker is still understood by the translator."""
        self._photos += 1
        utt = 1_000_000 + self._photos             # never meets a spoken utterance number
        self.room.broadcast({**self._caption("final", text, utt), "photo": True})
        listener = next((p for p in self.room.peers.values() if p is not self.peer), None)
        done = {}
        if listener and listener.lang != self.peer.lang:
            r = await self._translate(text, listener.lang)
            if r:
                done[listener.lang] = r[0]
                listener.send({"type": "caption", "stage": "translated", "speaker": self.peer.id, "utt": utt,
                               "src": self.peer.lang, "lang": listener.lang, "text": r[0], "original": text,
                               "complete": True, "photo": True})
        self.room.transcript.append({"t": time.time(), "speaker": self.peer.name, "lang": self.peer.lang,
                                     "text": text, "translations": done, "photo": True})

    def _caption(self, stage: str, original: str, utt: int | None = None) -> dict:
        return {"type": "caption", "stage": stage, "speaker": self.peer.id,
                "utt": self.utt + 1 if utt is None else utt,
                "src": self.peer.lang, "original": original}

    def _enqueue(self, utt: int, text: str, last: bool, revise: bool = False, jobs: dict | None = None):
        """Start translating a piece now, into every language someone listens in. Pieces still
        reach listeners in order (the commit worker awaits them in turn), but their API calls
        overlap, so a slow piece doesn't hold up the start of the next."""
        # one-to-one: the other person, if they're here and speak another language
        listener = next((p for p in self.room.peers.values() if p is not self.peer), None)
        targets = [listener.lang] if listener and listener.lang != self.peer.lang else []
        if jobs is None or set(jobs) != set(targets):
            jobs = {tgt: self._spawn(self._translate(text, tgt)) for tgt in targets if text.strip()}
        if jobs and not revise:
            self._in_flight += 1
            self._relay()
        self._commits.put_nowait((utt, text, jobs, last, revise))

    async def _translate(self, text: str, tgt: str) -> tuple[str, list[str]] | None:
        """Translate, then check names and numbers; on a problem, repair or ask the other model."""
        room, src = self.room, self.peer.lang
        text, took_back = guard.self_correct(text, src)   # "5 बजे, नहीं नहीं, 6 बजे" -> "6 बजे"
        if src == "en":
            text = guard.digit_times(text)    # "seven fifteen" otherwise comes out as 7:00 or 7:30
        cost = len(text) / 1000 * PRICE["translate_1k"]
        if not room.charge(cost):
            return None
        try:
            out = guard.tidy(await room.engine.translate(text, src, tgt, gender=self.peer.gender))
            out, fixed = guard.repair(text, src, out, tgt)
            problems = guard.check(text, src, out, tgt)
            if problems and room.charge(cost):
                alt = guard.tidy(await room.engine.translate(text, src, tgt, model=other_model(tgt),
                                                             gender=self.peer.gender))
                alt, fixed2 = guard.repair(text, src, alt, tgt)
                left = guard.check(text, src, alt, tgt)
                log.info("guard %s->%s %s | alt left %s", src, tgt, problems, left)
                if len(left) < len(problems):
                    out, fixed, problems = alt, fixed + fixed2 + [p for p in problems if p not in left], left
            if took_back:
                fixed = fixed + ["self-correction"]
            return guard.indian_grouping(out, tgt), fixed
        except Exception as e:
            log.warning("translate failed: %s", e)
            return None

    async def _commit_worker(self):
        """Deliver translated pieces in order: captions at once, voice to its own queue.

        Per sentence: early pieces (last=False), then the rest after the final transcript
        (last=True), then maybe the whole sentence retranslated (revise=True), which replaces
        the joined pieces on screen and in the transcript but is not spoken again."""
        acc: dict[tuple[int, str], list[str]] = {}
        while True:
            utt, text, jobs, last, revise = await self._commits.get()
            done: dict[str, str] = {}
            for tgt, job in jobs.items():
                # Pieces go out in order, so one slow request would hold up the whole sentence
                # (seen live: a fragment sarvam-translate rambled on for 9 s+). An early piece
                # that misses its deadline is dropped; the whole-sentence revision covers it.
                try:
                    res = await asyncio.wait_for(job, LAST_DEADLINE if last else PIECE_DEADLINE)
                except asyncio.TimeoutError:
                    log.warning("translation of %r took too long, dropped", text)
                    res = None
                if res is None:
                    continue
                out, fixed = res
                if revise:
                    full = out
                else:
                    acc.setdefault((utt, tgt), []).append(out)
                    full = " ".join(acc[(utt, tgt)])
                    self._speak(utt, tgt, out)
                done[tgt] = full
                self._send_translation(utt, tgt, full, self._finals.get(utt, text) if last else None,
                                       last, revise, fixed)
            if jobs and not revise:
                self._in_flight = max(0, self._in_flight - 1)
                self._relay()
            if not last:
                continue
            if not revise:
                # pieces committed early with nothing left over: close those captions too
                for (u, tgt), parts in acc.items():
                    if u == utt and tgt not in done:
                        done[tgt] = " ".join(parts)
                        self._send_translation(utt, tgt, done[tgt], None, True, False, [])
            if revise or utt not in self._will_revise:
                self._will_revise.discard(utt)
                prev = self._pending_entry.pop(utt, {})
                if done or prev:
                    self.room.transcript.append({
                        "t": time.time(), "speaker": self.peer.name, "lang": self.peer.lang,
                        "text": self._finals.pop(utt, text), "translations": {**prev, **done}})
                for k in [k for k in acc if k[0] == utt]:
                    del acc[k]
                self._ends.pop(utt - 20, None)
            else:
                self._pending_entry[utt] = done

    def _send_translation(self, utt: int, tgt: str, full: str, original: str | None,
                          complete: bool, revised: bool, fixed: list[str]):
        msg = {"type": "caption", "stage": "translated", "speaker": self.peer.id, "utt": utt,
               "src": self.peer.lang, "lang": tgt, "text": full, "complete": complete}
        if original is not None and not revised:
            msg["original"] = original
        if revised:
            msg["revised"] = True
        if fixed:
            msg["fixed"] = fixed
        t_end = self._ends.get(utt)
        if complete and not revised and t_end:
            msg["ms"] = int((time.monotonic() - t_end) * 1000)
        for p in self.room.peers.values():
            if p is not self.peer and p.lang == tgt:
                p.send(msg)

    # --- voice ----------------------------------------------------------------
    def _speak(self, utt: int, tgt: str, text: str):
        if not any(p is not self.peer and p.lang == tgt and p.voice for p in self.room.peers.values()):
            return
        if tgt not in self._voice:
            self._voice[tgt] = asyncio.Queue()
            self._spawn(self._voice_worker(tgt))
        self._voice[tgt].put_nowait((utt, guard.spoken_times(text, tgt)))   # "7:15" -> "सवा सात बजे"

    def _voice_listener(self) -> bool:
        """Someone in another language hears my translated voice."""
        return any(p is not self.peer and p.lang != self.peer.lang and p.voice for p in self.room.peers.values())

    def _relay(self):
        """Tell me where my words are for the other person, so I wait instead of talking over
        them. Both can be true at once: they hear an early piece while the next is translated."""
        if self._voice_listener():
            left = self._heard_until - time.monotonic()
            self.peer.send({"type": "relay", "translating": self._in_flight > 0,
                            "hearing": self._voicing, "ms": max(0, int(left * 1000))})

    def _voice_timing(self, utt: int):
        """Voice that began before the speaker stopped: now that the end is known, say by how much."""
        t_end = self._ends.get(utt)
        for tgt, t in list(self._first_voice.items()):
            if t[0] == utt and t_end:
                self._send_voice_start(tgt, utt, int((t[1] - t_end) * 1000))

    def _send_voice_start(self, tgt: str, utt: int, ms: int | None):
        for p in self.room.peers.values():
            if p is not self.peer and p.lang == tgt and p.voice:
                p.send({"type": "voice_start", "speaker": self.peer.id, "utt": utt, "ms": ms})

    async def _voice_worker(self, tgt: str):
        """Pieces are spoken back to back, so an early piece fills the time the next one takes."""
        room, q = self.room, self._voice[tgt]
        header = bytes([VOICE, self.peer.slot])
        while True:
            utt, out = await q.get()
            if q.qsize() > 6:   # fell far behind: skip stale pieces, captions already have them
                continue
            if not room.charge(len(out) / 1000 * PRICE["tts_v3_1k"]):
                continue
            first = self._first_voice.get(tgt, (None,))[0] != utt
            try:
                async for pcm in room.engine.tts(out, tgt, self.peer.gender):
                    if first:
                        first = False
                        now = time.monotonic()
                        self._first_voice[tgt] = (utt, now)
                        t_end = self._ends.get(utt)
                        self._send_voice_start(tgt, utt, int((now - t_end) * 1000) if t_end else None)
                    sent = False
                    for p in room.peers.values():
                        if p is not self.peer and p.lang == tgt and p.voice:
                            p.send(header + pcm, kind="audio")
                            sent = True
                    if sent:   # 24 kHz s16le: the listener plays these back to back
                        now = time.monotonic()
                        self._heard_until = max(now, self._heard_until) + len(pcm) / 48000
                        if not self._voicing:
                            self._voicing = True
                            self._relay()
            except Exception as e:
                log.warning("tts failed: %s", e)
            if self._voicing and q.empty():     # back-to-back pieces count as one stretch
                self._voicing = False
                self._relay()                   # ms: what is still left to play on their side

    async def close(self):
        await self._close_stt()
        for t in list(self._tasks):
            t.cancel()


class Hub:
    def __init__(self, engine):
        self.engine = engine
        self.rooms: dict[str, Room] = {}

    def create(self, owner_id: int | None = None, contact_id: int | None = None) -> Room:
        self.gc()
        if len(self.rooms) >= MAX_ROOMS:
            raise RuntimeError("server is full")
        while True:
            code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(3)) + "-" + \
                   "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
            if code not in self.rooms:
                break
        room = self.rooms[code] = Room(code, self.engine)
        room.owner_id, room.contact_id = owner_id, contact_id
        room.emptied_at = time.time()
        return room

    def get(self, code: str) -> Room | None:
        return self.rooms.get(code)

    def gc(self):
        now = time.time()
        for code, r in list(self.rooms.items()):
            if not r.peers and r.emptied_at and now - r.emptied_at > ROOM_TTL_S:
                del self.rooms[code]

    def stats(self) -> dict:
        return {"rooms": len(self.rooms),
                "peers": sum(len(r.peers) for r in self.rooms.values()),
                "active_stt": sum(1 for r in self.rooms.values()
                                  for p in r.pipes.values() if p.stt)}
