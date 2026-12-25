import { langName, t } from "@/lib/i18n";
import { LANGS, type Lang } from "@/lib/langs";

export type CaptionView = {
  name: string;
  isMe?: boolean;
  src: Lang;
  original: string;
  text?: string;          // translation into the reader's language
  lang?: Lang;
  stage: "partial" | "final" | "translated";
  ms?: number;
  voiceMs?: number;
  complete?: boolean;     // false while the speaker is still talking and pieces arrive
  fixed?: string[];       // names or numbers the check corrected
  photo?: boolean;        // read off a shared photo
};

function secs(ms?: number) {
  return ms === undefined ? "" : `${(Math.abs(ms) / 1000).toFixed(1)} s`;
}

const FIXED: Record<string, string> = {
  dida: "Dida", dadi: "Dadi", dadu: "Dadu", didi: "Didi",
};

/** One spoken line. The reader's language is large; the original sits under it,
 *  joined by the bridge line with the direction and how long translation took. */
export function Caption({ c, reader, ui = "en", dark = true, glass = false }: { c: CaptionView; reader: Lang; ui?: Lang; dark?: boolean; glass?: boolean }) {
  const s = t(ui);
  const translated = c.stage === "translated" && c.text && c.lang;
  const main = translated ? c.text! : c.original;
  const mainLang = translated ? c.lang! : c.src;
  const t1 = dark ? "text-chalk" : "text-ink";
  const t2 = dark ? "text-chalk-2" : "text-ink-2";
  const t3 = dark ? "text-chalk-3" : "text-ink-3";
  const waiting = !translated && !c.isMe && c.stage === "final" && c.src !== reader;

  return (
    <article className={`rise rounded-xl border hairline px-4 py-3 ${glass ? "bg-[rgb(24_22_20/0.52)] shadow-[inset_0_1px_0_rgb(255_255_255/0.06)] backdrop-blur-xl" : dark ? "bg-night-2" : "bg-card"}`}>
      <header className={`flex items-baseline gap-2 text-[13px] ${t3}`}>
        <span className={`font-medium ${t2}`}>{c.isMe ? s.you : c.name}</span>
        <span className="text-[12px]">{langName(ui, c.src)}</span>
        {c.photo && <span className="text-[12px]">· {s.photoTag}</span>}
        {(c.stage === "partial" || (translated && c.complete === false)) && <span className="ml-auto text-[12px]">{s.speaking}</span>}
      </header>
      <p lang={mainLang} className={`mt-1 text-[22px] leading-[1.4] ${c.stage === "partial" ? t2 : t1}`}>
        {main}
        {translated && c.complete === false && <span className={t3}> …</span>}
      </p>
      {translated && (
        <div className={`mt-2 flex gap-2 ${t3}`}>
          <svg viewBox="0 0 16 20" aria-hidden className="mt-1 h-5 w-4 shrink-0" fill="none" stroke="currentColor" strokeWidth="1.25">
            <path d="M8 0v6a6 6 0 0 0 6 6h2" strokeLinecap="round" />
          </svg>
          <div className="min-w-0">
            <p lang={c.src} className="text-[15px] leading-[1.45]">{c.original}</p>
            <p className="mt-1 font-mono text-[12px] tabular-nums">
              {LANGS[c.src].glyph} → {LANGS[c.lang!].glyph}
              {c.ms !== undefined && <> · text {secs(c.ms)}</>}
              {c.voiceMs !== undefined && (c.voiceMs < 0
                ? <> · voice {secs(c.voiceMs)} early</>
                : <> · voice {secs(c.voiceMs)}</>)}
              {c.fixed?.some((f) => f !== "self-correction") ? <> · kept {c.fixed.filter((f) => f !== "self-correction").map((f) => FIXED[f] ?? f).join(", ")}</> : null}
              {c.fixed?.includes("self-correction") ? <> · used the corrected number</> : null}
            </p>
          </div>
        </div>
      )}
      {waiting && <p className={`mt-2 text-[12px] ${t3}`}>{s.translating}</p>}
    </article>
  );
}
