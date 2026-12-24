// Measured latency, as the listener gets it. Live server, 25 Dec 2026: two test clients in a real
// call over Setu's WebSockets, one streaming a recorded clip in real time exactly as the browser
// does, the other timing the translated audio that arrives. Seconds from the moment the speaker
// stops (0), translation cache off. Pieces are cut only at a verb in Hindi and Bengali.
// Raw numbers: log.md, "WebSocket benchmark after the latency batch".

const RUNS = [
  { id: "hi_00", pair: "Hindi → Bengali", lang: "hi", text: "मैंने कल अपना पुराना बैंक अकाउंट बंद करवा दिया, उसमें सिर्फ़ बारह हज़ार रुपये बचे थे।",
    speech: 4.08, caption: 1.75, voice: 2.05, done: 7.64, note: "Sent whole: the verb comes last, so nothing could be sent early without guessing it. Every word right" },
  { id: "en_00", pair: "English → Bengali", lang: "en", text: "Mom, I booked your tickets for the twenty-third, the train leaves at seven fifteen in the morning.",
    speech: 4.24, caption: -1.0, voice: -0.72, done: 4.76, note: "A pause after the first clause let its translation start before the sentence ended" },
  { id: "bn_02", pair: "Bengali → Hindi", lang: "bn", text: "রিমির পরীক্ষার রেজাল্ট বৃহস্পতিবার বেরোবে, ও এখনও খুব নার্ভাস।",
    speech: 3.68, caption: 1.77, voice: 2.13, done: 5.41, note: "Sent whole; the last word is no longer said twice" },
  { id: "bn_03", pair: "Bengali → English", lang: "bn", text: "বাবা আজ ওষুধ খায়নি, তুমি একটু মনে করিয়ে দিও।",
    speech: 2.56, caption: 1.29, voice: 1.63, done: 4.16, note: "No early pieces: the whole sentence after the pause" },
] as const;

const MIN = -5, MAX = 9;
const x = (t: number) => `${((t - MIN) / (MAX - MIN)) * 100}%`;
const w = (a: number, b: number) => `${((b - a) / (MAX - MIN)) * 100}%`;
const s = (t: number) => `${t > 0 ? "+" : t < 0 ? "−" : ""}${Math.abs(t).toFixed(1)} s`;

// the four steps behind bn_03, the sentence with no early pieces
const STEPS = [
  { label: "Waiting for a pause", sec: 0.4, note: "400 ms of quiet means the sentence is over" },
  { label: "Final transcript", sec: 0.06, note: "Sarvam speech-to-text" },
  { label: "Translation", sec: 0.83, note: "Sarvam translate, one request" },
  { label: "Voice starts", sec: 0.34, note: "Bulbul, first audio; 0.3 to 1.0 s across runs" },
];

