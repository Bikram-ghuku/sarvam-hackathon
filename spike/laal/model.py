"""The Laal readiness model: after each word of a live transcript, how safe is it to cut here?

Input at position i (a cut between word i-1 and word i):
  - the last word before the cut and the word after it (the one-word lookahead the stream gives),
    each as mean-pooled hashed character n-grams (fastText style, so unseen words and spelling
    noise still land near their relatives);
  - the rule signals from setu.policy (verb ending, conjunction next, number, function word);
  - source and target language.
A one-way GRU reads them left to right (it never sees the future), and a linear-chain CRF on top
learns how cut/no-cut decisions follow each other. Streaming, the readiness at word i is the
CRF's filtered marginal p(cut_i | words up to i+1), from the forward algorithm.

Variants for the ablation: "lr" (logistic regression on rule signals and languages only),
"gru" (GRU with a per-word softmax), "gru_crf" (the full model).
"""
import sys
import zlib
from pathlib import Path

import torch
import torch.nn as nn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from setu import policy  # noqa: E402

# The order is fixed: the exported file stores it ("langs") and the server reads it from there.
LANG_ID = {l: k for k, l in enumerate(("hi", "bn", "en", "ta", "te", "mr", "gu", "kn", "ml", "pa", "od"))}
BUCKETS = 1 << 17
NGRAMS = (2, 3, 4)
MAXG = 24                       # n-grams kept per word
N_FEATS = 9


def grams(word: str) -> list[int]:
    w = f"<{policy.norm(word)}>"
    g = [w] + [w[i:i + n] for n in NGRAMS for i in range(len(w) - n + 1)]
    return [1 + zlib.crc32(x.encode()) % (BUCKETS - 1) for x in g[:MAXG]]   # BUCKETS: see train.py --buckets


def rule_feats(words: list[str], i: int, lang: str, ahead: int = 1) -> list[float]:
    """Signals for a cut before words[i] (words[i] may not exist yet: end of what we've heard).
    With ahead=0 the next word is unknown, so the signals that read it are zero."""
    prev = words[i - 1]
    nxt = words[i] if i < len(words) and ahead > 0 else ""
    np_, nn_ = policy.norm(prev), policy.norm(nxt)
    return [
        float(policy._is_number(prev)),
        float(bool(nxt) and policy._is_number(nxt)),
        float(policy._verb_end(prev, lang)),
        float(nn_ in policy._CONJ.get(lang, ())),
        float(np_ in policy._NO_END_N.get(lang, ())),     # no lists for the 8 newer languages: 0
        float(policy._bad_end(words, i, lang)) if nxt else float(policy._is_number(prev)),
        min(len(np_), 12) / 12,
        min(i, 24) / 24,
        0.0,
    ]


def encode(words: list[str], src: str, tgt: str, ahead: int = 1) -> dict:
    """Positions 1..n-1: a cut after words[i-1], seeing the next `ahead` words (0, 1 or 2).
    "next" holds one n-gram list per lookahead word, empty past the end of the sentence."""
    pos = range(1, len(words))
    return {
        "prev": [grams(words[i - 1]) for i in pos],
        "next": [[grams(words[i + k]) if i + k < len(words) else [] for k in range(ahead)] for i in pos],
        "feats": [rule_feats(words, i, src, ahead) for i in pos],
        "src": LANG_ID[src], "tgt": LANG_ID[tgt], "ahead": ahead,
    }


def pad_grams(seqs: list[list[list[int]]]) -> torch.Tensor:
    T = max(len(s) for s in seqs)
    out = torch.zeros(len(seqs), T, MAXG, dtype=torch.long)
    for b, s in enumerate(seqs):
        for t, g in enumerate(s):
            out[b, t, :len(g)] = torch.tensor(g)
    return out


def collate(items: list[dict], labels: list[list[int]] | None = None) -> dict:
    T = max(len(x["feats"]) for x in items)
    B = len(items)
    feats = torch.zeros(B, T, N_FEATS)
    mask = torch.zeros(B, T, dtype=torch.bool)
    y = torch.zeros(B, T, dtype=torch.long)
    for b, x in enumerate(items):
        n = len(x["feats"])
        feats[b, :n] = torch.tensor(x["feats"])
        mask[b, :n] = True
        if labels is not None:
            y[b, :n] = torch.tensor(labels[b])
    A = items[0]["ahead"]
    nxt = torch.zeros(B, T, A, MAXG, dtype=torch.long)
    for b, x in enumerate(items):
        for t, ws in enumerate(x["next"]):
            for k, g in enumerate(ws):
                nxt[b, t, k, :len(g)] = torch.tensor(g)
    return {"prev": pad_grams([x["prev"] for x in items]), "next": nxt,
            "feats": feats, "mask": mask, "y": y,
            "src": torch.tensor([x["src"] for x in items]), "tgt": torch.tensor([x["tgt"] for x in items])}


