"use client";

import { LogIn, Phone } from "lucide-react";
import { useRouter, useSearchParams } from "next/navigation";
import { useCallback, useEffect, useMemo, useState } from "react";
import { api, ApiError, type CallRecord, type Dashboard } from "@/lib/api";
import { useUser } from "@/lib/useUser";
import { CallDrawer, CallList, LatestLetter, callName } from "./calls";
import { addDays, btn, btnPrimary, card, daysBetween, gridStart, icon, input, iso, shortDay } from "./kit";
import { DayPanel, Family, MonthGrid, UpNext, type DayItem } from "./plan";
import { Shell } from "./shell";

function Stat({ label, value, note, accent = false }: { label: string; value: number; note: string; accent?: boolean }) {
  return (
    <div className={`${card} p-5`}>
      <p className="text-[13px] text-chalk-3">{label}</p>
      <p className={`mt-2 text-[28px] font-medium leading-none tabular-nums ${accent ? "text-ember" : "text-chalk"}`}>{value}</p>
      <p className="mt-2 truncate text-[13px] text-chalk-3">{note}</p>
    </div>
  );
}

/** "q3m-rxmw", "Q3M RXMW", or a pasted invite link -> "q3m-rxmw". */
function parseCode(raw: string): string | null {
  const s = raw.trim().toLowerCase();
  const tail = s.includes("/c/") ? s.split("/c/")[1].split(/[?#/]/)[0] : s;
  const bare = tail.replace(/[^a-z0-9]/g, "");
  const code = bare.length === 7 ? `${bare.slice(0, 3)}-${bare.slice(3)}` : tail;
  return /^[a-hjkmnp-z2-9]{3}-[a-hjkmnp-z2-9]{4}$/.test(code) ? code : null;
}

/** Join someone else's call by its code, checked before leaving the dashboard. */
function JoinWithCode() {
  const router = useRouter();
  const [value, setValue] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function join(e: React.FormEvent) {
    e.preventDefault();
    const code = parseCode(value);
    if (!code) { setError("A code looks like q3m-rxmw"); return; }
    setBusy(true); setError(null);
    try {
      const room = await api<{ full: boolean }>(`/api/rooms/${code}`);
      if (room.full) { setError("That call already has two people"); return; }
      router.push(`/c/${code}`);
    } catch (err) {
      setError(err instanceof ApiError && err.status === 404 ? "No call with that code. It may have ended" : "Couldn't reach Setu. Try again");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={join} className="flex flex-col gap-1">
      <div className="flex gap-2">
        <label className="sr-only" htmlFor="join-code">Call code</label>
        <input id="join-code" value={value} onChange={(e) => { setValue(e.target.value); setError(null); }}
          placeholder="Code or link" autoComplete="off" spellCheck={false} aria-invalid={!!error}
          aria-describedby={error ? "join-error" : undefined}
          className={`${input} w-[168px] font-mono`} />
        <button disabled={busy || !value.trim()} className={`${btn} h-10`}><LogIn {...icon} />Join</button>
      </div>
      {error && <p id="join-error" role="alert" className="text-[13px] text-[#f0a080]">{error}</p>}
    </form>
  );
}

function SectionHead({ title, meta }: { title: string; meta?: string }) {
  return (
    <div className="mb-3 flex items-baseline justify-between gap-4">
      <h2 className="text-[18px] font-medium">{title}</h2>
      {meta && <span className="font-mono text-[12px] tabular-nums text-chalk-3">{meta}</span>}
    </div>
  );
}

function timeOf(it: DayItem) {
  return it.type === "event" ? it.e.time ?? "99" : it.type === "call" ? it.time : "00";
}

export function HomeDashboard() {
  const user = useUser();
  const router = useRouter();
  const params = useSearchParams();
  const openId = Number(params.get("call")) || null;
  const today = iso(new Date());
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const [selected, setSelected] = useState(today);
  const [data, setData] = useState<Dashboard>();
  const [rev, setRev] = useState(0);
  const [error, setError] = useState<string>();
  const [summarising, setSummarising] = useState(false);
  const refresh = useCallback(() => setRev((r) => r + 1), []);

  useEffect(() => { if (user === null) router.replace("/login?next=/home"); }, [user, router]);

  const start = gridStart(month);
  const days = Array.from({ length: 42 }, (_, i) => iso(addDays(start, i)));
  const ahead = iso(addDays(new Date(), 30));
  const span = `start=${days[0]}&end=${ahead > days[41] ? ahead : days[41]}`;

  useEffect(() => {
    if (!user) return;
    api<Dashboard>(`/api/dashboard?${span}`).then(setData).catch((e: Error) => setError(e.message));
  }, [user, span, rev]);

  const openCall = useCallback((id: number | null) => {
    const q = new URLSearchParams(params.toString());
    if (id) q.set("call", String(id)); else q.delete("call");
    const s = q.toString();
    router.replace(`/home${s ? `?${s}` : ""}`, { scroll: false });
  }, [params, router]);
  const closeCall = useCallback(() => openCall(null), [openCall]);

  const planned = useCallback((cid: number) =>
    !!data?.events.some((e) => e.kind === "call" && e.contact_id === cid && e.date >= today && !e.done), [data, today]);

  const byDay = useMemo(() => {
    const m = new Map<string, DayItem[]>();
    const push = (d: string, it: DayItem) => m.set(d, [...(m.get(d) ?? []), it]);
    if (!data) return m;
    for (const e of data.events) push(e.date, { type: "event", e });
    for (const c of data.calls) {
      const d = new Date(c.ended * 1000);
      push(iso(d), { type: "call", id: c.id, who: callName(c, data.contacts, data.user.name), time: d.toTimeString().slice(0, 5) });
    }
    for (const c of data.contacts) {
      if (c.next_due && !planned(c.id)) push(c.next_due < today ? today : c.next_due, { type: "due", c });
    }
    for (const list of m.values()) list.sort((a, b) => timeOf(a).localeCompare(timeOf(b)));
    return m;
  }, [data, today, planned]);

  async function startCall(contact_id?: number) {
    try {
      const r = await api<{ code: string }>("/api/rooms", { method: "POST", json: { contact_id } });
      router.push(`/c/${r.code}`);
    } catch (e) { setError(e instanceof Error ? e.message : "Could not start the call"); }
  }

  async function summariseLatest(id: number) {
    setSummarising(true);
    try { await api<CallRecord["summary"]>(`/api/calls/${id}/summary`, { method: "POST" }); refresh(); }
    catch { setError("The summary could not be made. Try again in a moment."); }
    setSummarising(false);
  }

  if (!user || !data) {
    return (
      <Shell user={user}>
        {error && <p className="px-8 pt-10 text-[15px] text-[#f0a080]">{error}</p>}
      </Shell>
    );
  }

  /* ---------- figures ---------- */
  const monday = addDays(new Date(), -((new Date().getDay() + 6) % 7));
  const wk = monday.getTime() / 1000, lastWk = addDays(monday, -7).getTime() / 1000;
  const thisWeek = data.calls.filter((c) => c.ended >= wk).length;
  const lastWeek = data.calls.filter((c) => c.ended >= lastWk && c.ended < wk).length;
  const diff = thisWeek - lastWeek;
  const due = data.contacts.filter((c) => c.next_due && c.next_due <= today && !planned(c.id));
  const week = data.events.filter((e) => !e.done && e.date >= today && daysBetween(today, e.date) <= 7)
    .sort((a, b) => (a.date + (a.time ?? "")).localeCompare(b.date + (b.time ?? "")));
  const next = week[0];

  const coming = [
    ...data.events.filter((e) => !e.done && e.date >= today && daysBetween(today, e.date) <= 14)
      .map((e) => ({ date: e.date, it: { type: "event", e } as DayItem })),
    ...data.contacts.filter((c) => c.next_due && daysBetween(today, c.next_due) <= 7 && !planned(c.id))
      .map((c) => ({ date: c.next_due! < today ? today : c.next_due!, it: { type: "due", c } as DayItem })),
  ].sort((a, b) => (a.date + timeOf(a.it)).localeCompare(b.date + timeOf(b.it)));

  const [latest, ...older] = data.calls;

  return (
    <Shell user={user}>
      <main className="mx-auto w-full max-w-[1360px] px-4 pb-20 pt-8 md:px-8">
        <section id="overview">
          <div className="flex flex-wrap items-end justify-between gap-4">
            <div>
              <h1 className="text-[28px] font-medium leading-tight">Overview</h1>
              <p className="mt-1 text-[14px] text-chalk-3">
                {new Date().toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "long" })}
              </p>
            </div>
            <div className="flex flex-wrap items-start gap-2">
              <JoinWithCode />
              <button onClick={() => startCall()} className={btnPrimary}><Phone {...icon} />Start a call</button>
            </div>
          </div>
          {error && <p role="alert" className="mt-4 text-[14px] text-[#f0a080]">{error}</p>}

          <div className="mt-6 grid grid-cols-2 gap-3 lg:grid-cols-4">
            <Stat label="Calls this week" value={thisWeek}
              note={diff === 0 ? "Same as last week" : `${Math.abs(diff)} ${diff > 0 ? "more" : "fewer"} than last week`} />
            <Stat label="Due or late" value={due.length} accent={due.length > 0}
              note={due.length ? due.map((c) => c.name).join(", ") : "Everyone is up to date"} />
            <Stat label="Next 7 days" value={week.length}
              note={next ? `${next.title}, ${shortDay(next.date, today).toLowerCase()}${next.time ? ` ${next.time}` : ""}` : "Nothing planned"} />
            <Stat label="To ask about" value={data.open_items.length} note="Undated, from call summaries" />
          </div>
        </section>

        <div className="mt-10 grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
          <section id="calls" className="min-w-0">
            <SectionHead title="Calls" meta={data.calls.length ? `${data.calls.length} kept` : undefined} />
            {latest ? (
              <div className="flex flex-col gap-3">
                <LatestLetter call={latest} contacts={data.contacts} me={user.name} busy={summarising}
                  onOpen={() => openCall(latest.id)} onSummarise={() => summariseLatest(latest.id)} />
                <CallList calls={older} contacts={data.contacts} me={user.name} onOpen={openCall} />
              </div>
            ) : (
              <div className={`${card} flex flex-col items-start gap-3 p-6`}>
                <p className="text-[15px]">No calls yet</p>
                <p className="max-w-[48ch] text-[14px] text-chalk-2">
                  When a call ends, what was said is kept here in both languages, with a short summary and anything to follow up.
                </p>
                <button onClick={() => startCall()} className={btnPrimary}><Phone {...icon} />Start a call</button>
              </div>
            )}
          </section>

          <aside className="flex min-w-0 flex-col gap-6">
            <div>
              <SectionHead title="Coming up" />
              <UpNext items={coming} today={today} onCall={startCall} onChange={refresh} />
            </div>
            {data.open_items.length > 0 && (
              <div className={`${card} p-5`}>
                <h3 className="text-[15px] font-medium">To ask about</h3>
                <ul className="mt-2">
                  {data.open_items.slice(0, 5).map((it, i) => (
                    <li key={i} className="border-t border-white/[0.06] first:border-t-0">
                      <button onClick={() => openCall(it.call_id)}
                        className="flex w-full items-baseline justify-between gap-3 py-2.5 text-left text-[14px] text-chalk-2 transition-colors duration-150 hover:text-chalk">
                        <span>{it.title}</span>
                        <span className="shrink-0 font-mono text-[12px] tabular-nums text-chalk-3">
                          {new Date(it.ended * 1000).toLocaleDateString(undefined, { day: "numeric", month: "short" })}
                        </span>
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <section id="family">
              <Family contacts={data.contacts} today={today} onCall={startCall} onChange={refresh} onError={setError} />
            </section>
          </aside>
        </div>

        <section id="calendar" className="mt-10">
          <SectionHead title="Calendar" />
          <div className="grid grid-cols-[minmax(0,1fr)] gap-6 xl:grid-cols-[minmax(0,1fr)_360px]">
            <MonthGrid days={days} month={month} today={today} selected={selected} byDay={byDay} onSelect={setSelected}
              onMonth={(d) => {
                if (d === null) { const n = new Date(); setMonth(new Date(n.getFullYear(), n.getMonth(), 1)); setSelected(today); }
                else setMonth((m) => new Date(m.getFullYear(), m.getMonth() + d, 1));
              }} />
            <DayPanel day={selected} today={today} items={byDay.get(selected) ?? []} contacts={data.contacts}
              onChange={refresh} onCall={startCall} onOpenCall={openCall} onError={setError} />
          </div>
        </section>
      </main>

      {openId && <CallDrawer key={openId} id={openId} contacts={data.contacts} me={user.name} onClose={closeCall} onChanged={refresh} />}
    </Shell>
  );
}
