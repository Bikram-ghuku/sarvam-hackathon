"use client";

import { Check, ChevronLeft, ChevronRight, Mic, Phone, Plus, Square, X } from "lucide-react";
import { useRef, useState } from "react";
import { api, type CalEvent, type Contact, type Kind } from "@/lib/api";
import { LANGS, LANG_ORDER, type Lang } from "@/lib/langs";
import {
  Dot, KIND, WEEK, ago, btn, card, dayLabel, daysBetween, focus, fromIso, ghost, icon, input, shortDay,
} from "./kit";

export type DayItem =
  | { type: "event"; e: CalEvent }
  | { type: "call"; id: number; who: string; time: string }
  | { type: "due"; c: Contact };

function dotOf(it: DayItem) {
  if (it.type === "event") return KIND[it.e.kind].dot;
  if (it.type === "due") return "bg-ember";
  return "bg-white/25";
}

function title(it: DayItem) {
  if (it.type === "event") return it.e.title;
  if (it.type === "due") return `Call ${it.c.name}`;
  return `Called ${it.who}`;
}

function Line({ it, compact = false }: { it: DayItem; compact?: boolean }) {
  const done = it.type === "event" && it.e.done;
  // in a calendar cell a past call is just who; its time is in the day panel
  const time = it.type === "event" ? it.e.time : it.type === "call" && !compact ? it.time : null;
  return (
    <span className={`flex min-w-0 items-center gap-2 ${done || it.type === "call" ? "text-chalk-3" : "text-chalk"}`}>
      <Dot className={dotOf(it)} />
      {time && <span className="shrink-0 font-mono text-[12px] tabular-nums text-chalk-3">{time}</span>}
      <span className={`truncate ${done ? "line-through" : ""}`}>{title(it)}</span>
    </span>
  );
}

/* ---------- up next: the agenda for the coming days ---------- */

