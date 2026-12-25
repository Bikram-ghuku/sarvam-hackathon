"""Train the Laal readiness model and its ablations on the oracle labels.

A cut is labelled safe when translating the two halves separately keeps chrF >= --tau against the
whole-sentence translation. Split by sentence (hash of the text), so a test sentence is never seen
in training in any direction.

Usage: uv run --group train python spike/laal/train.py [--tau 85]
"""
import argparse, json, random, sys, time, zlib
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).parent))
import model as M  # noqa: E402
from model import Laal, collate, encode  # noqa: E402

ROOT = Path(__file__).resolve().parents[2]
LABELS = ROOT / "data" / "laal" / "labels.jsonl"
LLM_RUNS = [ROOT / "data" / "laal" / f"llm_labels_s{s}.jsonl" for s in (1, 2, 3)]
_NEG = {"not", "no", "never", "नहीं", "मत", "न", "না", "নয়", "নয়", "নি"}


def llm_votes() -> dict:
    """sarvam-105b cut labels, three runs: a cut counts when at least two runs agree. Hard
    filters on top: never cut before a negation, never inside a number."""
    import sys as _s
    _s.path.insert(0, str(ROOT / "src"))
    from setu import policy
    runs = [{(r["src"], r["tgt"], r["text"]): r for r in map(json.loads, f.open())} for f in LLM_RUNS if f.exists()]
    out = {}
    for key, r in runs[0].items():
        got = [run[key]["cuts"] for run in runs if key in run]
        if len(got) < 2:
            continue
        w = r["words"]
        votes = [sum(i in set(c) for c in got) for i in range(1, len(w))]
        y = []
        for i, v in enumerate(votes, 1):
            ok = v * 2 > len(got)
            if ok and (policy.norm(w[i]) in _NEG or policy._is_number(w[i - 1]) or policy._is_number(w[i])):
                ok = False
            y.append(int(ok))
        out[key] = {"words": w, "y": y, "votes": votes, "n_runs": len(got), "src": r["src"], "tgt": r["tgt"],
                    "text": r["text"]}
    return out
OUTDIR = ROOT / "runs" / "laal"


def split_of(text: str) -> str:
    h = zlib.crc32(text.encode()) % 10
    return "test" if h == 0 else "dev" if h == 1 else "train"


ALIGN = ROOT / "data" / "laal" / "align_labels.jsonl"
MULTI = ROOT / "data" / "laal" / "align_multi.jsonl"      # the other 104 directions (multi.py)


def load(tau: float = 85, source: str = "align", ahead: int = 1, multi: bool = False):
    data = {"train": [], "dev": [], "test": []}
    if source == "align":
        files = [ALIGN] + ([MULTI] if multi and MULTI.exists() else [])
        for f in files:
            for l in f.open():
                r = json.loads(l)
                if len(r["words"]) < 3:
                    continue
                # a sentence and its translations into other languages share a split
                data[split_of(r.get("group", r["text"]))].append(
                    (encode(r["words"], r["src"], r["tgt"], ahead), r["y"], {k: r[k] for k in ("src", "tgt", "text")}))
        return data
    if source == "llm":
        for key, r in llm_votes().items():
            if len(r["words"]) < 3:
                continue
            data[split_of(r["text"])].append((encode(r["words"], r["src"], r["tgt"]), r["y"], r))
        return data
    for l in LABELS.open():
        r = json.loads(l)
        if len(r["words"]) < 3:
            continue
        x = encode(r["words"], r["src"], r["tgt"])
        y = [int(q >= tau) for q in r["q"]]
        data[split_of(r["text"])].append((x, y, r))
    return data


def auc(scores: list[float], ys: list[int]) -> float:
    pairs = sorted(zip(scores, ys))
    pos = sum(ys); neg = len(ys) - pos
    if not pos or not neg:
        return float("nan")
    rank_sum, i = 0.0, 0
    while i < len(pairs):           # average ranks over ties
        j = i
        while j < len(pairs) and pairs[j][0] == pairs[i][0]:
            j += 1
        r = (i + j + 1) / 2
        rank_sum += r * sum(y for _, y in pairs[i:j])
        i = j
    return (rank_sum - pos * (pos + 1) / 2) / (pos * neg)


def scores(model, rows, dev="cuda"):
    out_s, out_y = [], []
    model.eval()
    for k in range(0, len(rows), 256):
        chunk = rows[k:k + 256]
        b = {kk: v.to(dev) for kk, v in collate([x for x, _, _ in chunk], [y for _, y, _ in chunk]).items()}
        p = model.readiness(b).cpu()
        for j, (_, y, _) in enumerate(chunk):
            out_s += p[j, :len(y)].tolist(); out_y += y
    return out_s, out_y


