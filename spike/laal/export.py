"""Export a trained Laal model to numpy for the server, and check both give the same readiness.

Usage: uv run --group train python spike/laal/export.py [--kind gru_a0] [--threshold 0.5]
Writes runs/laal/laal.npz, which setu.laal loads.
"""
import argparse, json, sys
from pathlib import Path

import numpy as np
import torch

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from model import Laal, collate, encode  # noqa: E402

ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from setu.laal import Readiness  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--kind", default="gru_a0", help="checkpoint name in runs/laal")
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--pairs", default="", help="file with the directions to enable, one src>tgt per line "
                    "(default: every direction among the model's languages)")
    a = ap.parse_args()
    import model as M
    ck = torch.load(ROOT / f"runs/laal/{a.kind}.pt")
    A = ck.get("ahead", 1)
    M.BUCKETS = 1 << ck.get("buckets", 17)
    langs = ck.get("langs", ["hi", "bn", "en"])
    M.LANG_ID = {l: k for k, l in enumerate(langs)}
    m = Laal(ck["kind"], ahead=A, dim=ck.get("dim", 64), hidden=ck.get("hidden", 128), buckets=M.BUCKETS)
    m.load_state_dict(ck["state"]); m.eval()
    pairs = (Path(a.pairs).read_text().split() if a.pairs
             else [f"{x}>{y}" for x in langs for y in langs if x != y])
    sd = {k: v.numpy().astype(np.float32) for k, v in m.state_dict().items()}
    extra = {"trans": sd["crf.trans"], "start": sd["crf.start"]} if "crf.trans" in sd else {}
    out = ROOT / "runs/laal/laal.npz"
    np.savez_compressed(out, emb=sd["emb.weight"].astype(np.float16), lang=sd["lang.weight"],
                        langs=np.array(langs), pairs=np.array(pairs),
                        w_ih=sd["gru.weight_ih_l0"], w_hh=sd["gru.weight_hh_l0"],
                        b_ih=sd["gru.bias_ih_l0"], b_hh=sd["gru.bias_hh_l0"],
                        out_w=sd["out.weight"], out_b=sd["out.bias"], ahead=np.int32(A),
                        threshold=np.float32(a.threshold), **extra)
    r = Readiness(out)
    worst = 0.0
    multi = ROOT / "data/laal/align_multi.jsonl"
    rows = list((ROOT / "data/laal/align_labels.jsonl").open())[:150]
    rows += list(multi.open())[::500][:150] if multi.exists() and len(langs) > 3 else []
    for l in rows:
        row = json.loads(l)
        w, s, t = row["words"], row["src"], row["tgt"]
        if len(w) < 3:
            continue
        a_ = m.readiness(collate([encode(w, s, t, A)]))[0].tolist()
        b_ = r(w, s, t)
        worst = max(worst, max(abs(x - y) for x, y in zip(a_, b_)))
    print(f"wrote {out.relative_to(ROOT)} from {a.kind} (ahead {A}, threshold {a.threshold}, "
          f"{out.stat().st_size / 1e6:.1f} MB, {len(pairs)} directions); "
          f"max difference torch vs numpy over {len(rows)} sentences: {worst:.2e}")


if __name__ == "__main__":
    main()