export function Latency() {
  const total = STEPS.reduce((a, b) => a + b.sec, 0);
  return (
    <section id="latency" className="scroll-mt-14 border-t border-white/[0.07]">
      <div className="mx-auto w-full max-w-[1200px] px-6 py-24 md:px-8">
        <div className="grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20">
          <h2 className="font-serif text-[36px] leading-[1.08] tracking-[-0.01em] md:text-[52px]">How long the other person waits</h2>
          <p className="max-w-[36rem] text-[17px] leading-[1.6] text-chalk-2 lg:pt-2">
            Measured on the live server on 25 December 2026: four recorded sentences, one per
            direction, streamed into real calls exactly as a browser sends them, timed on the
            listener&apos;s side. Zero is the moment the speaker stops. The translated voice
            starts between 0.7 s early and 2.1 s late, and finishes 4.2 to 7.6 s after.
          </p>
        </div>

        {/* the chart: speech, then the translated voice, on one time axis */}
        <figure className="mt-14 rounded-[18px] border border-white/[0.07] bg-night-1 p-5 md:p-8">
          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-[13px] text-chalk-3">
            <span className="inline-flex items-center gap-2"><span className="h-2 w-6 rounded-[2px] bg-white/[0.16]" />Speaker talking</span>
            <span className="inline-flex items-center gap-2"><span className="h-2 w-6 rounded-[2px] bg-ember" />Translated voice playing</span>
            <span className="inline-flex items-center gap-2"><span className="h-3 w-[2px] bg-chalk" />First translated caption</span>
          </div>

          <div className="mt-8 grid gap-7">
            {RUNS.map((r) => (
              <div key={r.id} className="grid gap-3 md:grid-cols-[220px_minmax(0,1fr)] md:gap-6">
                <div className="min-w-0">
                  <p className="text-[14px] text-chalk">{r.pair}</p>
                  <p lang={r.lang} className="mt-1 line-clamp-2 text-[13px] leading-[1.45] text-chalk-3">{r.text}</p>
                </div>
                <div className="min-w-0">
                  <div className="relative h-8">
                    <span className="absolute inset-y-0 w-px bg-white/[0.12]" style={{ left: x(0) }} />
                    <span className="absolute top-1 h-2.5 rounded-[3px] bg-white/[0.16]" style={{ left: x(-r.speech), width: w(-r.speech, 0) }} />
                    <span className="absolute bottom-1 h-2.5 rounded-[3px] bg-ember" style={{ left: x(r.voice), width: w(r.voice, r.done) }} />
                    <span className="absolute inset-y-0 w-[2px] bg-chalk" style={{ left: x(r.caption) }} />
                  </div>
                  <div className="mt-2 flex flex-wrap gap-x-5 gap-y-1 font-mono text-[12px] tabular-nums text-chalk-3">
                    <span>caption {s(r.caption)}</span>
                    <span>voice {s(r.voice)}</span>
                    <span className="text-chalk-2">done {s(r.done)}</span>
                  </div>
                  <p className="mt-1.5 text-[13px] text-chalk-3">{r.note}</p>
                </div>
              </div>
            ))}
          </div>

          {/* axis */}
          <div className="mt-6 grid md:grid-cols-[220px_minmax(0,1fr)] md:gap-6">
            <span className="hidden md:block" />
            <div className="relative h-5 border-t border-white/[0.08] font-mono text-[11px] tabular-nums text-chalk-3">
              {[-4, -2, 0, 2, 4, 6, 8].map((t) => (
                <span key={t} className={`absolute top-1.5 -translate-x-1/2 ${t === 0 ? "text-chalk-2" : ""}`} style={{ left: x(t) }}>
                  {t === 0 ? "stops" : `${t > 0 ? "+" : ""}${t}`}
                </span>
              ))}
            </div>
          </div>
        </figure>

        {/* where the time goes when nothing is sent early */}
        <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,5fr)_minmax(0,7fr)] lg:gap-20">
          <div>
            <h3 className="text-[18px] font-medium">Where {total.toFixed(1)} s goes</h3>
            <p className="mt-3 max-w-[30rem] text-[15px] leading-[1.6] text-chalk-2">
              The Bengali → English sentence, sent whole after the pause. After the voice starts it
              plays at 1.15× speed, so it ends a little under one sentence-length later.
            </p>
          </div>
          <div>
            <div className="flex h-3 overflow-hidden rounded-[3px]">
              {STEPS.map((st, i) => (
                <span key={st.label} style={{ width: `${(st.sec / total) * 100}%` }}
                  className={i === 2 ? "bg-ember" : i % 2 ? "bg-white/[0.32]" : "bg-white/[0.18]"} />
              ))}
            </div>
            <ol className="mt-4 grid gap-x-6 gap-y-3 sm:grid-cols-2">
              {STEPS.map((st) => (
                <li key={st.label} className="flex items-baseline justify-between gap-4 border-t border-white/[0.07] pt-3">
                  <span>
                    <span className="block text-[14px] text-chalk">{st.label}</span>
                    <span className="block text-[13px] text-chalk-3">{st.note}</span>
                  </span>
                  <span className="shrink-0 font-mono text-[13px] tabular-nums text-chalk-2">{st.sec.toFixed(2)} s</span>
                </li>
              ))}
            </ol>
            <p className="mt-5 text-[13px] leading-[1.6] text-chalk-3">
              Four sentences, two runs each, is a small sample, and the clips are synthesised
              voices, not family recordings. Long Hindi and Bengali sentences with one verb at the
              end still wait for the speaker to finish.
            </p>
          </div>
        </div>
      </div>
    </section>
  );
}
