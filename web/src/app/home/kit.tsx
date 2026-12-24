// Shared pieces of the signed-in dashboard: dates, kinds, styles and the two-script line.
import { MessageCircle, Phone, Stethoscope } from "lucide-react";
import type { Kind } from "@/lib/api";
import { LANGS, type Lang } from "@/lib/langs";

/* ---------- dates, always local ---------- */
export const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
export const fromIso = (s: string) => { const [y, m, d] = s.split("-").map(Number); return new Date(y, m - 1, d); };
export const addDays = (d: Date, n: number) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
export const daysBetween = (a: string, b: string) => Math.round((fromIso(b).getTime() - fromIso(a).getTime()) / 864e5);
export const WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

export function gridStart(month: Date) {
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  return addDays(first, -((first.getDay() + 6) % 7));     // back to Monday
}

export function dayLabel(s: string, today: string) {
  const n = daysBetween(today, s);
  if (n === 0) return "Today";
  if (n === 1) return "Tomorrow";
  if (n === -1) return "Yesterday";
  return fromIso(s).toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" });
}

export function shortDay(s: string, today: string) {
  const n = daysBetween(today, s);
  if (n === 0) return "Today";
  if (n === 1) return "Tomorrow";
  return fromIso(s).toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short" });
}

export function ago(t: number | null | undefined) {
  if (!t) return "not called yet";
  const n = daysBetween(iso(new Date(t * 1000)), iso(new Date()));     // calendar days, not 24 h spans
  return n <= 0 ? "called today" : n === 1 ? "called yesterday" : `called ${n} days ago`;
}

export function when(t: number) {
  return new Date(t * 1000).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hour12: false });
}

export function length(seconds: number | null) {
  if (seconds == null) return null;
  return seconds < 60 ? `${Math.max(1, Math.round(seconds))} s` : `${Math.round(seconds / 60)} min`;
}

/* ---------- calendar kinds: each is a small status dot, never a coloured label ---------- */
export const KIND: Record<Kind, { label: string; Icon: typeof Phone; dot: string; hint: string }> = {
  call: { label: "Call", Icon: Phone, dot: "bg-ember", hint: "Call Dida" },
  checkup: { label: "Check-up", Icon: Stethoscope, dot: "bg-[#9db4cc]", hint: "Dida's eye checkup" },
  followup: { label: "Follow-up", Icon: MessageCircle, dot: "bg-chalk-3", hint: "Ask about Rimi's results" },
};

export function Dot({ className }: { className: string }) {
  return <span aria-hidden className={`inline-block size-1.5 shrink-0 rounded-full ${className}`} />;
}

/* ---------- styles ---------- */
export const card = "rounded-[14px] border border-white/[0.06] bg-night-2";
export const focus = "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ember";
export const btn = `inline-flex h-9 items-center justify-center gap-2 rounded-[8px] border border-white/[0.08] bg-night-3 px-3 text-[14px] text-chalk transition-colors duration-150 hover:bg-[#2e2b27] disabled:opacity-50 ${focus}`;
export const btnPrimary = `inline-flex h-10 items-center justify-center gap-2 rounded-[8px] bg-chalk px-4 text-[14px] font-medium text-night shadow-[inset_0_1px_0_rgb(255_255_255/0.4)] transition-[background-color,transform] duration-150 hover:bg-white active:scale-[0.98] disabled:opacity-50 ${focus}`;
export const ghost = `inline-flex size-8 items-center justify-center rounded-[8px] text-chalk-3 transition-colors duration-150 hover:bg-white/[0.06] hover:text-chalk ${focus}`;
export const input = "h-10 w-full rounded-[8px] border border-white/[0.08] bg-night-3 px-3 text-[14px] text-chalk outline-none placeholder:text-chalk-3 focus:border-ember/60";
export const icon = { className: "size-4 shrink-0", strokeWidth: 1.5 } as const;

/* ---------- the signature: what was said, in the speaker's script, over its translation ---------- */
export function Glyph({ lang, paper = false, className = "" }: { lang: Lang; paper?: boolean; className?: string }) {
  return (
    <span lang={lang} title={LANGS[lang].name}
      className={`inline-flex size-5 shrink-0 items-center justify-center rounded-[5px] text-[12px] leading-none
        ${paper ? "bg-ink/[0.07] text-ink-2" : "bg-white/[0.06] text-chalk-2"} ${className}`}>
      {LANGS[lang].glyph}
    </span>
  );
}

export function TwoScript({ lang, text, trLang, trText, paper = false, clamp = false }: {
  lang: Lang; text: string; trLang?: Lang | null; trText?: string | null; paper?: boolean; clamp?: boolean;
}) {
  const one = clamp ? "truncate" : "";
  return (
    <div className="grid grid-cols-[20px_minmax(0,1fr)] items-baseline gap-x-3 gap-y-1">
      <Glyph lang={lang} paper={paper} className="translate-y-[3px]" />
      <p lang={lang} className={`${one} ${paper ? "text-ink" : "text-chalk"}`}>{text}</p>
      {trLang && trText && (
        <>
          <Glyph lang={trLang} paper={paper} className="translate-y-[3px]" />
          <p lang={trLang} className={`${one} ${paper ? "text-ink-2" : "text-chalk-2"}`}>{trText}</p>
        </>
      )}
    </div>
  );
}
