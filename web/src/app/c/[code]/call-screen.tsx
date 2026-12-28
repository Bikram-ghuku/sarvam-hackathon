"use client";

import { AudioLines, Check, Copy, ImageUp, Mic, MicOff, PhoneOff, Square, Volume2, VolumeX } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useRef, useState, useSyncExternalStore } from "react";
import { Caption } from "@/components/Caption";
import { Logo } from "@/components/Logo";
import { Orb } from "@/components/Orb";
import { api, BASE } from "@/lib/api";
import { langName, savedLang, t, type Strings } from "@/lib/i18n";
import { LANG_ORDER, LANGS, type Lang } from "@/lib/langs";
import { useCall, type Caption as CaptionT, type Peer, type Relay, type TestClip } from "@/lib/useCall";

type Join = { name: string; lang: Lang; voice: boolean; gender?: Gender };
type Gender = "m" | "f";

function useSmall() {
  return useSyncExternalStore(
    (cb) => { const m = matchMedia("(max-width: 767px)"); m.addEventListener("change", cb); return () => m.removeEventListener("change", cb); },
    () => matchMedia("(max-width: 767px)").matches,
    () => false,
  );
}

/** Loudness of a mic stream, read by the lobby orb. */
function useStreamLevel(stream: MediaStream | null) {
  const level = useRef(0);
  useEffect(() => {
    if (!stream) return;
    const ctx = new AudioContext();
    const an = ctx.createAnalyser();
    an.fftSize = 512;
    ctx.createMediaStreamSource(stream).connect(an);
    const buf = new Float32Array(512);
    const id = setInterval(() => {
      an.getFloatTimeDomainData(buf);
      let e = 0;
      for (const x of buf) e += x * x;
      level.current = Math.sqrt(e / buf.length);
    }, 50);
    return () => { clearInterval(id); ctx.close(); };
  }, [stream]);
  return useCallback(() => level.current, []);
}

export function CallScreen() {
  const { code } = useParams<{ code: string }>();
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [mediaError, setMediaError] = useState<"micInsecure" | "micDenied">();
  const [joined, setJoined] = useState<Join | null>(null);
  const [roomError, setRoomError] = useState<string>();

  useEffect(() => {
    api(`/api/rooms/${code}`).catch((e: Error) =>
      setRoomError(e.message === "Failed to fetch" ? "Can't reach the Setu server" : e.message));
  }, [code]);

  useEffect(() => {
    let s: MediaStream | undefined;
    const devices = navigator.mediaDevices ?? {
      getUserMedia: () => Promise.reject(new Error("insecure")),
    };
    devices
      .getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true } })
      .then((m) => { s = m; setStream(m); })
      .catch((e: Error) => setMediaError(e.message === "insecure" ? "micInsecure" : "micDenied"));
    return () => s?.getTracks().forEach((t) => t.stop());
  }, []);

  if (roomError) return <Gone message={roomError} />;
  // The lobby renders only on the client (after the mic answers), so it can read saved prefs.
  if (!stream && !mediaError) return <TopBar code={code} />;
  if (!joined) return <Lobby code={code} stream={stream} mediaError={mediaError} onJoin={setJoined} />;
  return <Room code={code} stream={stream} join={joined} />;
}

function Gone({ message, ui }: { message: string; ui?: Lang }) {
  const s = t(ui ?? savedLang());
  return (
    <main className="grid flex-1 place-items-center px-6">
      <div className="max-w-sm text-center">
        <p className="text-[22px]">{message}</p>
        <Link href="/" className="mt-6 inline-flex h-11 items-center rounded-[10px] bg-chalk px-5 text-[15px] font-medium text-night">
          {s.newCall}
        </Link>
      </div>
    </main>
  );
}

// --- Lobby -------------------------------------------------------------------

