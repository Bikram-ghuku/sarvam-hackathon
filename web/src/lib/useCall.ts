"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { api, BASE, wsBase } from "./api";
import { Mic, StreamPlayer, mulawToFloat, pcm16ToFloat } from "./audio";
import type { Lang } from "./langs";

export type Peer = { id: string; name: string; lang: Lang; slot: number };

/** generated: voiced by Bulbul from a translated sentence, for languages we have no recordings of. */
export type TestClip = { id: string; lang: Lang; text: string; url: string; seconds: number; generated?: boolean };

export type Caption = {
  key: string;
  speaker: string;
  utt: number;
  src: Lang;
  original: string;
  stage: "partial" | "final" | "translated";
  text?: string;       // in my language
  lang?: Lang;
  ms?: number;         // speech end -> translated text
  voiceMs?: number;    // speech end -> first translated audio; negative: began before the end
  complete?: boolean;  // false while pieces of a sentence are still arriving
  fixed?: string[];
  photo?: boolean;     // text read off a shared photo (Sarvam Document AI)
  at: number;
};

type Status = "connecting" | "live" | "ended" | "error";

/** Where my words are for the other person. Both can hold at once: they hear an early piece
 *  while the next one is still being translated. */
export type Relay = { translating: boolean; hearing: boolean; at: number; until: number };

const MAX_CAPTIONS = 40;
const DUCK = 0.15;               // original voice level while its translation is read aloud
// binary kinds, both directions: [kind][slot?][payload]
const AUDIO = 1, VOICE = 3;
const MAX_BUFFERED = 256 * 1024;   // skip mic frames while the socket is still sending older data

