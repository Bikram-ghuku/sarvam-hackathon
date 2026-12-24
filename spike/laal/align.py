"""Alignment-based cut labels: a cut is safe when no word alignment link crosses it.

For each sentence (live-transcript style: no punctuation) and listener language:
  1. translate the whole sentence once (local IndicTrans2; saved translations are reused);
  2. align source words to target words with multilingual BERT, the extraction awesome-align
     uses without fine-tuning (Dou and Neubig, 2021): layer-8 embeddings, softmax both ways,
     keep a link only where both directions give it probability above 1e-3;
  3. a cut after source word i is SAFE when every target word linked to words 1..i comes before
     every target word linked to words i+1..n, so the piece can be spoken first without
     reordering what follows (the evidence-time idea from SHIKRA §3, applied to cuts). A cut
     whose left side has no linked target word is labelled unsafe: it would say nothing.

Usage: uv run --group train python spike/laal/align.py [--limit N]
"""
import argparse, json, re, sys, time
from pathlib import Path

import torch
from transformers import AutoModel, AutoTokenizer

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from label import MODELS, Translator, asr_like  # noqa: E402

ROOT = HERE.parents[1]
SENTS = ROOT / "data/laal/sentences.jsonl"
SAVED = ROOT / "data/laal/labels.jsonl"           # earlier run: whole-sentence translations
OUT = ROOT / "data/laal/align_labels.jsonl"
LANGS = ("hi", "bn", "en")
MODEL_OF = {("hi", "en"): "indic-en", ("bn", "en"): "indic-en", ("en", "hi"): "en-indic",
            ("en", "bn"): "en-indic", ("hi", "bn"): "indic-indic", ("bn", "hi"): "indic-indic"}
LAYER, TH = 8, 1e-3


def tgt_words(text: str) -> list[str]:
    return re.sub(r"[,.?!;:।॥\"“”‘’()…\-–]", " ", text).split()


class Aligner:
    def __init__(self, name="bert-base-multilingual-cased"):
        self.tok = AutoTokenizer.from_pretrained(name)
        self.model = AutoModel.from_pretrained(name, output_hidden_states=True).cuda().eval().half()

    @torch.inference_mode()
    def _embed(self, sents: list[list[str]]):
        enc = self.tok(sents, is_split_into_words=True, return_tensors="pt", padding=True,
                       truncation=True, max_length=192).to("cuda")
        hs = self.model(**enc).hidden_states[LAYER].float()
        out = []
        for b in range(len(sents)):
            wid = enc.word_ids(b)
            keep = [k for k, w in enumerate(wid) if w is not None]
            out.append((hs[b, keep], [wid[k] for k in keep]))
        return out

    def __call__(self, pairs: list[tuple[list[str], list[str]]], bs: int = 64) -> list[set]:
        links = []
        for k in range(0, len(pairs), bs):
            chunk = pairs[k:k + bs]
            S = self._embed([s for s, _ in chunk]); T = self._embed([t for _, t in chunk])
            for (es, ws), (et, wt) in zip(S, T):
                sim = es @ et.T
                ok = (sim.softmax(1) > TH) & (sim.softmax(0) > TH)
                idx = ok.nonzero().tolist()
                links.append({(ws[i], wt[j]) for i, j in idx})
        return links


def cut_labels(n: int, links: set) -> list[int]:
    """y[i-1] for a cut after source word i (1-based), i = 1..n-1."""
    y = []
    for i in range(1, n):
        left = [t for s, t in links if s < i]
        right = [t for s, t in links if s >= i]
        if not left:
            y.append(0)
        elif not right:
            y.append(1)
        else:
            y.append(int(max(left) < min(right)))
    return y


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    t0 = time.time()
    sents = [json.loads(l) for l in SENTS.open()]
    if a.limit:
        sents = [r for l in LANGS for r in [r for r in sents if r["lang"] == l][:a.limit]]
    full = {}
    if SAVED.exists():
        for l in SAVED.open():
            r = json.loads(l)
            if "@" not in r["full"] and "u09" not in r["full"].lower():   # skip corrupted ones
                full[(r["src"], r["tgt"], r["text"])] = r["full"]
    todo = [(r["text"], r["lang"], t) for r in sents for t in LANGS if t != r["lang"]]
    missing = [x for x in todo if (x[1], x[2], x[0]) not in full]
    print(f"{len(todo)} sentence-directions; {len(missing)} need a translation", flush=True)
    for mkey, name in MODELS.items():
        need = [x for x in missing if MODEL_OF[(x[1], x[2])] == mkey]
        if not need:
            continue
        tr = Translator(name)
        for s, t in {(x[1], x[2]) for x in need}:
            xs = [x[0] for x in need if (x[1], x[2]) == (s, t)]
            outs = tr([" ".join(asr_like(x, s)) for x in xs], s, t)
            full.update({(s, t, x): o for x, o in zip(xs, outs)})
        del tr; torch.cuda.empty_cache()
    print(f"translations ready ({time.time() - t0:.0f}s)", flush=True)

    al = Aligner()
    rows = []
    for x, s, t in todo:
        f = full[(s, t, x)]
        if "@" in f or "u09" in f.lower():
            continue                                  # still corrupted after the fix: drop it
        rows.append({"src": s, "tgt": t, "text": x, "words": asr_like(x, s), "full": f, "twords": tgt_words(f)})
    links = al([(r["words"], r["twords"]) for r in rows])
    with OUT.open("w") as fo:
        for r, ln in zip(rows, links):
            r["links"] = sorted(ln)
            r["y"] = cut_labels(len(r["words"]), ln)
            fo.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"wrote {len(rows)} rows to {OUT.relative_to(ROOT)} ({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
