"""The Laal readiness model at serving time: numpy only, so the call server never needs torch.

Weights come from spike/laal/export.py (runs/laal/laal.npz). The file says how many words of
lookahead the model was trained with (`ahead`, 0 or 1) and whether it has a CRF on top.
readiness(words, src, tgt)[i-1] is the probability that cutting after word i is safe, given
words up to i + ahead: for i = 1..len(words) - ahead. With a CRF it is the filtered marginal.
Trained on alignment labels: spike/laal/align.py, train.py; scores in log.md.
"""
from __future__ import annotations

import logging
import os
import zlib
from pathlib import Path

import numpy as np

from setu import policy

BUCKETS = 1 << 17
NGRAMS = (2, 3, 4)
MAXG = 24
# Shipped in the repo (models/laal.npz). A fresh export in runs/laal/ wins while experimenting.
_ROOT = Path(__file__).resolve().parents[2]
DEFAULT = next((p for p in (_ROOT / "runs" / "laal" / "laal.npz", _ROOT / "models" / "laal.npz") if p.exists()),
               _ROOT / "models" / "laal.npz")


def _grams(word: str, buckets: int = BUCKETS) -> list[int]:
    w = f"<{policy.norm(word)}>"
    g = [w] + [w[i:i + n] for n in NGRAMS for i in range(len(w) - n + 1)]
    return [1 + zlib.crc32(x.encode()) % (buckets - 1) for x in g[:MAXG]]


def _feats(words: list[str], i: int, lang: str, ahead: int) -> list[float]:
    """Mirror of spike/laal/model.py rule_feats."""
    prev = words[i - 1]
    nxt = words[i] if i < len(words) and ahead > 0 else ""
    np_, nn_ = policy.norm(prev), policy.norm(nxt)
    return [
        float(policy._is_number(prev)),
        float(bool(nxt) and policy._is_number(nxt)),
        float(policy._verb_end(prev, lang)),
        float(nn_ in policy._CONJ.get(lang, ())),
        float(np_ in policy._NO_END_N.get(lang, ())),
        float(policy._bad_end(words, i, lang)) if nxt else float(policy._is_number(prev)),
        min(len(np_), 12) / 12,
        min(i, 24) / 24,
        0.0,
    ]


def _sig(x):
    return 1.0 / (1.0 + np.exp(-x))


class Readiness:
    def __init__(self, path: Path | str = DEFAULT):
        w = np.load(path)
        self.emb, self.lang = w["emb"], w["lang"]
        self.w_ih, self.w_hh, self.b_ih, self.b_hh = w["w_ih"], w["w_hh"], w["b_ih"], w["b_hh"]
        self.out_w, self.out_b = w["out_w"], w["out_b"]
        self.crf = "trans" in w
        self.trans, self.start = (w["trans"], w["start"]) if self.crf else (None, None)
        self.ahead = int(w["ahead"]) if "ahead" in w else 1
        # Files from before 11 languages hold hi, bn, en and every direction among them.
        langs = [str(x) for x in w["langs"]] if "langs" in w else ["hi", "bn", "en"]
        self.lang_id = {l: k for k, l in enumerate(langs)}
        self.pairs = ({tuple(str(x).split(">")) for x in w["pairs"]} if "pairs" in w
                      else {(a, b) for a in langs for b in langs if a != b})
        # 0.6 live (replay on 12 real clips, 2026-12-25): 0.5 -> 71.3 chrF at -1.20 s,
        # 0.6 -> 78.4 at -1.03 s, 0.7 -> 79.0 at -0.77 s. SETU_LAAL_TH overrides.
        self.threshold = float(os.environ.get("SETU_LAAL_TH") or 0.6)
        self._cache: dict[str, np.ndarray] = {}

    def _word(self, word: str) -> np.ndarray:
        v = self._cache.get(word)
        if v is None:
            g = [x for x in _grams(word, self.emb.shape[0]) if x]
            v = self.emb[g].astype(np.float32).mean(0)     # stored as float16 in newer files
            if len(self._cache) < 50000:
                self._cache[word] = v
        return v

    def covers(self, src: str, tgt: str) -> bool:
        """Was this direction validated well enough to cut early?"""
        return (src, tgt) in self.pairs

    def __call__(self, words: list[str], src: str, tgt: str) -> list[float]:
        """Readiness for cutting after word i, for i = 1..len(words) - ahead."""
        A = self.ahead
        if len(words) <= A:
            return []
        lang = np.concatenate([self.lang[self.lang_id[src]], self.lang[self.lang_id[tgt]]])
        H = self.w_hh.shape[1]
        h = np.zeros(H, np.float32)
        alpha = None
        out = []
        zero = np.zeros(self.emb.shape[1], np.float32)
        for i in range(1, len(words) - A + 1):
            ahead = [self._word(words[i + k]) if i + k < len(words) else zero for k in range(A)]
            x = np.concatenate([self._word(words[i - 1]), *ahead,
                                np.asarray(_feats(words, i, src, A), np.float32), lang])
            gi = self.w_ih @ x + self.b_ih
            gh = self.w_hh @ h + self.b_hh
            r = _sig(gi[:H] + gh[:H]); z = _sig(gi[H:2 * H] + gh[H:2 * H])
            n = np.tanh(gi[2 * H:] + r * gh[2 * H:])
            h = (1 - z) * n + z * h
            em = self.out_w @ h + self.out_b
            if not self.crf:
                e = np.exp(em - em.max())
                out.append(float(e[1] / e.sum()))
                continue
            if alpha is None:
                alpha = self.start + em
            else:
                m = alpha[:, None] + self.trans + em[None, :]
                alpha = np.logaddexp.reduce(m, axis=0)
            p = np.exp(alpha - np.logaddexp.reduce(alpha))
            out.append(float(p[1]))
        return out


_model: Readiness | None = None


def get() -> Readiness | None:
    """The shared model, if its weights exist and SETU_LAAL isn't 0."""
    global _model
    if os.environ.get("SETU_LAAL", "1") == "0":
        return None
    if _model is None:
        if not DEFAULT.exists():
            if not _warned:
                _warned_once()
            return None
        _model = Readiness()
    return _model


_warned = False


def _warned_once():
    global _warned
    _warned = True
    logging.getLogger(__name__).warning(
        "cut model weights not found at %s: early translation falls back to the hand rules", DEFAULT)
