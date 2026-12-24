"""Score cutting policies on held-out sentences.

Latency, from the cuts alone:
  lag      average lagging over source words: how many more words the speaker has said by the
           time a word's piece goes out (each piece leaves once the word after the cut is heard).
           Waiting for the end is the worst case; lower is better.
  first    how many words before the end of the sentence the first piece goes out
  pieces   pieces per sentence (each one is a translation call)

Agreement with the held-out sarvam-105b majority labels: cut precision, recall, F1.

Safety, on a sample: every piece a policy would speak is translated (local IndicTrans2) and
sarvam-105b, shown the whole sentence and its full translation, marks each spoken piece OK,
MINOR (awkward, meaning right) or WRONG (misleading or later contradicted). wrong% is the share
of spoken pieces marked WRONG. chrF of the joined pieces against the full translation is kept as
a secondary, surface-level number.

Usage: uv run --group train python spike/laal/evaluate.py [--judge 120]
"""
import argparse, asyncio, json, random, re, statistics, sys, time
from pathlib import Path

import httpx
import torch

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from model import Laal, collate  # noqa: E402
from train import load  # noqa: E402

ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from setu import policy, sarvam  # noqa: E402

MIN = policy.MIN_WORDS
NAME = {"hi": "Hindi", "bn": "Bengali", "en": "English"}
MODEL_OF = {("hi", "en"): "indic-en", ("bn", "en"): "indic-en", ("en", "hi"): "en-indic",
            ("en", "bn"): "en-indic", ("hi", "bn"): "indic-indic", ("bn", "hi"): "indic-indic"}


def cuts_threshold(p, words, th, ahead=1):
    cuts, last = [], 0
    for i in range(1, len(words)):
        if i - last < MIN or policy._is_number(words[i - 1]) or (ahead and policy._is_number(words[i])):
            continue
        if p[i - 1] >= th:
            cuts.append(i); last = i
    return cuts


def cuts_rules(words, lang):
    c = policy.Committer(lang)
    cuts, done = [], 0
    for i in range(1, len(words) + 1):
        for piece in c.feed(" ".join(words[:i])):
            done += len(piece.split()); cuts.append(done)
    return cuts


def lag(words, cuts, ahead=1):
    """Words heard before each word's piece can go: a cut after word c is decided once
    c + ahead words are in."""
    n, out, start = len(words), [], 0
    for c in cuts + [n]:
        d = min(c + ahead, n)
        out += [d - j for j in range(start + 1, c + 1)]
        start = c
    return statistics.mean(out)


def prf(pred, gold):
    tp = len(set(pred) & set(gold))
    p = tp / len(pred) if pred else 1.0
    r = tp / len(gold) if gold else 1.0
    return p, r


JUDGE = """A live interpreter on a family phone call cut a {src} sentence into pieces and spoke the
{tgt} translation of each piece as soon as it was cut. Spoken pieces can't be taken back.

Whole sentence ({src}): {sentence}
Its full translation ({tgt}): {full}

Pieces as spoken, in order:
{pieces}

For each spoken piece, compared with what the whole sentence means: OK (correct, nothing to
take back), MINOR (awkward or incomplete but not misleading), or WRONG (says something false or
misleading, or later words contradict or change it).
Return only JSON: {{"1": "OK", "2": "WRONG", ...}}"""