function Lobby({ code, stream, mediaError, onJoin }: {
  code: string; stream: MediaStream | null; mediaError?: "micInsecure" | "micDenied"; onJoin: (j: Join) => void;
}) {
  const [saved] = useState<Partial<Join>>(() => JSON.parse(localStorage.getItem("setu:me") ?? "{}"));
  const [name, setName] = useState(saved.name ?? "");
  const [lang, setLang] = useState<Lang>(saved.lang ?? "hi");
  const [voice, setVoice] = useState(saved.voice ?? true);
  const [gender, setGender] = useState<Gender | undefined>(saved.gender);
  const level = useStreamLevel(stream);
  const small = useSmall();
  const s = t(lang);       // the lobby turns into the language you pick

  function submit(e: React.FormEvent) {
    e.preventDefault();
    const j = { name: name.trim() || "Guest", lang, voice, gender };
    localStorage.setItem("setu:me", JSON.stringify(j));
    onJoin(j);
  }

  return (
    <>
      <TopBar code={code} />
      <main lang={lang} className="mx-auto grid w-full max-w-[1040px] flex-1 items-center gap-8 px-6 py-8 md:grid-cols-[minmax(0,1fr)_380px] md:gap-12">
        <div className="rise flex flex-col items-center gap-4">
          <Orb lang={lang} level={level} size={small ? 200 : 320} muted={!stream} />
          <p className="text-center text-[15px] text-chalk-2">
            {mediaError ? s[mediaError] : s.orbHint}
          </p>
        </div>

        <form onSubmit={submit} className="rise flex flex-col gap-6 [animation-delay:60ms]">
          <div>
            <h1 className="text-[28px] font-medium leading-tight">{s.joinTitle}</h1>
            <p className="mt-2 text-[16px] text-chalk-2">{s.joinSub}</p>
          </div>

          <label className="flex flex-col gap-2">
            <span className="text-[14px] text-chalk-2">{s.yourName}</span>
            <input value={name} onChange={(e) => setName(e.target.value)} maxLength={24} placeholder="Dida, Arjun, Meera"
              className="h-12 rounded-[10px] border hairline bg-night-3 px-4 text-[17px] text-chalk outline-none placeholder:text-chalk-3 focus:border-ember/60" />
          </label>

          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-[14px] text-chalk-2">{s.iSpeak}</legend>
            <div className="grid grid-cols-3 gap-2">
              {LANG_ORDER.map((l) => (
                <label key={l}
                  className={`flex cursor-pointer flex-col items-start gap-1 rounded-xl border px-3 py-3 transition-colors duration-150 ${lang === l ? "border-ember/70 bg-night-3" : "hairline bg-night-2 hover:bg-night-3"}`}>
                  <input type="radio" name="lang" value={l} checked={lang === l} onChange={() => setLang(l)} className="sr-only" />
                  <span lang={l} className="text-[20px] leading-tight">{LANGS[l].native}</span>
                  <span className="text-[12px] text-chalk-3">{LANGS[l].name}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-[14px] text-chalk-2">{s.translateAs}</legend>
            <div className="grid grid-cols-2 gap-2">
              {([["f", s.woman, "मैं आऊँगी"], ["m", s.man, "मैं आऊँगा"]] as const).map(([g, label, eg]) => (
                <label key={g}
                  className={`flex cursor-pointer flex-col items-start gap-1 rounded-xl border px-3 py-3 transition-colors duration-150 ${gender === g ? "border-ember/70 bg-night-3" : "hairline bg-night-2 hover:bg-night-3"}`}>
                  <input type="radio" name="gender" value={g} checked={gender === g} onChange={() => setGender(g)} className="sr-only" />
                  <span className="text-[16px] leading-tight">{label}</span>
                  <span lang="hi" className="text-[12px] text-chalk-3">{eg}</span>
                </label>
              ))}
            </div>
            <span className="text-[13px] text-chalk-3">{s.genderHint}</span>
          </fieldset>

          <label className="flex cursor-pointer items-center justify-between gap-4 rounded-xl border hairline bg-night-2 px-4 py-3">
            <span>
              <span className="block text-[16px]">{s.readAloud}</span>
              <span className="block text-[13px] text-chalk-3">{s.spokenIn(langName(lang, lang))}</span>
            </span>
            <Switch on={voice} onChange={setVoice} label={s.readAloud} />
          </label>

          <button disabled={!stream}
            className="h-12 rounded-[10px] bg-chalk text-[16px] font-medium text-night shadow-[inset_0_1px_0_rgba(255,255,255,0.4)] transition-[background-color,transform] duration-150 ease-out hover:bg-white active:scale-[0.98] disabled:opacity-50">
            {s.joinBtn}
          </button>
        </form>
      </main>
    </>
  );
}

// --- Room --------------------------------------------------------------------

function Room({ code, stream, join }: { code: string; stream: MediaStream | null; join: Join }) {
  const call = useCall({ code, name: join.name, lang: join.lang, voice: join.voice, gender: join.gender, stream });
  const { me, peers, captions } = call;
  const names = useMemo(() => Object.fromEntries([...(me ? [me] : []), ...peers].map((p) => [p.id, p.name])), [me, peers]);
  const feed = useRef<HTMLDivElement>(null);

  useEffect(() => {
    feed.current?.scrollTo({ top: feed.current.scrollHeight, behavior: "smooth" });
  }, [captions]);

  const voiceMedian = useMemo(() => {
    const xs = captions.map((c) => c.voiceMs).filter((x): x is number => x !== undefined).slice(-10).sort((a, b) => a - b);
    return xs.length ? xs[Math.floor(xs.length / 2)] : undefined;
  }, [captions]);

  const lang = call.lang;
  const s = t(lang);
  if (call.status === "error") return <Gone message={call.error ?? "Something went wrong"} ui={lang} />;
  if (call.status === "ended") return <Ended s={s} />;

  return (
    <div lang={lang} className="flex h-dvh flex-col" onClick={call.resumeAudio}>
      {call.mock && (
        <div role="status" className="shrink-0 bg-ember px-4 py-2 text-center text-[14px] font-medium text-night">
          {s.mock}
        </div>
      )}
      <TopBar code={code} right={
        voiceMedian !== undefined && (
          <span className="font-mono text-[12px] tabular-nums text-chalk-3" title="Median time from the end of a sentence to its translated voice, last 10 lines">
            {s.voice} {(voiceMedian / 1000).toFixed(1)} s
          </span>
        )
      } />

      <main className="grid min-h-0 flex-1 gap-3 px-3 pb-3 md:grid-cols-[minmax(0,1fr)_440px]">
        <section className="relative min-h-0 rounded-2xl bg-night-1 max-md:h-[38dvh]">
          <Stage call={call} code={code} reader={lang} s={s} />
        </section>

        <aside className="flex min-h-0 flex-col rounded-2xl bg-night-1 max-md:flex-1">
          <div className="flex h-11 shrink-0 items-center justify-between border-b hairline px-4 text-[13px] text-chalk-3">
            <span>{s.readingIn(langName(lang, lang))}</span>
            {call.notice && <span className="truncate pl-4 text-ember">{call.notice}</span>}
          </div>
          <div ref={feed} className="flex min-h-0 flex-1 flex-col gap-3 overflow-y-auto p-3">
            {captions.length === 0 ? (
              <p className="m-auto max-w-[16rem] text-center text-[15px] leading-relaxed text-chalk-3">
                {s.emptyFeed(langName(lang, lang))}
              </p>
            ) : captions.map((c) => (
              <Caption key={c.key} reader={lang} ui={lang} c={{
                name: names[c.speaker] ?? s.leftCall, isMe: c.speaker === me?.id, src: c.src,
                original: c.original, text: c.text, lang: c.lang, stage: c.stage, ms: c.ms, voiceMs: c.voiceMs,
                complete: c.complete, fixed: c.fixed, photo: c.photo,
              }} />
            ))}
          </div>
        </aside>
      </main>

      <Controls call={call} s={s} />
    </div>
  );
}

/** Is a translation of this speaker's last line still on its way to me? */
function translating(captions: CaptionT[], speaker: string, reader: Lang) {
  for (let i = captions.length - 1; i >= 0; i--) {
    const c = captions[i];
    if (c.speaker !== speaker || c.stage === "partial") continue;
    return c.stage === "final" && c.src !== reader;
  }
  return false;
}

function Stage({ call, code, reader, s }: { call: ReturnType<typeof useCall>; code: string; reader: Lang; s: Strings }) {
  const { me, peers, captions } = call;
  const relayed = useRelay(call.relay);
  const small = useSmall();
  const myLevel = useCallback(() => call.levelOf("me"), [call]);

  if (peers.length === 0) {
    return (
      <div className="flex h-full flex-col items-center justify-center gap-6 p-4">
        <Person name="You" lang={me?.lang ?? reader} level={myLevel} size={small ? 130 : 260}
          status={call.muted ? s.muted : call.speaking ? s.speaking : s.waitingFamily} muted={call.muted} />
        <Invite code={code} s={s} />
      </div>
    );
  }
  const other = peers[0];        // calls are one-to-one
  return (
    <div className="flex h-full flex-col">
      <div className="flex min-h-0 flex-1 items-center justify-center">
        <PeerOrb key={other.id} peer={other} size={small ? 160 : 300} call={call} s={s}
          thinking={translating(captions, other.id, reader)} />
      </div>
      <div className="flex justify-center pb-3 md:pb-6">
        {/* Setu keeps listening while it translates, so this only says where your words are;
            it never asks you to stop. It shows while you talk too. */}
        <div className={`flex max-w-full items-center gap-3 rounded-[26px] py-1 pl-1 pr-4 transition-colors duration-200 ${relayed ? "bg-night-3 ring-1 ring-ember/50" : "bg-night-2"}`}>
          <Orb lang={me?.lang ?? reader} level={myLevel} size={44} muted={call.muted} />
          <span role="status" className="min-w-0 text-[14px] text-chalk-2">
            {call.muted ? s.youMuted : call.speaking ? s.youSpeaking : s.you}
            {relayed && (
              <span className="text-chalk">
                {" · "}
                {relayed.hearing && relayed.translating ? s.relayBoth(other.name)
                  : relayed.hearing ? s.relayHearing(other.name) : s.relayTranslating(other.name)}
              </span>
            )}
          </span>
        </div>
      </div>
    </div>
  );
}

/** The speaker's own cue, from the server: my last sentence is being translated, or the other
 *  person is still hearing it. Wait for it to clear before going on, so nobody talks over it. */
function useRelay(relay: Relay | null): { translating: boolean; hearing: boolean } | null {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!relay) return;
    const id = setInterval(() => setNow(Date.now()), 250);
    return () => clearInterval(id);
  }, [relay]);
  if (!relay) return null;
  // a lost update must not stick: a flag only holds for a while after the server last said so
  const translating = relay.translating && now - relay.at < 8000;
  const hearing = (relay.hearing && now - relay.at < 20000) || now < relay.until;
  return translating || hearing ? { translating, hearing } : null;
}

