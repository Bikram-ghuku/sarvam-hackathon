"""MuRIL cut scorer: a pretrained Indian-language encoder fine-tuned on the alignment labels.

Streaming-faithful: for a cut after word i (1-based), the model reads only words 1..i+AHEAD, the
same prefix the live transcript would give, and is re-run on each new prefix (as it would be
on each partial). Readout: the hidden state at the last sub-token of word i and at the end of the
prefix, plus a target-language embedding, into a small head. Word embeddings are frozen so it
fits a 4 GB GPU.

Usage: uv run --group train python spike/laal/muril.py [--ahead 1] [--epochs 3]
Writes runs/laal/muril_a{A}_test.json: readiness per held-out sentence, in load()["test"] order.
"""
import argparse, json, random, sys, time
from pathlib import Path

import torch
import torch.nn as nn
from transformers import AutoModel, AutoTokenizer

sys.path.insert(0, str(Path(__file__).parent))
from train import OUTDIR, auc, f1_at, load  # noqa: E402

NAME = "google/muril-base-cased"
LANG_ID = {"hi": 0, "bn": 1, "en": 2}


class Scorer(nn.Module):
    def __init__(self):
        super().__init__()
        self.enc = AutoModel.from_pretrained(NAME)
        self.enc.embeddings.word_embeddings.weight.requires_grad_(False)
        h = self.enc.config.hidden_size
        self.tgt = nn.Embedding(3, 16)
        self.head = nn.Sequential(nn.Linear(2 * h + 16, 256), nn.GELU(), nn.Dropout(0.1), nn.Linear(256, 1))

    def forward(self, ids, att, at_cut, at_end, tgt):
        hs = self.enc(input_ids=ids, attention_mask=att).last_hidden_state
        r = torch.arange(len(ids), device=ids.device)
        return self.head(torch.cat([hs[r, at_cut], hs[r, at_end], self.tgt(tgt)], -1)).squeeze(-1)


def samples(rows, ahead):
    """One sample per cut point: (sentence index, cut index, prefix words, cut word, tgt, label)."""
    out = []
    for si, (_, y, r) in enumerate(rows):
        w = r["words"]
        for i in range(1, len(w)):
            out.append((si, i - 1, w[:min(i + ahead, len(w))], i - 1, LANG_ID[r["tgt"]], y[i - 1]))
    return out


def batchify(tok, items, dev):
    enc = tok([x[2] for x in items], is_split_into_words=True, return_tensors="pt", padding=True,
              truncation=True, max_length=96)
    at_cut, at_end = [], []
    for b, x in enumerate(items):
        wid = enc.word_ids(b)
        last = {}
        for k, w in enumerate(wid):
            if w is not None:
                last[w] = k
        at_cut.append(last.get(x[3], max(last.values())))
        at_end.append(max(last.values()))
    return (enc["input_ids"].to(dev), enc["attention_mask"].to(dev), torch.tensor(at_cut, device=dev),
            torch.tensor(at_end, device=dev), torch.tensor([x[4] for x in items], device=dev),
            torch.tensor([float(x[5]) for x in items], device=dev))


@torch.no_grad()
def predict(model, tok, smp, dev, bs=128):
    model.eval()
    order = sorted(range(len(smp)), key=lambda k: len(smp[k][2]))
    out = [0.0] * len(smp)
    for k in range(0, len(order), bs):
        idx = order[k:k + bs]
        ids, att, ac, ae, tg, _ = batchify(tok, [smp[j] for j in idx], dev)
        with torch.autocast("cuda", dtype=torch.float16):
            p = torch.sigmoid(model(ids, att, ac, ae, tg).float()).tolist()
        for j, v in zip(idx, p):
            out[j] = v
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ahead", type=int, default=1)
    ap.add_argument("--epochs", type=int, default=3)
    ap.add_argument("--bs", type=int, default=32)
    a = ap.parse_args()
    dev = "cuda"
    torch.manual_seed(0); random.seed(0)
    data = load(85, "align", a.ahead)
    S = {k: samples(v, a.ahead) for k, v in data.items()}
    print({k: len(v) for k, v in S.items()}, "cut-point samples", flush=True)
    tok = AutoTokenizer.from_pretrained(NAME)
    model = Scorer().to(dev)
    params = [p for p in model.parameters() if p.requires_grad]
    opt = torch.optim.AdamW(params, lr=3e-5, weight_decay=0.01)
    steps = a.epochs * (len(S["train"]) // a.bs)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, max_lr=3e-5, total_steps=steps, pct_start=0.06)
    scaler = torch.amp.GradScaler()
    pos = sum(x[5] for x in S["train"]); pw = torch.tensor((len(S["train"]) - pos) / pos, device=dev)
    best, best_state = -1.0, None
    step = 0
    for ep in range(a.epochs):
        model.train(); t0 = time.time()
        # bucket by length so batches pad little
        order = sorted(range(len(S["train"])), key=lambda k: (len(S["train"][k][2]), random.random()))
        batches = [order[k:k + a.bs] for k in range(0, len(order), a.bs)]
        random.shuffle(batches)
        for n, bidx in enumerate(batches):
            if step >= steps:
                break
            ids, att, ac, ae, tg, y = batchify(tok, [S["train"][j] for j in bidx], dev)
            with torch.autocast("cuda", dtype=torch.float16):
                logit = model(ids, att, ac, ae, tg)
            loss = nn.functional.binary_cross_entropy_with_logits(logit.float(), y, pos_weight=pw)
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward(); scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(params, 1.0)
            scaler.step(opt); scaler.update(); sched.step(); step += 1
            if n % 500 == 0:
                print(f"  epoch {ep + 1} batch {n}/{len(batches)} loss {loss.item():.4f} ({time.time() - t0:.0f}s)", flush=True)
        p = predict(model, tok, S["dev"], dev)
        d = auc(p, [x[5] for x in S["dev"]])
        print(f"  epoch {ep + 1}: dev AUC {d:.4f} ({time.time() - t0:.0f}s)", flush=True)
        if d > best:
            best = d
            best_state = {k: v.detach().to("cpu", copy=True) for k, v in model.state_dict().items()}
    model.load_state_dict(best_state)
    p = predict(model, tok, S["test"], dev)
    ys = [x[5] for x in S["test"]]
    rep = {"test_auc": round(auc(p, ys), 4), "test_f1_p_r@0.5": f1_at(p, ys), "dev_auc": round(best, 4),
           "params_trainable": sum(q.numel() for q in params)}
    print(f"muril_a{a.ahead}", rep, flush=True)
    per = [[] for _ in data["test"]]
    for x, v in zip(S["test"], p):
        per[x[0]].append(v)
    (OUTDIR / f"muril_a{a.ahead}_test.json").write_text(json.dumps(per))
    (OUTDIR / f"train_report_muril_a{a.ahead}.json").write_text(json.dumps(rep, indent=1))

    # CPU latency of one streaming step: a typical 12-word prefix, re-encoded from scratch
    model = model.float().cpu().eval(); torch.set_num_threads(4)
    w = data["test"][0][2]["words"][:12]
    x = (S["test"][0][0], 0, w, len(w) - 2, 0, 0)
    ids, att, ac, ae, tg, _ = batchify(tok, [x], "cpu")
    with torch.no_grad():
        for _ in range(3):
            model(ids, att, ac, ae, tg)
        t0 = time.time()
        for _ in range(20):
            model(ids, att, ac, ae, tg)
    print(f"CPU, 4 threads, {ids.shape[1]} tokens: {1000 * (time.time() - t0) / 20:.1f} ms per prefix", flush=True)


if __name__ == "__main__":
    main()