class CRF(nn.Module):
    """Linear-chain CRF over {no cut, cut} with masked (right-padded) sequences."""

    def __init__(self, k: int = 2):
        super().__init__()
        self.trans = nn.Parameter(torch.zeros(k, k))
        self.start = nn.Parameter(torch.zeros(k))

    def nll(self, em: torch.Tensor, y: torch.Tensor, mask: torch.Tensor) -> torch.Tensor:
        B, T, K = em.shape
        score = self.start[y[:, 0]] + em[:, 0].gather(1, y[:, :1]).squeeze(1)
        alpha = self.start + em[:, 0]
        for t in range(1, T):
            m = mask[:, t]
            step = self.trans[y[:, t - 1], y[:, t]] + em[:, t].gather(1, y[:, t:t + 1]).squeeze(1)
            score = score + step * m
            nxt = torch.logsumexp(alpha.unsqueeze(2) + self.trans + em[:, t].unsqueeze(1), dim=1)
            alpha = torch.where(m.unsqueeze(1), nxt, alpha)
        return (torch.logsumexp(alpha, 1) - score).mean()

    def filtered(self, em: torch.Tensor) -> torch.Tensor:
        """p(y_t | x_<=t) for every t: what a streaming decoder can know."""
        alpha = self.start + em[:, 0]
        out = [alpha.log_softmax(-1)]
        for t in range(1, em.shape[1]):
            alpha = torch.logsumexp(alpha.unsqueeze(2) + self.trans + em[:, t].unsqueeze(1), dim=1)
            out.append(alpha.log_softmax(-1))
        return torch.stack(out, 1).exp()


class Laal(nn.Module):
    def __init__(self, kind: str = "gru_crf", dim: int = 64, hidden: int = 128, ahead: int = 1,
                 buckets: int = BUCKETS):
        super().__init__()
        self.kind, self.ahead = kind, ahead
        self.lang = nn.Embedding(len(LANG_ID), 8)
        if kind == "lr":
            self.out = nn.Linear(N_FEATS + 16, 2)
            return
        self.emb = nn.EmbeddingBag(buckets, dim, mode="mean", padding_idx=0)
        self.gru = nn.GRU((1 + ahead) * dim + N_FEATS + 16, hidden, batch_first=True)
        self.out = nn.Linear(hidden, 2)
        if kind == "gru_crf":
            self.crf = CRF()

    def _words(self, g: torch.Tensor) -> torch.Tensor:
        B, T, G = g.shape
        return self.emb(g.view(B * T, G)).view(B, T, -1)

    def emissions(self, b: dict) -> torch.Tensor:
        T = b["feats"].shape[1]
        lang = torch.cat([self.lang(b["src"]), self.lang(b["tgt"])], -1).unsqueeze(1).expand(-1, T, -1)
        if self.kind == "lr":
            return self.out(torch.cat([b["feats"], lang], -1))
        B, T, A, G = b["next"].shape
        nxt = [self._words(b["next"].reshape(B, T * A, G)).view(B, T, -1)] if A else []
        x = torch.cat([self._words(b["prev"]), *nxt, b["feats"], lang], -1)
        h, _ = self.gru(x)
        return self.out(h)

    def loss(self, b: dict, pos_weight: float = 1.0) -> torch.Tensor:
        em = self.emissions(b)
        if self.kind == "gru_crf":
            return self.crf.nll(em, b["y"], b["mask"])
        w = torch.tensor([1.0, pos_weight], device=em.device)
        ce = nn.functional.cross_entropy(em.transpose(1, 2), b["y"], weight=w, reduction="none")
        return (ce * b["mask"]).sum() / b["mask"].sum()

    @torch.no_grad()
    def readiness(self, b: dict) -> torch.Tensor:
        em = self.emissions(b)
        if self.kind == "gru_crf":
            return self.crf.filtered(em)[..., 1]
        return em.softmax(-1)[..., 1]
