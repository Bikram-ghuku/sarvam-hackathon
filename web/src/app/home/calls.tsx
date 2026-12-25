"use client";

import { FileText, Trash2, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { api, type CallCard, type CallRecord, type Contact } from "@/lib/api";
import type { Lang } from "@/lib/langs";
import { Dot, TwoScript, btn, card, focus, fromIso, ghost, icon, length, when } from "./kit";

// how the call sounded, picked by Sarvam Prism when the summary is made
const MOOD = { well: "Everyone sounded well", okay: "An ordinary call", worried: "Someone sounded unwell or worried" };

// the calendar kinds, toned for the paper surface
const PAPER_DOT: Record<string, string> = { call: "bg-postmark", checkup: "bg-[#5f7f9f]", followup: "bg-ink-3" };

/** Who the call was with: the family member it was started for, else the other speakers. */
export function callName(c: { speakers: string[]; contact_id: number | null }, contacts: Contact[], me?: string) {
  const known = contacts.find((k) => k.id === c.contact_id)?.name;
  if (known) return known;
  const others = c.speakers.filter((s) => s.toLowerCase() !== me?.toLowerCase());
  return (others.length ? others : c.speakers).join(" and ") || "Quiet call";
}

function counts(c: CallCard) {
  const parts = [length(c.seconds), `${c.lines} ${c.lines === 1 ? "line" : "lines"}`].filter(Boolean);
  return parts.join(" · ");
}

/** The latest call, set as a letter: the one light surface on the screen. */
export function LatestLetter({ call, contacts, me, onOpen, onSummarise, busy }: {
  call: CallCard; contacts: Contact[]; me?: string; onOpen: () => void; onSummarise: () => void; busy: boolean;
}) {
  const d = new Date(call.ended * 1000);
  return (
    <article className="rounded-[14px] bg-paper p-6 text-ink shadow-[0_1px_0_rgb(255_255_255/0.06)] md:p-8">
      <div className="flex items-start justify-between gap-6">
        <div className="min-w-0">
          <p className="text-[13px] text-ink-3">Latest call</p>
          <h3 className="mt-1 truncate text-[20px] font-medium leading-tight">{callName(call, contacts, me)}</h3>
        </div>
        {/* postmark: the day the call happened */}
        <div aria-hidden className="-rotate-3 shrink-0 rounded-[6px] border-[1.5px] border-postmark/70 px-2.5 py-1.5 text-center font-mono leading-none text-postmark">
          <span className="block text-[18px] font-medium tabular-nums">{d.getDate()}</span>
          <span className="mt-1 block text-[10px] tracking-[0.04em]">{d.toLocaleDateString(undefined, { month: "short" })} {d.toTimeString().slice(0, 5)}</span>
        </div>
      </div>

      {call.summary ? (
        <p className="mt-5 max-w-[62ch] text-[17px] leading-[1.6]">{call.summary}</p>
      ) : (
        <p className="mt-5 max-w-[62ch] text-[16px] leading-[1.6] text-ink-2">
          No summary yet. One takes a few seconds and adds anything dated to your calendar.
        </p>
      )}

      {call.preview && (
        <div className="mt-5 border-l-2 border-postmark/40 pl-4 text-[15px] leading-[1.5]">
          <p className="mb-2 text-[12px] text-ink-3">{call.preview.speaker} said</p>
          <TwoScript paper lang={call.preview.lang} text={call.preview.text} trLang={call.preview.tr_lang} trText={call.preview.tr_text} />
        </div>
      )}

      <div className="mt-6 flex flex-wrap items-center justify-between gap-3 border-t border-ink/10 pt-4">
        <p className="font-mono text-[12px] tabular-nums text-ink-3">
          {counts(call)}
          {call.items > 0 && ` · ${call.items} ${call.items === 1 ? "thing" : "things"} to follow up`}
        </p>
        <div className="flex gap-2">
          {!call.summary && call.lines > 0 && (
            <button onClick={onSummarise} disabled={busy}
              className="inline-flex h-9 items-center rounded-[8px] border border-ink/15 px-3 text-[14px] text-ink transition-colors duration-150 hover:bg-ink/[0.05] disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-postmark">
              {busy ? "Summarising" : "Summarise"}
            </button>
          )}
          <button onClick={onOpen}
            className="inline-flex h-9 items-center rounded-[8px] bg-ink px-3 text-[14px] font-medium text-paper transition-colors duration-150 hover:bg-black focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-postmark">
            Open call
          </button>
        </div>
      </div>
    </article>
  );
}

export function CallList({ calls, contacts, me, onOpen }: { calls: CallCard[]; contacts: Contact[]; me?: string; onOpen: (id: number) => void }) {
  const [all, setAll] = useState(false);
  const shown = all ? calls : calls.slice(0, 6);
  if (!calls.length) return null;
  return (
    <div className={`${card} overflow-hidden`}>
      <ul>
        {shown.map((c) => (
          <li key={c.id} className="border-t border-white/[0.06] first:border-t-0">
            <button onClick={() => onOpen(c.id)}
              className={`grid w-full grid-cols-[minmax(0,1fr)_auto] gap-x-6 px-5 py-4 text-left transition-colors duration-150 hover:bg-white/[0.03] focus-visible:-outline-offset-2 ${focus}`}>
              <span className="flex min-w-0 items-center gap-2 text-[15px]">
                <span className="truncate">{callName(c, contacts, me)}</span>
                {c.summary && <FileText className="size-3.5 shrink-0 text-chalk-3" strokeWidth={1.5} aria-label="Summarised" />}
              </span>
              <span className="font-mono text-[12px] tabular-nums text-chalk-3">{when(c.ended)}</span>
              <span className="mt-2 min-w-0 text-[14px] leading-[1.45]">
                {c.summary ? (
                  <span className="line-clamp-1 text-chalk-2">{c.summary}</span>
                ) : c.preview ? (
                  <TwoScript clamp lang={c.preview.lang} text={c.preview.text} trLang={c.preview.tr_lang} trText={c.preview.tr_text} />
                ) : <span className="text-chalk-3">Nothing was said</span>}
              </span>
              <span className="mt-2 self-start text-right font-mono text-[12px] tabular-nums text-chalk-3">{counts(c)}</span>
            </button>
          </li>
        ))}
      </ul>
      {calls.length > 6 && (
        <button onClick={() => setAll((v) => !v)}
          className={`flex h-11 w-full items-center justify-center border-t border-white/[0.06] text-[14px] text-chalk-2 transition-colors duration-150 hover:bg-white/[0.03] hover:text-chalk ${focus}`}>
          {all ? "Show fewer" : `Show all ${calls.length} calls`}
        </button>
      )}
    </div>
  );
}

/** One call in full: summary, what to follow up, and everything said, in both scripts. */
export function CallDrawer({ id, contacts, me, onClose, onChanged }: {
  id: number; contacts: Contact[]; me?: string; onClose: () => void; onChanged: () => void;
}) {
  const [call, setCall] = useState<CallRecord>();
  const [error, setError] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [confirm, setConfirm] = useState(false);
  const panel = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let live = true;
    api<CallRecord>(`/api/calls/${id}`).then((c) => live && setCall(c)).catch(() => live && setError("This call could not be loaded"));
    return () => { live = false; };
  }, [id]);

  useEffect(() => {
    panel.current?.focus();
    const esc = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    document.addEventListener("keydown", esc);
    const prev = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => { document.removeEventListener("keydown", esc); document.body.style.overflow = prev; };
  }, [onClose]);

  async function summarise() {
    setBusy(true);
    try {
      const summary = await api<CallRecord["summary"]>(`/api/calls/${id}/summary`, { method: "POST" });
      setCall((c) => c && { ...c, summary });
      onChanged();
    } catch { setError("The summary could not be made. Try again in a moment."); }
    setBusy(false);
  }

  async function remove() {
    try { await api(`/api/calls/${id}`, { method: "DELETE" }); onChanged(); onClose(); }
    catch { setError("The call could not be deleted"); }
  }

  const s = call?.summary;
  const t0 = call?.transcript[0]?.t;
  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <button aria-label="Close" onClick={onClose} className="drawer-fade absolute inset-0 bg-black/55" />
      <div ref={panel} tabIndex={-1} role="dialog" aria-modal="true" aria-label="Call"
        className="drawer-in relative flex h-full w-full max-w-[600px] flex-col border-l border-white/[0.06] bg-night-1 outline-none">
        <header className="flex h-14 shrink-0 items-center justify-between border-b border-white/[0.06] px-5">
          <p className="text-[14px] text-chalk-2">Call</p>
          <button onClick={onClose} className={ghost} aria-label="Close"><X {...icon} /></button>
        </header>
        <div className="min-h-0 flex-1 overflow-y-auto px-5 pb-10 pt-6 md:px-8">
          {error && <p role="alert" className="mb-4 text-[14px] text-[#f0a080]">{error}</p>}
          {call && (
            <>
              <h2 className="text-[24px] font-medium leading-tight">{callName(call, contacts, me)}</h2>
              <p className="mt-1 font-mono text-[12px] tabular-nums text-chalk-3">
                {new Date(call.ended * 1000).toLocaleString(undefined, { weekday: "long", day: "numeric", month: "long", hour: "2-digit", minute: "2-digit", hour12: false })}
                {" · "}{call.transcript.length} lines
              </p>

              <section className="mt-6 rounded-[12px] bg-paper p-5 text-ink">
                {s?.summary ? (
                  <>
                    {s.mood && <p className="mb-2 text-[13px] text-ink-3">{MOOD[s.mood]}</p>}
                    <p className="text-[16px] leading-[1.6]">{s.summary}</p>
                    {(s.items?.length ?? 0) > 0 && (
                      <ul className="mt-4 flex flex-col gap-2 border-t border-ink/10 pt-4">
                        {s.items!.map((it, i) => (
                          <li key={i} className="flex items-baseline gap-3 text-[15px]">
                            <Dot className={PAPER_DOT[it.kind] ?? "bg-ink-3"} />
                            <span className="flex-1">{it.title}</span>
                            <span className="shrink-0 font-mono text-[12px] tabular-nums text-ink-3">
                              {it.date ? `${fromIso(it.date).toLocaleDateString(undefined, { day: "numeric", month: "short" })}${it.time ? ` ${it.time}` : ""}` : "no date"}
                            </span>
                          </li>
                        ))}
                      </ul>
                    )}
                    {(s.promises?.length ?? 0) > 0 && (
                      <div className="mt-4 border-t border-ink/10 pt-4">
                        <p className="text-[13px] text-ink-3">Promises</p>
                        <ul className="mt-2 flex flex-col gap-1.5">{s.promises!.map((p) => <li key={p} className="text-[15px]">{p}</li>)}</ul>
                      </div>
                    )}
                    {s.items?.some((it) => it.date) && <p className="mt-4 text-[13px] text-ink-3">Dated items are on your calendar</p>}
                  </>
                ) : (
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <p className="max-w-[34ch] text-[15px] text-ink-2">A short summary, with anything dated added to your calendar</p>
                    <button onClick={summarise} disabled={busy || !call.transcript.length}
                      className="inline-flex h-9 items-center rounded-[8px] bg-ink px-3 text-[14px] font-medium text-paper transition-colors duration-150 hover:bg-black disabled:opacity-50">
                      {busy ? "Summarising" : "Summarise"}
                    </button>
                  </div>
                )}
              </section>

              <h3 className="mt-8 text-[14px] font-medium text-chalk-2">What was said</h3>
              <ol className="mt-3 flex flex-col">
                {call.transcript.map((e, i) => {
                  const tr = Object.entries(e.translations)[0] as [Lang, string] | undefined;
                  return (
                    <li key={i} className="grid grid-cols-[72px_minmax(0,1fr)] gap-4 border-t border-white/[0.06] py-4 first:border-t-0">
                      <div>
                        <p className="truncate text-[13px] text-chalk-2">{e.speaker}</p>
                        {typeof e.t === "number" && typeof t0 === "number" && (
                          <p className="mt-0.5 font-mono text-[12px] tabular-nums text-chalk-3">
                            {Math.floor((e.t - t0) / 60)}:{String(Math.floor((e.t - t0) % 60)).padStart(2, "0")}
                          </p>
                        )}
                      </div>
                      <div className="text-[15px] leading-[1.5]">
                        <TwoScript lang={e.lang as Lang} text={e.text} trLang={tr?.[0]} trText={tr?.[1]} />
                      </div>
                    </li>
                  );
                })}
              </ol>

              <div className="mt-10 border-t border-white/[0.06] pt-5">
                {confirm ? (
                  <div className="flex flex-wrap items-center gap-3">
                    <p className="text-[14px] text-chalk-2">Delete this call, its summary and its calendar items?</p>
                    <button onClick={remove} className={`${btn} border-[#e5484d]/40 text-[#f2a3a5] hover:bg-[#e5484d]/10`}>Delete</button>
                    <button onClick={() => setConfirm(false)} className={btn}>Keep</button>
                  </div>
                ) : (
                  <button onClick={() => setConfirm(true)} className={`${btn} border-transparent bg-transparent text-chalk-3 hover:text-chalk`}>
                    <Trash2 {...icon} />Delete call
                  </button>
                )}
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
