"""Speech engines behind one interface: real Sarvam, or a free mock for development.

    stt = engine.open_stt("hi")      # STT session; feed 16 kHz PCM, iterate events
    await engine.translate(text, "hi", "bn")
    async for pcm in engine.tts(text, "bn"): ...   # 24 kHz s16le chunks

Set SETU_MOCK=1 to use the mock (zero credits).
"""

import asyncio
import base64
import json
import logging
import os

import httpx
import numpy as np
import websockets

from setu import sarvam

MOCK = os.environ.get("SETU_MOCK") == "1"
log = logging.getLogger(__name__)


def translate_model(tgt: str) -> str:
    # From the day-1 spike: sarvam-translate gives fully native hi/bn (elders), mayura reads
    # better into English.
    return "mayura:v1" if tgt == "en" else "sarvam-translate:v1"


def other_model(tgt: str) -> str:
    """The second opinion when the names and numbers check fails."""
    return "sarvam-translate:v1" if translate_model(tgt) == "mayura:v1" else "mayura:v1"


_SILENCE_80MS = bytes(1280 * 2)    # 80 ms of 16 kHz s16le silence
# Short replies whose voice is kept on disk and replayed (see SarvamEngine.tts)
PHRASE_CHARS, PHRASE_WORDS = 40, 4


class SarvamSTT:
    """One realtime STT socket. Events: {"kind": "partial"|"final", "text": str}."""

    def __init__(self, lang: str):
        self.lang = lang
        self._cm = sarvam.stt_stream(lang, stream_type="fast", silence_ms=400)
        self._ws = None

    async def start(self):
        self._ws = await self._cm.__aenter__()

    async def send(self, pcm16k: bytes):
        await self._ws.send(pcm16k)

    async def flush(self):
        """Finalise the sentence now. The realtime API's {"event": "flush"} only works with
        endpointing=manual and is ignored under its default VAD endpointing, which finalises
        after silence_ms of silence. The browser stops sending audio once you go quiet, so the
        VAD might never hear that much: send it the silence instead (640 ms > 400 ms).
        Manual endpointing was tried (2026-12-25): finals came no sooner live, so not used."""
        for _ in range(8):
            await self._ws.send(_SILENCE_80MS)

    async def events(self):
        async for raw in self._ws:
            if isinstance(raw, bytes):
                continue
            m = json.loads(raw)
            ev = m.get("event")
            if ev == "transcript.partial" and m.get("text"):
                yield {"kind": "partial", "text": m["text"]}
            elif ev == "transcript.final" and m.get("text"):
                yield {"kind": "final", "text": m["text"]}
            elif ev == "error" and m.get("is_fatal"):
                raise RuntimeError(m.get("message"))
            elif ev == "session.end":
                return

    async def close(self):
        try:
            await self._ws.send(json.dumps({"event": "end"}))
        except Exception:
            pass
        await self._cm.__aexit__(None, None, None)


class _Voice:
    """One Bulbul streaming socket per language, reused sentence after sentence: opening one
    costs 0.2-0.3 s, which used to come before every piece of translated voice."""

    def __init__(self, lang: str, speaker: str | None = None):
        self.lang, self.speaker = lang, speaker
        self.lock = asyncio.Lock()
        self._cm = None
        self.ws = None

    async def open(self):
        if self.ws is None:
            self._cm = sarvam.tts_stream(self.lang, speaker=self.speaker)
            self.ws = await self._cm.__aenter__()

    async def reset(self):
        cm, self._cm, self.ws = self._cm, None, None
        if cm:
            try:
                await cm.__aexit__(None, None, None)
            except Exception:
                pass


class SarvamEngine:
    def __init__(self):
        self.http = httpx.AsyncClient()
        self._voices: dict[tuple[str, str | None], _Voice] = {}

    def _voice(self, lang: str, gender: str | None = None) -> _Voice:
        sp = sarvam.SPEAKERS.get(gender or "")
        return self._voices.setdefault((lang, sp), _Voice(lang, sp))

    async def prewarm_tts(self, lang: str, gender: str | None = None):
        """Open the voice socket before the first sentence needs it."""
        v = self._voice(lang, gender)
        if v.ws is None and not v.lock.locked():
            async with v.lock:
                try:
                    await v.open()
                except Exception as e:
                    log.warning("tts prewarm failed: %s", e)

    def open_stt(self, lang: str):
        return SarvamSTT(lang)

    async def translate(self, text: str, src: str, tgt: str, model: str | None = None,
                        gender: str | None = None) -> str:
        out, _ = await sarvam.translate(self.http, text, src, tgt, model or translate_model(tgt), gender)
        return out

    async def tts(self, text: str, lang: str, gender: str | None = None):
        """Voice for one sentence. Short replies ("ठीक है", "okay", "আচ্ছা") are kept on disk
        after the first time they are said, so the next time they play at once, with no Bulbul
        call; their translation is already cached the same way (sarvam.translate)."""
        sp = sarvam.SPEAKERS.get(gender or "") or sarvam.VOICES[lang]
        short = len(text) <= PHRASE_CHARS and len(text.split()) <= PHRASE_WORDS
        c = sarvam._cache("voice", {"text": text, "lang": lang, "speaker": sp, "pace": sarvam.TTS_PACE})
        if short and c.exists() and not sarvam.NO_CACHE:
            pcm = c.read_bytes()
            for i in range(0, len(pcm), 9600):          # 0.2 s pieces, like the live stream
                yield pcm[i:i + 9600]
            return
        got = []
        async for chunk in self._tts_live(text, lang, gender):
            if short:
                got.append(chunk)
            yield chunk
        if short and got:                               # only a sentence that finished cleanly
            c.parent.mkdir(parents=True, exist_ok=True)
            c.write_bytes(b"".join(got))

    async def _tts_live(self, text: str, lang: str, gender: str | None = None):
        """Stream one sentence of voice on the language's shared socket. A dead socket (idle
        timeout, network) is reopened once; a sentence left half-read is never resumed, the
        socket is dropped so its leftover audio can't leak into the next sentence."""
        v = self._voice(lang, gender)
        async with v.lock:
            for attempt in (0, 1):
                started = clean = False
                try:
                    await v.open()
                    await sarvam.tts_say(v.ws, text)
                    async for raw in v.ws:
                        m = json.loads(raw)
                        if m["type"] == "audio":
                            started = True
                            yield base64.b64decode(m["data"]["audio"])
                        elif m["type"] == "event" and m["data"].get("event_type") == "final":
                            clean = True
                            return
                        elif m["type"] == "error":
                            clean = True       # the server said why; the socket is still in step
                            raise RuntimeError(m["data"].get("message"))
                    raise ConnectionError("voice socket closed")
                except (ConnectionError, OSError, websockets.ConnectionClosed):
                    await v.reset()
                    if started or attempt:
                        raise
                finally:
                    if not clean and v.ws is not None:
                        await v.reset()