export function UpNext({ items, today, onCall, onChange }: {
  items: { date: string; it: DayItem }[]; today: string; onCall: (id?: number) => void; onChange: () => void;
}) {
  const days = [...new Set(items.map((x) => x.date))];
  return (
    <div className={`${card} p-5`}>
      <h3 className="text-[15px] font-medium">Up next</h3>
      {items.length === 0 && <p className="mt-2 text-[14px] text-chalk-3">Nothing in the next two weeks</p>}
      <div className="mt-1 flex flex-col">
        {days.slice(0, 5).map((d) => (
          <div key={d} className="mt-3">
            <p className="text-[12px] text-chalk-3">{shortDay(d, today)}</p>
            <ul className="mt-1">
              {items.filter((x) => x.date === d).map(({ it }, i) => {
                const late = it.type === "due" && it.c.next_due! < today;
                return (
                  <li key={i} className="flex h-10 items-center gap-3 text-[14px]">
                    <span className="min-w-0 flex-1"><Line it={it} /></span>
                    {late && <span className="shrink-0 font-mono text-[12px] tabular-nums text-ember">{daysBetween(it.c.next_due!, today)}d late</span>}
                    {it.type === "due" || (it.type === "event" && it.e.kind === "call" && d === today) ? (
                      <button className={`${btn} h-8`} onClick={() => onCall(it.type === "due" ? it.c.id : it.e.contact_id ?? undefined)}>
                        <Phone {...icon} className="size-3.5" />Call
                      </button>
                    ) : it.type === "event" ? (
                      <button aria-label={`Mark ${it.e.title} done`} className={ghost}
                        onClick={async () => { await api(`/api/events/${it.e.id}`, { method: "PATCH", json: { done: true } }).catch(() => {}); onChange(); }}>
                        <Check {...icon} />
                      </button>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </div>
    </div>
  );
}

/* ---------- family ---------- */

export function Family({ contacts, today, onCall, onChange, onError }: {
  contacts: Contact[]; today: string; onCall: (id?: number) => void; onChange: () => void; onError: (m: string) => void;
}) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [relation, setRelation] = useState("");
  const [lang, setLang] = useState<Lang>("bn");
  const [every, setEvery] = useState("7");
  const adding = open || contacts.length === 0;

  async function add(e: React.FormEvent) {
    e.preventDefault();
    try {
      await api("/api/contacts", { method: "POST", json: { name, relation: relation || null, lang, every_days: every ? Number(every) : null } });
      setName(""); setRelation(""); setOpen(false); onChange();
    } catch (err) { onError(err instanceof Error ? err.message : "Could not add them"); }
  }

  return (
    <div className={`${card} p-5`}>
      <div className="flex items-center justify-between">
        <h3 className="text-[15px] font-medium">Family</h3>
        {!adding && <button className={`${btn} h-8`} onClick={() => setOpen(true)}><Plus {...icon} className="size-3.5" />Add</button>}
      </div>
      <ul className="mt-2">
        {contacts.map((c) => {
          const late = c.next_due && c.next_due < today ? daysBetween(c.next_due, today) : 0;
          return (
            <li key={c.id} className="flex items-center gap-3 border-t border-white/[0.06] py-3 first:border-t-0">
              <span lang={c.lang} className="flex size-9 shrink-0 items-center justify-center rounded-full bg-night-3 text-[15px] text-chalk-2">
                {LANGS[c.lang].glyph}
              </span>
              <div className="min-w-0 flex-1">
                <p className="truncate text-[14px]">{c.name}{c.relation && <span className="text-chalk-3"> · {c.relation}</span>}</p>
                <p className="truncate text-[12px] text-chalk-3">
                  {late ? <span className="text-ember">{late} {late === 1 ? "day" : "days"} late</span> : ago(c.last_call)}
                  {c.every_days ? ` · every ${c.every_days} days` : ""}
                </p>
              </div>
              <button className={ghost} onClick={() => onCall(c.id)} aria-label={`Call ${c.name}`} title={`Call ${c.name}`}>
                <Phone {...icon} />
              </button>
            </li>
          );
        })}
      </ul>
      {adding && (
        <form onSubmit={add} className={`flex flex-col gap-2 ${contacts.length ? "mt-2 border-t border-white/[0.06] pt-4" : "mt-3"}`}>
          {contacts.length === 0 && <p className="mb-1 text-[14px] text-chalk-2">Add the people you call. Setu reminds you when a call is due.</p>}
          <div className="grid grid-cols-2 gap-2">
            <input className={input} value={name} onChange={(e) => setName(e.target.value)} placeholder="Name" required maxLength={40} aria-label="Name" />
            <input className={input} value={relation} onChange={(e) => setRelation(e.target.value)} placeholder="Relation" maxLength={40} aria-label="Relation" />
          </div>
          <div className="grid grid-cols-[minmax(0,1fr)_auto] gap-2">
            <select className={input} value={lang} onChange={(e) => setLang(e.target.value as Lang)} aria-label="Their language">
              {LANG_ORDER.map((l) => <option key={l} value={l}>{LANGS[l].name}</option>)}
            </select>
            <label className="flex shrink-0 items-center gap-2 whitespace-nowrap text-[13px] text-chalk-3">
              Every
              <input className="h-10 w-12 rounded-[8px] border border-white/[0.08] bg-night-3 px-2 text-center font-mono text-[14px] text-chalk outline-none focus:border-ember/60" inputMode="numeric" value={every}
                onChange={(e) => setEvery(e.target.value.replace(/\D/g, "").slice(0, 3))} aria-label="Call every how many days" />
              days
            </label>
          </div>
          <div className="flex gap-2">
            <button className={`${btn} flex-1`}>Add to family</button>
            {contacts.length > 0 && <button type="button" className={btn} onClick={() => setOpen(false)}>Cancel</button>}
          </div>
        </form>
      )}
    </div>
  );
}

/* ---------- the month ---------- */

export function MonthGrid({ days, month, today, selected, byDay, onSelect, onMonth }: {
  days: string[]; month: Date; today: string; selected: string; byDay: Map<string, DayItem[]>;
  onSelect: (d: string) => void; onMonth: (delta: number | null) => void;
}) {
  return (
    <div className={`${card} overflow-hidden`}>
      <div className="flex h-14 items-center justify-between border-b border-white/[0.06] px-5">
        <p className="text-[15px] font-medium">{month.toLocaleDateString(undefined, { month: "long", year: "numeric" })}</p>
        <div className="flex items-center gap-1">
          <button className={ghost} aria-label="Previous month" onClick={() => onMonth(-1)}><ChevronLeft {...icon} /></button>
          <button className={`${ghost} w-auto px-2 text-[13px]`} onClick={() => onMonth(null)}>Today</button>
          <button className={ghost} aria-label="Next month" onClick={() => onMonth(1)}><ChevronRight {...icon} /></button>
        </div>
      </div>
      <div className="grid grid-cols-[repeat(7,minmax(0,1fr))] border-b border-white/[0.06]">
        {WEEK.map((w) => <span key={w} className="px-3 py-2 text-[12px] text-chalk-3">{w}</span>)}
      </div>
      <div className="grid grid-cols-[repeat(7,minmax(0,1fr))]">
        {days.map((d, i) => {
          const items = byDay.get(d) ?? [];
          const inMonth = fromIso(d).getMonth() === month.getMonth();
          const isToday = d === today, isSel = d === selected;
          return (
            <button key={d} onClick={() => onSelect(d)} aria-pressed={isSel} aria-label={`${dayLabel(d, today)}, ${items.length} items`}
              className={`relative flex min-h-[56px] min-w-0 flex-col items-stretch gap-1 border-white/[0.06] p-1.5 text-left transition-colors duration-150 md:min-h-[96px] md:p-2
                ${i % 7 ? "border-l" : ""} ${i >= 7 ? "border-t" : ""} ${isSel ? "bg-white/[0.05] shadow-[inset_0_0_0_1px_rgb(255_255_255/0.1)]" : "hover:bg-white/[0.025]"}
                focus-visible:z-10 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-ember`}>
              <span className={`inline-flex size-6 items-center justify-center rounded-full font-mono text-[12px] tabular-nums
                ${isToday ? "bg-ember font-medium text-night" : inMonth ? "text-chalk-2" : "text-chalk-3/40"}`}>
                {fromIso(d).getDate()}
              </span>
              <span className="hidden flex-col gap-0.5 text-[12px] md:flex">
                {items.slice(0, 3).map((it, k) => <Line key={k} it={it} compact />)}
                {items.length > 3 && <span className="pl-3.5 text-chalk-3">{items.length - 3} more</span>}
              </span>
              {items.length > 0 && (
                <span className="flex gap-1 pl-1 md:hidden">{items.slice(0, 4).map((it, k) => <Dot key={k} className={dotOf(it)} />)}</span>
              )}
            </button>
          );
        })}
      </div>
    </div>
  );
}

/* ---------- the selected day ---------- */

export function DayPanel({ day, today, items, contacts, onChange, onCall, onOpenCall, onError }: {
  day: string; today: string; items: DayItem[]; contacts: Contact[];
  onChange: () => void; onCall: (id?: number) => void; onOpenCall: (id: number) => void; onError: (m: string) => void;
}) {
  const [kind, setKind] = useState<Kind>("call");
  const [text, setText] = useState("");
  const [time, setTime] = useState("");
  const [who, setWho] = useState("");
  const [busy, setBusy] = useState(false);

  async function add(e: React.FormEvent) {
    e.preventDefault();
    const c = contacts.find((k) => String(k.id) === who);
    const t = text.trim() || (kind === "call" && c ? `Call ${c.name}` : "");
    if (!t) return;
    setBusy(true);
    try {
      await api("/api/events", { method: "POST", json: { kind, title: t, date: day, time: time || null, who: c?.name ?? null, contact_id: c?.id ?? null } });
      setText(""); setTime(""); onChange();
    } catch (err) { onError(err instanceof Error ? err.message : "Could not add it"); }
    setBusy(false);
  }
  const patch = async (e: CalEvent, body: object | null) => {
    await api(`/api/events/${e.id}`, body ? { method: "PATCH", json: body } : { method: "DELETE" }).catch(() => {});
    onChange();
  };

  return (
    <div className={`${card} flex flex-col self-start p-5`}>
      <h3 className="text-[15px] font-medium">{dayLabel(day, today)}</h3>
      {items.length === 0 && <p className="mt-2 text-[14px] text-chalk-3">Nothing planned</p>}
      <ul className="mt-2">
        {items.map((it, i) => (
          <li key={i} className="flex h-10 items-center gap-3 text-[14px]">
            {it.type === "event" ? (
              <>
                <button onClick={() => patch(it.e, { done: !it.e.done })} aria-label={it.e.done ? "Mark not done" : "Mark done"}
                  className={`flex size-4 shrink-0 items-center justify-center rounded-[4px] border transition-colors duration-150 ${focus}
                    ${it.e.done ? "border-chalk-3 bg-chalk-3 text-night" : "border-white/25 hover:border-chalk-2"}`}>
                  {it.e.done && <Check className="size-3" strokeWidth={2} />}
                </button>
                <span className="min-w-0 flex-1"><Line it={it} /></span>
                {it.e.call_id && (
                  <button onClick={() => onOpenCall(it.e.call_id!)} className="shrink-0 text-[12px] text-chalk-3 transition-colors duration-150 hover:text-chalk">From a call</button>
                )}
                <button onClick={() => patch(it.e, null)} aria-label="Remove" className={ghost}><X {...icon} /></button>
              </>
            ) : it.type === "call" ? (
              <button onClick={() => onOpenCall(it.id)} className="flex min-w-0 flex-1 items-center text-left hover:text-chalk"><Line it={it} /></button>
            ) : (
              <>
                <span className="min-w-0 flex-1"><Line it={it} /></span>
                <button className={`${btn} h-8`} onClick={() => onCall(it.c.id)}><Phone {...icon} className="size-3.5" />Call</button>
              </>
            )}
          </li>
        ))}
      </ul>

      <form onSubmit={add} className="mt-4 flex flex-col gap-2 border-t border-white/[0.06] pt-4">
        <div className="grid grid-cols-3 gap-1 rounded-[10px] bg-night-3 p-1">
          {(Object.keys(KIND) as Kind[]).map((k) => (
            <button type="button" key={k} onClick={() => setKind(k)} aria-pressed={kind === k}
              className={`flex h-8 items-center justify-center gap-2 rounded-[6px] text-[13px] transition-colors duration-150 ${focus}
                ${kind === k ? "bg-night-1 text-chalk shadow-[inset_0_1px_0_rgb(255_255_255/0.05)]" : "text-chalk-2 hover:text-chalk"}`}>
              <Dot className={KIND[k].dot} />{KIND[k].label}
            </button>
          ))}
        </div>
        <div className="flex gap-2">
          <input className={`${input} min-w-0 flex-1`} value={text} onChange={(e) => setText(e.target.value)} placeholder={KIND[kind].hint} maxLength={120} aria-label="What" />
          <Dictate onText={(t) => setText(t.slice(0, 120))} />
        </div>
        <div className="grid grid-cols-[minmax(0,1fr)_112px] gap-2">
          <select className={input} value={who} onChange={(e) => setWho(e.target.value)} aria-label="Who">
            <option value="">Who</option>
            {contacts.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </select>
          <input className={`${input} font-mono`} type="time" value={time} onChange={(e) => setTime(e.target.value)} aria-label="Time" />
        </div>
        <button disabled={busy || (!text.trim() && !(kind === "call" && who))} className={btn}>
          <Plus {...icon} />Add to {day === today ? "today" : fromIso(day).toLocaleDateString(undefined, { day: "numeric", month: "short" })}
        </button>
      </form>
    </div>
  );
}


/** Say it instead of typing: Sarvam Dictate returns finished text in your language. */
function Dictate({ onText }: { onText: (t: string) => void }) {
  const rec = useRef<MediaRecorder | null>(null);
  const [state, setState] = useState<"idle" | "rec" | "busy">("idle");
  async function toggle() {
    if (rec.current) { rec.current.stop(); return; }
    let stream: MediaStream;
    try { stream = await navigator.mediaDevices.getUserMedia({ audio: true }); } catch { return; }
    const r = new MediaRecorder(stream);
    const parts: Blob[] = [];
    r.ondataavailable = (e) => parts.push(e.data);
    r.onstop = async () => {
      stream.getTracks().forEach((t) => t.stop());
      rec.current = null; setState("busy");
      const blob = new Blob(parts, { type: r.mimeType.split(";")[0] || "audio/webm" });
      try { onText((await api<{ text: string }>("/api/dictate", { method: "POST", body: blob, headers: { "Content-Type": blob.type } })).text); }
      catch { /* nothing heard: the field stays as it was */ }
      setState("idle");
    };
    r.start(); rec.current = r; setState("rec");
    setTimeout(() => { if (rec.current === r) r.stop(); }, 25000);   // Dictate takes clips up to 30 s
  }
  return (
    <button type="button" onClick={toggle} disabled={state === "busy"} aria-pressed={state === "rec"}
      aria-label={state === "rec" ? "Stop and write it down" : "Say it"} title="Say it"
      className={`inline-flex size-10 shrink-0 items-center justify-center rounded-[10px] transition-colors duration-150 ${focus} ${state === "rec" ? "bg-chalk text-night" : "bg-night-3 text-chalk-2 hover:text-chalk"} disabled:opacity-60`}>
      {state === "rec" ? <Square {...icon} /> : <Mic {...icon} />}
    </button>
  );
}