function PeerOrb({ peer, size, call, thinking, s }: { peer: Peer; size: number; call: ReturnType<typeof useCall>; thinking: boolean; s: Strings }) {
  // People in another language reach me only as translated voice, so while they are still
  // talking the orb pulses from their live captions instead of their audio.
  const talking = !!call.talking[peer.slot];
  const level = useCallback(() => {
    const heard = call.levelOf(peer.slot);
    if (!talking) return heard;
    const t = performance.now() / 1000;
    return Math.max(heard, 0.05 + 0.06 * Math.abs(Math.sin(t * 7)) * Math.abs(Math.sin(t * 1.7)));
  }, [call, peer.slot, talking]);
  const status = thinking ? s.translating : call.voiceActive[peer.slot] ? s.readingAloud : call.talking[peer.slot] ? s.speaking : s.listening;
  return <Person name={peer.name} lang={peer.lang} level={level} size={size} status={status} thinking={thinking} />;
}

function Person({ name, lang, level, size, status, thinking, muted }: {
  name: string; lang: Lang; level: () => number; size: number; status: string; thinking?: boolean; muted?: boolean;
}) {
  return (
    <figure className="flex flex-col items-center">
      <Orb lang={lang} level={level} size={size} thinking={thinking} muted={muted} />
      <figcaption className="mt-1 text-center">
        <span className="block text-[17px] text-chalk">{name}</span>
        <span className="mt-0.5 block text-[13px] text-chalk-3">
          <span lang={lang}>{LANGS[lang].native}</span> · {status}
        </span>
      </figcaption>
    </figure>
  );
}