async def judge_all(items):
    sem = asyncio.Semaphore(8)
    async with httpx.AsyncClient() as http:
        async def one(it):
            listing = "\n".join(f"{k}. {p}" for k, p in enumerate(it["spoken"], 1))
            msg = JUDGE.format(src=NAME[it["src"]], tgt=NAME[it["tgt"]], sentence=it["sentence"],
                               full=it["full"], pieces=listing)
            async with sem:
                for attempt in range(3):
                    try:
                        out = await sarvam.chat(http, [{"role": "user", "content": msg}],
                                                path="/v1/chat/completions", reasoning_effort=None,
                                                temperature=0.0, max_tokens=400, seed=attempt)
                        found = re.findall(r"\{[^{}]*\}", out, re.S)
                        v = json.loads(found[-1])
                        return [str(v.get(str(k), "OK")).upper() for k in range(1, len(it["spoken"]) + 1)]
                    except Exception:
                        continue
            return None
        return await asyncio.gather(*(one(it) for it in items))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge", type=int, default=0, help="sentences judged per policy (0 = skip)")
    a = ap.parse_args()
    t0 = time.time()
    test = load(85, "align")["test"]
    print(f"{len(test)} held-out sentence-directions", flush=True)

    ready, AHEAD = {}, {}
    tests = {A: load(85, "align", A)["test"] for A in (0, 1, 2)}
    for kind, A in [(k + t, A) for k in ("lr", "gru", "gru_crf") for t, A in (("_a0", 0), ("", 1), ("_a2", 2))]:
        f = ROOT / "runs/laal" / f"{kind}.pt"
        if not f.exists():
            continue
        ck = torch.load(f)
        m = Laal(ck["kind"], ahead=A).cuda(); m.load_state_dict(ck["state"]); m.eval()
        ps = []
        AHEAD[kind] = A
        for k in range(0, len(test), 256):
            chunk = tests[A][k:k + 256]
            b = {kk: v.cuda() for kk, v in collate([x for x, _, _ in chunk], [y for _, y, _ in chunk]).items()}
            r = m.readiness(b).cpu()
            ps += [r[j, :len(y)].tolist() for j, (_, y, _) in enumerate(chunk)]
        ready[kind] = ps
    for A in (0, 1, 2):
        f = ROOT / "runs/laal" / f"muril_a{A}_test.json"
        if f.exists():
            ready[f"muril_a{A}"] = json.loads(f.read_text()); AHEAD[f"muril_a{A}"] = A

    pol = {"wait for the end": lambda i, r: [],
           "every 4 words": lambda i, r: list(range(4, len(r["words"]), 4)),
           "hand rules": lambda i, r: cuts_rules(r["words"], r["src"]),
           "alignment labels (reference)": lambda i, r: cuts_threshold([float(v) for v in r["y"]], r["words"], 0.5)}
    ahead_of = {"wait for the end": 0, "every 4 words": 0, "hand rules": 1, "alignment labels (reference)": 0}
    for kind in ready:
        for th in (0.3, 0.5, 0.7):
            name = f"{kind} @{th}"
            pol[name] = (lambda kind, th: lambda i, r: cuts_threshold(ready[kind][i], r["words"], th, AHEAD[kind]))(kind, th)
            ahead_of[name] = AHEAD[kind]

    rows = {}
    plans = {}
    for name, f in pol.items():
        lags, firsts, npcs, P, R = [], [], [], [], []
        n_cuts = n_unsafe = 0
        plans[name] = []
        for i, (_, y, r) in enumerate(test):
            cuts = sorted(set(f(i, r)))
            plans[name].append(cuts)
            w = r["words"]; n = len(w)
            A = ahead_of[name]
            lags.append(lag(w, cuts, A)); npcs.append(len(cuts) + 1)
            firsts.append(n - (min(cuts[0] + A, n) if cuts else n))
            p, rr = prf(cuts, [k + 1 for k, v in enumerate(y) if v]); P.append(p); R.append(rr)
            n_cuts += len(cuts); n_unsafe += sum(1 for c in cuts if not y[c - 1])
        p, rr = statistics.mean(P), statistics.mean(R)
        rows[name] = {"lag_words": round(statistics.mean(lags), 2), "first_piece_words_before_end": round(statistics.mean(firsts), 2),
                      "pieces": round(statistics.mean(npcs), 2), "cut_P": round(p, 3), "cut_R": round(rr, 3),
                      "cut_F1": round(2 * p * rr / (p + rr), 3) if p + rr else 0.0,
                      "unsafe_cuts_%": round(100 * n_unsafe / n_cuts, 1) if n_cuts else 0.0}

    if a.judge:
        from label import MODELS, Translator, quality
        random.seed(0)
        sample = random.sample(range(len(test)), min(a.judge, len(test)))
        judged = [n for n in pol if n != "wait for the end"]
        need = {}
        for i in sample:
            r = test[i][2]; w = r["words"]
            need.setdefault((r["src"], r["tgt"]), set()).add(" ".join(w))
            for name in judged:
                start = 0
                for c in plans[name][i] + [len(w)]:
                    need[(r["src"], r["tgt"])].add(" ".join(w[start:c])); start = c
        trans = {}
        for mkey, mname in MODELS.items():
            dirs = [d for d in need if MODEL_OF[d] == mkey]
            if not dirs:
                continue
            tr = Translator(mname)
            for s, t in dirs:
                xs = sorted(need[(s, t)])
                trans.update({(s, t, x): o for x, o in zip(xs, tr(xs, s, t))})
            del tr; torch.cuda.empty_cache()
        items, owner = [], []
        for name in judged:
            for i in sample:
                r = test[i][2]; w = r["words"]
                cuts = plans[name][i]
                if not cuts:
                    continue                      # one piece = the whole sentence: nothing early to judge
                pieces, start = [], 0
                for c in cuts + [len(w)]:
                    pieces.append(trans[(r["src"], r["tgt"], " ".join(w[start:c]))]); start = c
                full = trans[(r["src"], r["tgt"], " ".join(w))]
                items.append({"src": r["src"], "tgt": r["tgt"], "sentence": r["text"], "full": full,
                              "spoken": pieces})
                owner.append((name, quality(" ".join(pieces), full)))
        print(f"judging {len(items)} cut sentences with sarvam-105b ...", flush=True)
        verdicts = asyncio.run(judge_all(items))
        agg = {}
        for (name, q), v in zip(owner, verdicts):
            g = agg.setdefault(name, {"pieces": 0, "wrong": 0, "minor": 0, "chrf": []})
            g["chrf"].append(q)
            if v:
                # the last piece is said after the sentence ended; early pieces are the risk
                early = v[:-1]
                g["pieces"] += len(early); g["wrong"] += sum(x == "WRONG" for x in early)
                g["minor"] += sum(x == "MINOR" for x in early)
        for name, g in agg.items():
            rows[name]["early_pieces_judged"] = g["pieces"]
            rows[name]["wrong_%"] = round(100 * g["wrong"] / max(g["pieces"], 1), 1)
            rows[name]["minor_%"] = round(100 * g["minor"] / max(g["pieces"], 1), 1)
            rows[name]["chrF_secondary"] = round(statistics.mean(g["chrf"]), 1)
        print(f"judge cost so far ~Rs{sarvam._spent:.2f}")

    cols = ["lag_words", "first_piece_words_before_end", "pieces", "unsafe_cuts_%", "cut_F1", "wrong_%", "chrF_secondary"]
    w = max(len(n) for n in rows)
    print("\n" + f"{'policy':{w}}  " + "  ".join(f"{c:>12}" for c in cols))
    for n, r in rows.items():
        print(f"{n:{w}}  " + "  ".join(f"{str(r.get(c, '-')):>12}" for c in cols))
    (ROOT / "runs/laal/eval.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    print(f"\n({time.time() - t0:.0f}s)")


if __name__ == "__main__":
    main()