# ---------------------------------------------------------------------------
# Mock: plays canned sentences so the whole product runs without credits.

_CANNED = {
    "hi": ["दादी, डॉक्टर ने बोला है कि मंगलवार को छह बजे चेकअप है।",
           "मैं इस बार दिवाली पर कोलकाता नहीं आ पाऊँगा।"],
    "bn": ["দিদা, আমি পরশু সকাল দশটার ফ্লাইটে কলকাতা পৌঁছব।",
           "বাবা আজ ওষুধ খায়নি, তুমি একটু মনে করিয়ে দিও।"],
    "en": ["Please tell Dadu I will call him on Sunday evening, not Saturday.",
           "Riya got admission in Pune, her classes start on the third of January."],
}
_MOCK_TR = {
    ("hi", "en"): "Grandma, the doctor said the checkup is at six on Tuesday.",
    ("hi", "bn"): "দিদা, ডাক্তার বলেছেন মঙ্গলবার ছটায় চেকআপ।",
    ("bn", "en"): "Dida, I will reach Kolkata on the ten o'clock flight the day after tomorrow.",
    ("bn", "hi"): "दीदा, मैं परसों सुबह दस बजे की फ्लाइट से कोलकाता पहुँचूँगा।",
    ("en", "hi"): "कृपया दादू को बताइए कि मैं उन्हें रविवार शाम को फ़ोन करूँगा, शनिवार को नहीं।",
    ("en", "bn"): "দাদুকে বোলো আমি রবিবার সন্ধ্যায় ফোন করব, শনিবার নয়।",
}


class MockSTT:
    """Emits a canned sentence word by word while speech frames arrive."""

    def __init__(self, lang: str):
        self.lang = lang
        self._q: asyncio.Queue = asyncio.Queue()
        self._n = 0
        self._words: list[str] = []
        self._said = 0
        self._frames = 0

    async def start(self):
        pass

    async def send(self, pcm16k: bytes):
        if not self._words:
            self._words = _CANNED.get(self.lang, _CANNED["en"])[self._n % 2].split()
            self._said = 0
        self._frames += 1
        if self._frames % 4 == 0 and self._said < len(self._words):   # a word per ~320 ms
            self._said += 1
            await self._q.put({"kind": "partial", "text": " ".join(self._words[:self._said])})

    async def flush(self):
        if self._words:
            await asyncio.sleep(0.4)
            await self._q.put({"kind": "final", "text": " ".join(self._words)})
            self._words, self._n = [], self._n + 1

    async def events(self):
        while True:
            ev = await self._q.get()
            if ev is None:
                return
            yield ev

    async def close(self):
        await self._q.put(None)


class MockEngine:
    def open_stt(self, lang: str):
        return MockSTT(lang)

    async def prewarm_tts(self, lang: str, gender: str | None = None):
        pass

    async def translate(self, text: str, src: str, tgt: str, model: str | None = None, gender: str | None = None) -> str:
        """A piece of a canned sentence gets the matching share of its canned translation."""
        await asyncio.sleep(0.7)
        for i, sent in enumerate(_CANNED.get(src, [])):
            if (src, tgt, i) in _MOCK_TR or (i == 0 and (src, tgt) in _MOCK_TR):
                full = _MOCK_TR.get((src, tgt, i)) or _MOCK_TR[(src, tgt)]
            else:
                continue
            words, piece = sent.split(), text.split()
            for start in range(len(words) - len(piece) + 1):
                if words[start:start + len(piece)] == piece:
                    tw = full.split()
                    a = round(start / len(words) * len(tw))
                    b = round((start + len(piece)) / len(words) * len(tw))
                    return " ".join(tw[a:b])
        return f"[{tgt}] {text}"

    async def tts(self, text: str, lang: str, gender: str | None = None):
        # a soft two-tone chime per word, so the playback path is audible in dev
        await asyncio.sleep(0.28)
        rate = 24000
        for i, _ in enumerate(text.split()[:12]):
            t = np.arange(int(rate * 0.18)) / rate
            f = 440 if i % 2 == 0 else 550
            tone = (np.sin(2 * np.pi * f * t) * np.hanning(len(t)) * 2500).astype(np.int16)
            yield np.concatenate([tone, np.zeros(rate // 25, np.int16)]).tobytes()
            await asyncio.sleep(0.2)


def make_engine():
    return MockEngine() if MOCK else SarvamEngine()