function Invite({ code, s }: { code: string; s: Strings }) {
  const [copied, setCopied] = useState(false);
  const link = typeof window !== "undefined" ? `${window.location.origin}${BASE}/c/${code}` : "";
  return (
    <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl bg-night-1 px-5 py-4">
      <div>
        <p className="text-[17px]">{s.waitingFamily}</p>
        <p className="mt-1 text-[14px] text-chalk-3">{s.inviteSub}</p>
      </div>
      <button onClick={() => { navigator.clipboard.writeText(link); setCopied(true); setTimeout(() => setCopied(false), 1600); }}
        className="inline-flex h-11 items-center gap-2 rounded-[10px] bg-chalk px-4 text-[15px] font-medium text-night transition-colors duration-150 hover:bg-white">
        {copied ? <Check className="size-[18px]" strokeWidth={1.5} /> : <Copy className="size-[18px]" strokeWidth={1.5} />}
        {copied ? s.copied : s.copyLink}
      </button>
    </div>
  );
}

/** A prescription or a letter: Sarvam Document AI reads it, the other person gets it in their language. */
function PhotoButton({ call, btn, icon, s }: { call: ReturnType<typeof useCall>; btn: string; icon: object; s: Strings }) {
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function send(f: File | undefined) {
    if (!f) return;
    setBusy(true); setErr("");
    try { await call.sharePhoto(f); } catch (e) { setErr(e instanceof Error ? e.message : String(e)); }
    setBusy(false);
  }
  return (
    <label className={`${btn} cursor-pointer ${busy ? "opacity-60" : ""}`} title={err || undefined}>
      <ImageUp {...icon} />
      <span className="max-sm:sr-only">{busy ? s.photoReading : err || s.photo}</span>
      <input type="file" accept="image/*" capture="environment" className="sr-only" disabled={busy}
        onChange={(e) => { send(e.target.files?.[0]); e.target.value = ""; }} />
    </label>
  );
}

