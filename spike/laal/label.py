"""Oracle labels for the Laal readiness model, from a local translator (no Sarvam credits).

For a sentence x of n words, translated into target t, a cut after word i is scored by how much
translating the two halves separately loses against translating the whole:

    q_i = chrF( T(x[:i]) + " " + T(x[i:]),  T(x) )

This matches how Setu uses a cut: each piece is translated on its own. Inspired by the
meaning-unit oracle of Zhang et al. (EMNLP 2020), which compares prefix translations with the
full-sentence translation.

Input text is made to look like live speech-to-text: no punctuation, English lowercased.

Translator: IndicTrans2 distilled (AI4Bharat, MIT licence), greedy, fp16 on the GPU.
Usage: uv run --group train python spike/laal/label.py [--limit N]
"""
import argparse, json, re, sys, time
from pathlib import Path

import torch
from sacrebleu.metrics import CHRF
from transformers import AutoModelForSeq2SeqLM, AutoTokenizer
from IndicTransToolkit.processor import IndicProcessor

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "data" / "laal" / "sentences.jsonl"
OUT = ROOT / "data" / "laal" / "labels.jsonl"
CODE = {"hi": "hin_Deva", "bn": "ben_Beng", "en": "eng_Latn"}
MODELS = {
    "indic-en": "ai4bharat/indictrans2-indic-en-dist-200M",
    "en-indic": "ai4bharat/indictrans2-en-indic-dist-200M",
    "indic-indic": "ai4bharat/indictrans2-indic-indic-dist-320M",
}
PAIRS = {"indic-en": [("hi", "en"), ("bn", "en")], "en-indic": [("en", "hi"), ("en", "bn")],
         "indic-indic": [("hi", "bn"), ("bn", "hi")]}
chrf = CHRF()


def asr_like(text: str, lang: str) -> list[str]:
    t = re.sub(r"[,.?!;:।॥\"“”‘’()…]", " ", text)
    t = re.sub(r"(?<!\w)'|'(?!\w)", " ", t)
    if lang == "en":
        t = t.lower()
    return t.split()


def plain(text: str) -> str:
    """Compare words, not punctuation or capitals: halves end with a full stop mid-sentence."""
    return " ".join(re.sub(r"[,.?!;:।॥\"“”‘’()…\-–]", " ", text).lower().split())


def quality(joined: str, full: str) -> float:
    return round(chrf.sentence_score(plain(joined), [plain(full)]).score, 1)


def bn_safe(text: str) -> str:
    """IndicTrans2's toolkit maps Bengali to Devanagari and can't map য় ড় ঢ়: it leaks a raw
    "\\u09BC" into the translation (28% of bn->en outputs were corrupted). Their base letters
    translate cleanly and carry the same word."""
    return (text.replace("\u09df", "\u09af").replace("\u09dc", "\u09a1")
            .replace("\u09dd", "\u09a2").replace("\u09bc", ""))


class Translator:
    def __init__(self, name: str):
        self.tok = AutoTokenizer.from_pretrained(name, trust_remote_code=True)
        self.model = AutoModelForSeq2SeqLM.from_pretrained(
            name, trust_remote_code=True, torch_dtype=torch.float16).to("cuda").eval()
        self.ip = IndicProcessor(inference=True)

    @torch.inference_mode()
    def __call__(self, texts: list[str], src: str, tgt: str, bs: int = 96) -> list[str]:
        out = [None] * len(texts)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))   # similar lengths batch well
        for k in range(0, len(order), bs):
            idx = order[k:k + bs]
            src_texts = [bn_safe(texts[i]) if src == "bn" else texts[i] for i in idx]
            batch = self.ip.preprocess_batch(src_texts, src_lang=CODE[src], tgt_lang=CODE[tgt])
            enc = self.tok(batch, truncation=True, padding="longest", return_tensors="pt",
                           return_attention_mask=True).to("cuda")
            gen = self.model.generate(**enc, use_cache=True, min_length=0, max_length=96,
                                      num_beams=1, do_sample=False)
            dec = self.tok.batch_decode(gen, skip_special_tokens=True, clean_up_tokenization_spaces=True)
            for i, d in zip(idx, self.ip.postprocess_batch(dec, lang=CODE[tgt])):
                out[i] = d
        return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="sentences per language (0 = all)")
    a = ap.parse_args()
    sents: dict[str, list[str]] = {}
    for l in SRC.open():
        r = json.loads(l)
        sents.setdefault(r["lang"], []).append(r["text"])
    if a.limit:
        sents = {k: v[:a.limit] for k, v in sents.items()}
    done = set()
    if OUT.exists():
        for l in OUT.open():
            r = json.loads(l); done.add((r["src"], r["tgt"], r["text"]))
    for mkey, name in MODELS.items():
        pairs = [(s, t) for s, t in PAIRS[mkey] if any((s, t, x) not in done for x in sents.get(s, []))]
        if not pairs:
            continue
        t0 = time.time()
        tr = Translator(name)
        print(f"loaded {name} in {time.time() - t0:.0f}s", flush=True)
        for src, tgt in pairs:
            todo = [x for x in sents.get(src, []) if (src, tgt, x) not in done]
            words = [asr_like(x, src) for x in todo]
            # every text to translate: the whole sentence, and both halves at every cut
            jobs, where = [], []
            for si, w in enumerate(words):
                jobs.append(" ".join(w)); where.append((si, "full", 0))
                for i in range(1, len(w)):
                    jobs.append(" ".join(w[:i])); where.append((si, "pre", i))
                    jobs.append(" ".join(w[i:])); where.append((si, "suf", i))
            t0 = time.time()
            outs = tr(jobs, src, tgt)
            print(f"{src}->{tgt}: {len(todo)} sentences, {len(jobs)} translations in {time.time() - t0:.0f}s",
                  flush=True)
            res = [{"full": None, "pre": {}, "suf": {}} for _ in todo]
            for (si, kind, i), o in zip(where, outs):
                if kind == "full":
                    res[si]["full"] = o
                else:
                    res[si][kind][i] = o
            with OUT.open("a") as f:
                for x, w, r in zip(todo, words, res):
                    q = [quality(r["pre"][i] + " " + r["suf"][i], r["full"]) for i in range(1, len(w))]
                    f.write(json.dumps({"src": src, "tgt": tgt, "text": x, "words": w, "full": r["full"],
                                        "pre": [r["pre"][i] for i in range(1, len(w))],
                                        "suf": [r["suf"][i] for i in range(1, len(w))], "q": q},
                                       ensure_ascii=False) + "\n")
        del tr
        torch.cuda.empty_cache()


if __name__ == "__main__":
    main()
