"use client";

import { useEffect, useState } from "react";
import { DemoOrb } from "./DemoOrb";

/* One real sentence, played on a loop. The readiness scores and cut points are what Setu's cut
   model (runs/laal/laal.npz, Bengali to Hindi) gives on it; the timing is a typical pace. */
const WORDS = ["দাদি", "আমার", "রেজাল্ট", "বৃহস্পতিবার", "বেরোবে", "তারপর", "আমি", "ছুটিতে", "বাড়ি", "আসব"];
const READY = [0.79, 0.64, 0.75, 0.31, 0.7, 0.9, 0.89, 0.78, 0.79, null];
const CUT_AFTER = [2, 5, 8];                      // word index the cut follows
const STEP = 0.42, FIRST = 0.4;
const at = (i: number) => FIRST + i * STEP;      // when word i is heard
const END = at(WORDS.length - 1) + 0.42;          // she stops
const PIECES = [
  { text: "दादी, मेरा रिज़ल्ट", t: at(3) + 0.55 },   // cut is made when the next word arrives
  { text: "गुरुवार को आएगा, उसके बाद", t: at(6) + 0.55 },
  { text: "मैं छुट्टियों में घर", t: at(9) + 0.55 },
  { text: "आऊँगी।", t: END + 0.95 },
];
const LOOP = 10.5;
const AXIS = 6;

function useClock() {
  const [t, setT] = useState(0);
  useEffect(() => {
    // reduced motion: hold the finished sentence instead of playing it
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    const t0 = performance.now();
    const id = setInterval(() => setT(still ? LOOP - 1 : ((performance.now() - t0) / 1000) % LOOP), 50);
    return () => clearInterval(id);
  }, []);
  return t;
}

export function HeroDemo() {
  const t = useClock();
  const heard = WORDS.filter((_, i) => at(i) <= t).length;
  const talking = t >= FIRST && t < END;
  const out = PIECES.filter((p) => p.t <= t);
  const done = out.length === PIECES.length;
  const lead = END - PIECES[0].t;
  const fade = t > LOOP - 0.6 ? Math.max(0, (LOOP - t) / 0.6) : 1;

  return (
    <div className="overflow-hidden rounded-[20px] border border-white/[0.08] bg-night-1/80 shadow-[0_24px_64px_rgba(0,0,0,0.45)]">
      <div className="flex h-11 items-center justify-between border-b border-white/[0.07] px-5 text-[12px] text-chalk-3">
        <span className="font-mono tabular-nums">tsk-4ram · 00:{String(12 + Math.floor(t)).padStart(2, "0")}</span>
        <span>Dadi · reading in Hindi</span>
      </div>

      <div className="grid md:grid-cols-[minmax(0,5fr)_minmax(0,7fr)]">
        {/* the speaker */}
        <div className="relative flex flex-col items-center justify-center border-b border-white/[0.07] py-8 md:border-b-0 md:border-r">
          <div className="size-[200px] md:size-[300px]">
            <div className="origin-top-left scale-[0.667] md:scale-100">
              <DemoOrb lang="bn" size={300} talking={talking} />
            </div>
          </div>
          <p className="mt-2 text-[15px] text-chalk">Rimi</p>
          <p className="text-[12px] text-chalk-3">
            <span lang="bn">বাংলা</span> · {talking ? "Speaking" : t < FIRST ? "Listening" : "Stopped"}
          </p>
        </div>

        {/* what the listener gets */}
        <div className="flex min-w-0 flex-col gap-4 p-5" style={{ opacity: fade }}>
          <div className="min-h-[148px] rounded-xl border border-white/[0.08] bg-white/[0.04] px-5 py-4 shadow-[inset_0_1px_0_rgb(255_255_255/0.05)] backdrop-blur-xl">
            <p className="flex items-baseline justify-between text-[13px] text-chalk-3">
              <span><span className="text-chalk-2">Rimi</span> · <span className="font-mono text-[12px]">Bengali → Hindi</span></span>
              {!done && out.length > 0 && <span>Still speaking</span>}
            </p>
            <p lang="hi" className="mt-2 text-[26px] leading-[1.4] text-chalk">
              {out.map((p, i) => (
                <span key={i} className="rise">{p.text}{i < out.length - 1 ? " " : ""}</span>
              ))}
              {!done && <span className="text-chalk-3">{out.length ? " …" : "…"}</span>}
            </p>
            <p className="mt-3 h-5 font-mono text-[12px] tabular-nums text-chalk-3">
              {done
                ? <>first words {lead.toFixed(1)} s before she stopped · {PIECES.length} pieces</>
                : out.length ? <>voice playing in Hindi</> : null}
            </p>
          </div>

          <div className="rounded-xl border border-white/[0.08] bg-white/[0.02] px-5 pb-4 pt-3">
            <p className="flex justify-between text-[12px] text-chalk-3">
              <span>What Setu heard, and how ready each point was to cut</span>
              <span className="inline-flex items-center gap-2"><span className="h-3 w-[3px] rounded-full bg-ember" />cut</span>
            </p>
            <div lang="bn" className="mt-3 flex flex-wrap items-end gap-x-1 gap-y-3">
              {WORDS.map((w, i) => {
                const seen = i < heard;
                const r = READY[i];
                const cut = CUT_AFTER.includes(i) && heard > i + 1;
                return (
                  <span key={i} className="flex items-end gap-1">
                    <span className={`flex flex-col items-start gap-1.5 transition-opacity duration-200 ${seen ? "opacity-100" : "opacity-0"}`}>
                      <span className="text-[17px] leading-none text-chalk">{w}</span>
                      <span className="h-1 w-full overflow-hidden rounded-full bg-white/[0.06]">
                        {r !== null && seen && heard > i + 1 && (
                          <span className={`block h-full rounded-full ${CUT_AFTER.includes(i) ? "bg-ember" : "bg-chalk-3/60"}`}
                            style={{ width: `${r * 100}%` }} />
                        )}
                      </span>
                    </span>
                    <span className={`mb-[2px] h-6 w-[3px] rounded-full bg-ember transition-opacity duration-150 ${cut ? "opacity-100" : "opacity-0"}`} />
                  </span>
                );
              })}
            </div>
          </div>

          <Timeline t={t} />
        </div>
      </div>
    </div>
  );
}

function Timeline({ t }: { t: number }) {
  const x = (s: number) => `${(Math.min(s, AXIS) / AXIS) * 100}%`;
  return (
    <div aria-hidden className="relative mt-1 h-8">
      <div className="absolute inset-x-0 top-3 h-px bg-white/[0.08]" />
      <div className="absolute top-3 h-px bg-chalk-3" style={{ width: x(t) }} />
      {CUT_AFTER.filter((i) => at(i + 1) <= t).map((i) => (
        <span key={i} className="absolute top-1 h-5 w-[3px] -translate-x-1/2 rounded-full bg-ember" style={{ left: x(at(i + 1)) }} />
      ))}
      <span className="absolute top-0 h-7 border-l border-dashed border-chalk-3/70" style={{ left: x(END) }} />
      <span className="absolute top-4 ml-2 text-[11px] text-chalk-3" style={{ left: x(END) }}>she stops</span>
      <span className="absolute left-0 top-4 font-mono text-[11px] text-chalk-3">0 s</span>
      <span className="absolute right-0 top-4 hidden font-mono text-[11px] text-chalk-3 sm:inline">{AXIS} s</span>
    </div>
  );
}