function Controls({ call, s }: { call: ReturnType<typeof useCall>; s: Strings }) {
  const btn = "inline-flex h-12 items-center gap-2 rounded-[10px] px-4 text-[15px] transition-[background-color,transform] duration-150 ease-out active:scale-[0.97] focus-visible:outline-2 focus-visible:outline-ember";
  const off = "bg-night-3 text-chalk hover:bg-[#2e2b27]";
  const on = "bg-chalk text-night hover:bg-white";
  const icon = { className: "size-[18px]", strokeWidth: 1.5 };
  return (
    <footer className="flex shrink-0 flex-wrap items-center justify-center gap-2 border-t hairline px-3 py-3">
      <button onClick={call.toggleMute} className={`${btn} ${call.muted ? on : off}`} aria-pressed={call.muted}>
        {call.muted ? <MicOff {...icon} /> : <Mic {...icon} />}
        <span className="max-sm:sr-only">{call.muted ? s.unmute : s.mute}</span>
      </button>
      <button onClick={() => call.setVoice(!call.voice)} className={`${btn} ${off}`} aria-pressed={call.voice}>
        {call.voice ? <Volume2 {...icon} /> : <VolumeX {...icon} />}
        <span>{call.voice ? s.voiceOn : s.voiceOff}</span>
      </button>
      <label className={`${btn} ${off} cursor-pointer pr-2`}>
        <span className="sr-only">{s.language}</span>
        <select value={call.lang} onChange={(e) => call.setLang(e.target.value as Lang)}
          className="cursor-pointer bg-transparent text-[15px] outline-none">
          {LANG_ORDER.map((l) => <option key={l} value={l} className="bg-night-2">{l === "en" ? "English" : `${LANGS[l].native} · ${LANGS[l].name}`}</option>)}
        </select>
      </label>
      <TestClips call={call} btn={`${btn} ${off}`} s={s} />
      <PhotoButton call={call} btn={`${btn} ${off}`} icon={icon} s={s} />
      <button onClick={call.leave} className={`${btn} bg-bad text-white hover:bg-[#c81f1f]`}>
        <PhoneOff {...icon} />
        <span>{s.leave}</span>
      </button>
    </footer>
  );
}