def f1_at(s, y, th=0.5):
    tp = sum(1 for a, b in zip(s, y) if a >= th and b); fp = sum(1 for a, b in zip(s, y) if a >= th and not b)
    fn = sum(1 for a, b in zip(s, y) if a < th and b)
    p = tp / (tp + fp) if tp + fp else 0.0; r = tp / (tp + fn) if tp + fn else 0.0
    return round(2 * p * r / (p + r), 3) if p + r else 0.0, round(p, 3), round(r, 3)


def train(kind: str, data, epochs: int, dev="cuda", seed=0, ahead=1, dim=64, hidden=128):
    torch.manual_seed(seed); random.seed(seed)
    model = Laal(kind, ahead=ahead, dim=dim, hidden=hidden, buckets=M.BUCKETS).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=3e-3 if kind == "lr" else 2e-3, weight_decay=1e-4)
    rows = data["train"]
    pos = sum(sum(y) for _, y, _ in rows); tot = sum(len(y) for _, y, _ in rows)
    pw = (tot - pos) / max(pos, 1)
    best, best_state = -1, None
    for ep in range(epochs):
        model.train(); random.shuffle(rows); t0 = time.time(); total = 0.0
        for k in range(0, len(rows), 64):
            chunk = rows[k:k + 64]
            b = {kk: v.to(dev) for kk, v in collate([x for x, _, _ in chunk], [y for _, y, _ in chunk]).items()}
            loss = model.loss(b, pos_weight=pw)
            opt.zero_grad(); loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), 5.0); opt.step()
            total += loss.item() * len(chunk)
        s, y = scores(model, data["dev"], dev)
        a = auc(s, y)
        print(f"  {kind} epoch {ep + 1}: loss {total / len(rows):.4f}  dev AUC {a:.4f}  ({time.time() - t0:.0f}s)", flush=True)
        if a > best:
            best, best_state = a, {k: v.detach().clone() for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    return model, best


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tau", type=float, default=85)
    ap.add_argument("--epochs", type=int, default=12)
    ap.add_argument("--kinds", default="lr,gru,gru_crf")
    ap.add_argument("--labels", default="align", choices=["align", "llm", "chrf"])
    ap.add_argument("--ahead", type=int, default=1, help="lookahead words the model sees (0, 1, 2)")
    ap.add_argument("--multi", action="store_true", help="add the 104 other directions (11 languages)")
    ap.add_argument("--dim", type=int, default=64)
    ap.add_argument("--hidden", type=int, default=128)
    ap.add_argument("--buckets", type=int, default=17, help="log2 of the n-gram hash table size")
    ap.add_argument("--tag", default="")
    a = ap.parse_args()
    M.BUCKETS = 1 << a.buckets
    data = load(a.tau, a.labels, a.ahead, a.multi)
    tag = ("" if a.ahead == 1 else f"_a{a.ahead}") + (f"_{a.tag}" if a.tag else "")
    for k, v in data.items():
        n = sum(len(y) for _, y, _ in v); p = sum(sum(y) for _, y, _ in v)
        print(f"{k}: {len(v)} sentence-directions, {n} cut points, {p / max(n, 1):.1%} safe")
    OUTDIR.mkdir(parents=True, exist_ok=True)
    report = {"tau": a.tau, "labels": a.labels}
    for kind in a.kinds.split(","):
        model, best = train(kind, data, a.epochs if kind != "lr" else 6, ahead=a.ahead, dim=a.dim, hidden=a.hidden)
        s, y = scores(model, data["test"])
        per_dir = {}
        for d in sorted({(r["src"], r["tgt"]) for _, _, r in data["test"]}):
            rows = [x for x in data["test"] if (x[2]["src"], x[2]["tgt"]) == d]
            ds, dy = scores(model, rows)
            per_dir[">".join(d)] = {"n": len(rows), "auc": round(auc(ds, dy), 4),
                                   "f1_p_r@0.6": f1_at(ds, dy, 0.6), "safe": round(sum(dy) / max(len(dy), 1), 3)}
        (OUTDIR / f"per_dir_{kind}{tag}.json").write_text(json.dumps(per_dir, indent=1))
        n_params = sum(p.numel() for p in model.parameters())
        report[kind + tag] = {"test_auc": round(auc(s, y), 4), "test_f1_p_r@0.5": f1_at(s, y), "dev_auc": round(best, 4),
                        "params": n_params}
        print(kind + tag, report[kind + tag], flush=True)
        torch.save({"kind": kind, "ahead": a.ahead, "state": model.state_dict(), "tau": a.tau,
                    "dim": a.dim, "hidden": a.hidden, "buckets": a.buckets, "langs": list(M.LANG_ID)},
                   OUTDIR / f"{kind}{tag}.pt")
    rp = OUTDIR / f"train_report{tag}.json"
    rp.write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
