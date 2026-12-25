"""Cut labels for every direction among Setu's 11 languages (110 one-way directions).

The hi/bn/en sentences are the family-call sentences from gen_data.py. For the other 8 languages
there are no such sentences, so the English ones are translated into each of them first (local
IndicTrans2): the same content, in translationese and without code-mixing. That is a known weakness,
recorded in log.md; it's checked on live speech afterwards.

Then, as in align.py, every source sentence is translated whole into every other language, its
words aligned to the translation with multilingual BERT (layer 8, awesome-align extraction), and a
cut is labelled safe when no alignment link crosses it.

Each row carries "group": the English sentence it came from (or its own text), so train.py keeps
a sentence and all its translations in the same split.

Usage: uv run --group train python spike/laal/multi.py [--per-dir N] [--only ta,te]
Resumable: translations are saved to data/laal/multi_full.jsonl as they finish.
Writes data/laal/align_multi.jsonl (the 104 new directions; the 6 hi/bn/en ones stay in
align_labels.jsonl).
"""
import argparse, json, sys, time
from pathlib import Path

import torch

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
import label  # noqa: E402
from align import Aligner, cut_labels, tgt_words  # noqa: E402
from label import MODELS, Translator, asr_like  # noqa: E402

ROOT = HERE.parents[1]
SENTS = ROOT / "data/laal/sentences.jsonl"
FULL = ROOT / "data/laal/multi_full.jsonl"
OUT = ROOT / "data/laal/align_multi.jsonl"
OLD = ("hi", "bn", "en")
NEW = ("ta", "te", "mr", "gu", "kn", "ml", "pa", "od")
LANGS = OLD + NEW
label.CODE.update({"ta": "tam_Taml", "te": "tel_Telu", "mr": "mar_Deva", "gu": "guj_Gujr",
                   "kn": "kan_Knda", "ml": "mal_Mlym", "pa": "pan_Guru", "od": "ory_Orya"})


def fold(words: list[str], lang: str) -> list[str]:
    """mBERT has no Odia (6 of 7 tokens unknown): align Odia in Devanagari letters instead. The
    Indian scripts share one Unicode layout, so the mapping is letter for letter."""
    if lang != "od":
        return words
    from indicnlp.transliterate.unicode_transliterate import UnicodeIndicTransliterator as T
    return [T.transliterate(w, "or", "hi").replace("\u095f", "\u092f").replace("\u093c", "") for w in words]


def model_of(s: str, t: str) -> str:
    return "en-indic" if s == "en" else "indic-en" if t == "en" else "indic-indic"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-dir", type=int, default=0, help="source sentences per direction (0 = all)")
    ap.add_argument("--only", default="", help="new languages to do, comma-separated (default all 8)")
    ap.add_argument("--bs", type=int, default=96)
    a = ap.parse_args()
    new = tuple(a.only.split(",")) if a.only else NEW
    t0 = time.time()

    base = [json.loads(l) for l in SENTS.open()]
    en = [r["text"] for r in base if r["lang"] == "en"]
    cache: dict[tuple, str] = {}           # (kind, src, tgt, text) -> translation
    if FULL.exists():
        for l in FULL.open():
            r = json.loads(l)
            cache[(r["kind"], r["src"], r["tgt"], r["text"])] = r["out"]
    fo = FULL.open("a")

    def run(jobs: list[tuple]):
        """jobs: (kind, src, tgt, text, input). Translate what isn't cached, model by model."""
        todo = [j for j in jobs if j[:4] not in cache]
        for mkey in MODELS:
            mine = [j for j in todo if model_of(j[1], j[2]) == mkey]
            if not mine:
                continue
            t1 = time.time()
            tr = Translator(MODELS[mkey])
            for s, t in sorted({(j[1], j[2]) for j in mine}):
                part = [j for j in mine if (j[1], j[2]) == (s, t)]
                outs = tr([j[4] for j in part], s, t, bs=a.bs)
                for j, o in zip(part, outs):
                    cache[j[:4]] = o
                    fo.write(json.dumps({"kind": j[0], "src": s, "tgt": t, "text": j[3], "out": o},
                                        ensure_ascii=False) + "\n")
                fo.flush()
                print(f"  {mkey} {s}->{t}: {len(part)} ({time.time() - t1:.0f}s so far)", flush=True)
            del tr; torch.cuda.empty_cache()

    # 1. source sentences in the 8 new languages, from the English ones (written form, punctuated)
    run([("src", "en", l, x, x) for l in new for x in en])
    sources = {l: [] for l in LANGS}       # lang -> [(text, group)]
    for r in base:
        sources[r["lang"]].append((r["text"], r["text"]))
    for l in new:
        for x in en:
            y = cache[("src", "en", l, x)]
            if "@" not in y and len(y.split()) >= 2:
                sources[l].append((y, x))
    if a.per_dir:
        sources = {l: v[:a.per_dir] for l, v in sources.items()}
    print(f"sources: { {l: len(v) for l, v in sources.items()} } ({time.time() - t0:.0f}s)", flush=True)

    # 2. every direction that involves a new language, translated whole from live-transcript form
    dirs = [(s, t) for s in LANGS for t in LANGS if s != t and (s in new or t in new)]
    run([("full", s, t, x, " ".join(asr_like(x, s))) for s, t in dirs for x, _ in sources[s]])
    print(f"translations ready ({time.time() - t0:.0f}s)", flush=True)

    # 3. align and label
    rows = []
    for s, t in dirs:
        for x, g in sources[s]:
            f = cache[("full", s, t, x)]
            w, tw = asr_like(x, s), tgt_words(f)
            if "@" in f or "u09" in f.lower() or len(w) < 2 or not tw:
                continue
            rows.append({"src": s, "tgt": t, "text": x, "group": g, "words": w, "full": f, "twords": tw})
    al = Aligner()
    links = al([(fold(r["words"], r["src"]), fold(r["twords"], r["tgt"])) for r in rows])
    done = {(s, t) for s, t in dirs}
    keep = []
    if OUT.exists():                        # rows of directions this run didn't touch
        keep = [l for l in OUT.open() if tuple(json.loads(l)[k] for k in ("src", "tgt")) not in done]
    with OUT.open("w") as out:
        out.writelines(keep)
        for r, ln in zip(rows, links):
            r["links"] = sorted(ln)
            r["y"] = cut_labels(len(r["words"]), ln)
            out.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows over {len(dirs)} directions to {OUT.relative_to(ROOT)} "
          f"({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