/** Recorded sentences you can play into the call instead of speaking, to test it. */
function TestClips({ call, btn, s }: { call: ReturnType<typeof useCall>; btn: string; s: Strings }) {
  const [open, setOpen] = useState(false);
  const [clips, setClips] = useState<TestClip[]>([]);
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open || clips.length) return;
    fetch(`${BASE}/clips/clips.json`).then((r) => r.json()).then(setClips).catch(() => {});
  }, [open, clips.length]);

  useEffect(() => {
    if (!open) return;
    const away = (e: PointerEvent) => { if (!box.current?.contains(e.target as Node)) setOpen(false); };
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") setOpen(false); };
    document.addEventListener("pointerdown", away);
    document.addEventListener("keydown", esc);
    return () => { document.removeEventListener("pointerdown", away); document.removeEventListener("keydown", esc); };
  }, [open]);

  const playing = clips.find((c) => c.id === call.clip);
  const ordered = [...clips].sort((a, b) => Number(b.lang === call.lang) - Number(a.lang === call.lang));
  return (
    <div ref={box} className="relative">
      <button onClick={() => (call.clip ? call.playClip(playing ?? clips[0]) : setOpen((v) => !v))}
        className={btn} aria-expanded={open} aria-haspopup="dialog">
        {call.clip ? <Square className="size-[16px]" strokeWidth={1.5} /> : <AudioLines className="size-[18px]" strokeWidth={1.5} />}
        <span>{call.clip ? s.stopClip : s.testClip}</span>
      </button>
      {open && (
        <div role="dialog" aria-label="Test clips"
          className="absolute bottom-[calc(100%+8px)] left-1/2 z-50 max-h-[min(60vh,520px)] w-[min(92vw,440px)] -translate-x-1/2 overflow-y-auto rounded-[14px] border border-white/[0.08] bg-night-2 p-2 shadow-[0_12px_32px_rgb(0_0_0/0.4)]">
          <p className="px-2 pb-2 pt-1 text-[13px] text-chalk-3">
            {s.clipsHint}
          </p>
          <ul className="flex flex-col">
            {ordered.map((c) => (
              <li key={c.id}>
                <button onClick={() => { call.playClip(c); setOpen(false); }}
                  className="flex w-full items-start gap-3 rounded-[10px] px-2 py-2.5 text-left transition-colors duration-150 hover:bg-white/[0.05] focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ember">
                  <span lang={c.lang} className="mt-0.5 w-14 shrink-0 text-[13px] text-chalk-3">{LANGS[c.lang].native}</span>
                  <span className="min-w-0 flex-1">
                    <span lang={c.lang} className="block text-[15px] leading-snug text-chalk">{c.text}</span>
                    {c.generated && <span className="mt-0.5 block text-[12px] text-chalk-3">Generated voice</span>}
                  </span>
                  <span className="mt-0.5 shrink-0 font-mono text-[12px] tabular-nums text-chalk-3">{c.seconds.toFixed(0)} s</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function Ended({ s }: { s: Strings }) {
  return (
    <main className="grid flex-1 place-items-center px-6">
      <div className="max-w-sm text-center">
        <p className="text-[24px]">{s.ended}</p>
        <p className="mt-2 text-[15px] text-chalk-2">{s.endedSub}</p>
        <div className="mt-6 flex justify-center gap-2">
          <Link href="/home#calls" className="inline-flex h-11 items-center rounded-[10px] bg-chalk px-5 text-[15px] font-medium text-night">{s.seeCall}</Link>
          <Link href="/" className="inline-flex h-11 items-center rounded-[10px] bg-night-3 px-5 text-[15px]">{s.home}</Link>
        </div>
      </div>
    </main>
  );
}

function TopBar({ code, right }: { code: string; right?: React.ReactNode }) {
  return (
    <header className="flex h-14 shrink-0 items-center justify-between px-4 md:px-6">
      <Logo dark />
      <div className="flex items-center gap-4">
        {right}
        <span className="font-mono text-[13px] text-chalk-3">{code}</span>
      </div>
    </header>
  );
}

function Switch({ on, onChange, label }: { on: boolean; onChange: (v: boolean) => void; label: string }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} onClick={() => onChange(!on)}
      className={`relative h-7 w-12 shrink-0 rounded-full transition-colors duration-150 ${on ? "bg-ember" : "bg-night-3"}`}>
      <span className={`absolute top-1 left-1 size-5 rounded-full bg-chalk transition-transform duration-150 ease-out ${on ? "translate-x-5" : ""}`} />
    </button>
  );
}