export function useCall(opts: { code: string; name: string; lang: Lang; voice: boolean; gender?: "m" | "f"; stream: MediaStream | null }) {
  const [status, setStatus] = useState<Status>("connecting");
  const [error, setError] = useState<string>();
  const [me, setMe] = useState<Peer>();
  const [peers, setPeers] = useState<Peer[]>([]);
  const [captions, setCaptions] = useState<Caption[]>([]);
  const [talking, setTalking] = useState<Record<number, boolean>>({});      // call audio audible
  const [voiceActive, setVoiceActive] = useState<Record<number, boolean>>({}); // translation audible
  const [speaking, setSpeaking] = useState(false);
  const myLevel = useRef(0);
  const callPlayer = useRef<StreamPlayer>(null);
  const [notice, setNotice] = useState<string>();
  const [relay, setRelay] = useState<Relay | null>(null);
  const [mock, setMock] = useState(false);
  const [muted, setMuted] = useState(false);
  const [voice, setVoiceState] = useState(opts.voice);
  const [lang, setLangState] = useState<Lang>(opts.lang);

  const ws = useRef<WebSocket>(null);
  const mic = useRef<Mic>(null);
  const ctx = useRef<AudioContext>(null);
  const voicePlayer = useRef<StreamPlayer>(null);
  const meRef = useRef<Peer>(null);
  const voiceOn = useRef(opts.voice);

  const send = useCallback((m: object) => {
    if (ws.current?.readyState === WebSocket.OPEN) ws.current.send(JSON.stringify(m));
  }, []);

  const upsertCaption = useCallback((m: Caption) => {
    setCaptions((cs) => {
      const i = cs.findIndex((c) => c.key === m.key);
      if (i === -1) return [...cs, m].slice(-MAX_CAPTIONS);
      const next = cs.slice();
      const old = cs[i];
      // A translated caption stays translated while the speaker goes on talking; their newer
      // words still update the original underneath it.
      const merged = { ...old, ...m, at: old.at };
      if (m.original === undefined || m.original === "") merged.original = old.original;
      if (old.stage === "translated" && m.stage !== "translated") {
        merged.stage = "translated"; merged.text = old.text; merged.lang = old.lang; merged.complete = old.complete;
      }
      if (m.ms === undefined) merged.ms = old.ms;
      if (m.fixed === undefined) merged.fixed = old.fixed;
      next[i] = merged;
      return next;
    });
  }, []);

  useEffect(() => {
    if (!opts.stream) return;
    const stream = opts.stream;
    let closed = false;
    let sock: WebSocket | undefined;

    // Connect on the next tick: React dev mode mounts twice, and a throwaway socket would
    // briefly take one of the two seats in the call.
    const timer = setTimeout(() => {
      const audioCtx = new AudioContext();
      ctx.current = audioCtx;
      const calls = new StreamPlayer(audioCtx, 16000, 0.12, 0.6,
        (slot, on) => setTalking((t) => ({ ...t, [slot]: on })));
      const voices = new StreamPlayer(audioCtx, 24000, 0.02, 30, (slot, on) => {
        setVoiceActive((v) => ({ ...v, [slot]: on }));
        calls.setSlotGain(slot, on && voiceOn.current ? DUCK : 1);
      });
      voices.volume = opts.voice ? 1 : 0;
      voicePlayer.current = voices;
      callPlayer.current = calls;

      const params = new URLSearchParams({ name: opts.name, lang: opts.lang, voice: opts.voice ? "1" : "0", gender: opts.gender ?? "" });
      const sk = new WebSocket(`${wsBase()}/ws/rooms/${opts.code}?${params}`);
      sk.binaryType = "arraybuffer";
      ws.current = sock = sk;

      sk.onmessage = (e) => {
        if (typeof e.data !== "string") {
          const b = new Uint8Array(e.data as ArrayBuffer);
          const kind = b[0], slot = b[1], body = b.subarray(2);
          if (kind === AUDIO) calls.play(slot, mulawToFloat(body));
          else if (kind === VOICE) voices.play(slot, pcm16ToFloat(body));
          return;
        }
        const m = JSON.parse(e.data);
        switch (m.type) {
          case "welcome":
            meRef.current = m.you;
            setMe(m.you);
            setPeers(m.peers);
            setMock(!!m.mock);
            setStatus("live");
            break;
          case "peer_joined":
            setPeers((ps) => [...ps.filter((p) => p.id !== m.peer.id), m.peer]);
            break;
          case "peer_updated":
            if (m.peer.id === meRef.current?.id) setMe(m.peer);
            else setPeers((ps) => ps.map((p) => (p.id === m.peer.id ? m.peer : p)));
            break;
          case "peer_left":
            setPeers((ps) => ps.filter((p) => p.id !== m.id));
            break;
          case "caption":
            upsertCaption({
              key: `${m.speaker}:${m.utt}`, speaker: m.speaker, utt: m.utt, src: m.src,
              original: m.original, stage: m.stage, text: m.text, lang: m.lang, ms: m.ms,
              complete: m.complete, fixed: m.fixed, photo: m.photo, at: Date.now(),
            });
            break;
          case "voice_start":
            setCaptions((cs) => cs.map((c) => (c.key === `${m.speaker}:${m.utt}` ? { ...c, voiceMs: m.ms ?? c.voiceMs } : c)));
            break;
          case "relay":
            setRelay({ translating: !!m.translating, hearing: !!m.hearing, at: Date.now(), until: Date.now() + (m.ms ?? 0) });
            break;
          case "notice":
            setNotice(m.text);
            break;
        }
      };
      sk.onclose = (e) => {
        if (closed) return;
        if (e.code === 4404) { setError(e.reason || "This call is not available"); setStatus("error"); }
        else setStatus("ended");
      };
      sk.onerror = () => { if (!closed) { setError("Can't reach the Setu server"); setStatus("error"); } };

      // mic: [1] + 80 ms PCM, only while you speak (the voice gate), so silence costs nothing
      const m = new Mic(
        (pcm) => {
          if (sk.readyState !== WebSocket.OPEN || sk.bufferedAmount > MAX_BUFFERED) return;
          const out = new Uint8Array(pcm.byteLength + 1);
          out[0] = AUDIO;
          out.set(new Uint8Array(pcm), 1);
          sk.send(out);
        },
        () => { if (sk.readyState === WebSocket.OPEN) sk.send(JSON.stringify({ type: "speech_end" })); },
        (rms, open) => { myLevel.current = open ? rms : rms * 0.3; setSpeaking(open); },
        () => Math.max(calls.level(), voices.level()),
        (paused) => { if (sk.readyState === WebSocket.OPEN) sk.send(JSON.stringify({ type: paused ? "speech_pause" : "speech_resume" })); },
      );
      mic.current = m;
      m.start(stream).catch(() => { if (!closed) setNotice("Your microphone could not start"); });
    }, 0);

    return () => {
      closed = true;
      clearTimeout(timer);
      sock?.close();
      mic.current?.stop();
      ctx.current?.close();
    };
  }, [opts.code, opts.name, opts.lang, opts.voice, opts.gender, opts.stream, upsertCaption]);

  const toggleMute = useCallback(() => {
    setMuted((v) => {
      const next = !v;
      opts.stream?.getAudioTracks().forEach((t) => (t.enabled = !next));
      if (mic.current) mic.current.muted = next;
      return next;
    });
  }, [opts.stream]);

  const setVoice = useCallback((on: boolean) => {
    setVoiceState(on);
    voiceOn.current = on;
    ctx.current?.resume();
    if (voicePlayer.current) voicePlayer.current.volume = on ? 1 : 0;
    send({ type: "prefs", voice: on });
  }, [send]);

  const setLang = useCallback((l: Lang) => {
    setLangState(l);
    send({ type: "prefs", lang: l });
  }, [send]);

  /** Live loudness for an orb: a speaker slot (their voice + its translation), or "me". */
  const levelOf = useCallback((slot: number | "me") => {
    if (slot === "me") return myLevel.current;
    return Math.max(callPlayer.current?.slotLevel(slot) ?? 0, voicePlayer.current?.slotLevel(slot) ?? 0);
  }, []);

  /** Play a recorded test clip into the call. Speech-to-text listens in your language, so a
   *  clip in another language switches you to it first. */
  const [clip, setClip] = useState<string | null>(null);
  const playClip = useCallback(async (c: TestClip) => {
    const m = mic.current;
    if (!m) return;
    if (clip === c.id) { m.stopClip(); return; }
    if (c.lang !== lang) setLang(c.lang);
    setClip(c.id);
    try {
      await m.playClip(BASE + c.url, () => setClip((cur) => (cur === c.id ? null : cur)));
    } catch {
      setClip(null);
      setNotice("That clip could not play");
    }
  }, [clip, lang, setLang]);

  const leave = useCallback(() => {
    ws.current?.close();
    opts.stream?.getTracks().forEach((t) => t.stop());
    setStatus("ended");
  }, [opts.stream]);

  return {
    status, error, mock, me, peers, captions, talking, voiceActive, speaking, notice, relay, muted, voice, lang, levelOf,
    toggleMute, setVoice, setLang, leave, resumeAudio: () => ctx.current?.resume(), clip, playClip,
    sharePhoto: (file: File) => api(`/api/rooms/${opts.code}/photo?peer=${meRef.current?.id ?? ""}`,
      { method: "POST", body: file, headers: { "Content-Type": file.type || "image/jpeg" } }),
  };
}
