"""Cutting policies on real Sarvam speech-to-text streams, with their real timing.

The day-1 spike recorded every partial transcript (with timestamps) for 12 spoken clips. Each
policy replays them exactly as the server would: a word counts as stable once two consecutive
partials agree on it, and the newest word is the lookahead. We measure when each piece is
committed relative to the end of speech, and the translation quality of the joined pieces against
the whole-sentence translation (local translator, no credits).

Usage: uv run --group train python spike/laal/real_clips.py runs/latency-20261224-201601.json
"""
import json, statistics, sys
from pathlib import Path

import torch

HERE = Path(__file__).parent
sys.path.insert(0, str(HERE))
from evaluate import MODEL_OF  # noqa: E402
from label import MODELS, Translator, asr_like, quality  # noqa: E402
from model import Laal, collate, encode  # noqa: E402

ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "src"))
from setu import policy  # noqa: E402

LANGS = ("hi", "bn", "en")


def replay_rules(partials, final, lang, tgt=None):
    """The server's Committer. With tgt it uses the exported Laal model (runs/laal/laal.npz),
    exactly as a live call does; without, the hand rules."""
    c = policy.Committer(lang)
    out = []
    for t, text in partials:
        for piece in c.feed(" ".join(asr_like(text, lang)), tgt):
            out.append((t, piece))
    return out, c.finish(" ".join(asr_like(final, lang)))


def replay_model(partials, final, src, tgt, model, th):
    """Cut where readiness >= th, using only stable words plus the one-word lookahead."""
    prev, done, out = [], 0, []
    for t, text in partials:
        cur = asr_like(text, src)
        n = 0
        while n < min(len(cur), len(prev)) and policy.norm(cur[n]) == policy.norm(prev[n]):
            n += 1
        prev = cur
        stable = min(n, len(cur) - 1)
        if stable < 1:
            continue
        view = cur[:stable + 1]                         # stable words + lookahead
        b = collate([encode(view, src, tgt)])
        p = model.readiness(b)[0].tolist()              # p[i-1]: cut after word i
        for i in range(done + policy.MIN_WORDS, stable + 1):
            if policy._is_number(view[i - 1]) or policy._is_number(view[i]):
                continue
            if p[i - 1] >= th:
                out.append((t, " ".join(view[done:i]))); done = i
    # what's left goes out with the final transcript
    fw = asr_like(final, src)
    c = policy.Committer(src); c.parts = [p for _, p in out]
    return out, c.finish(" ".join(fw))


def main():
    clips = json.loads(Path(sys.argv[1]).read_text())
    th = float(sys.argv[2]) if len(sys.argv) > 2 else 0.5
    model = Laal("gru_crf"); model.load_state_dict(torch.load(ROOT / "runs/laal/gru_crf.pt")["state"]); model.eval()
    runs = {}   # policy -> list of (clip, tgt, early pieces, rest)
    for c in clips:
        src, end = c["lang"], c["speech"][1]
        partials, final = c["stt"]["partials"], c["stt"]["finals"][-1][1]
        for tgt in [l for l in LANGS if l != src]:
            runs.setdefault("wait for the end", []).append((c, tgt, [], " ".join(asr_like(final, src))))
            e, rest = replay_rules(partials, final, src)
            runs.setdefault("hand rules", []).append((c, tgt, e, rest))
            e, rest = replay_rules(partials, final, src, tgt)
            runs.setdefault("live: GRU a0", []).append((c, tgt, e, rest))
            e, rest = replay_model(partials, final, src, tgt, model, th)
            runs.setdefault(f"GRU-CRF @{th}", []).append((c, tgt, e, rest))
    need = {}
    for rows in runs.values():
        for c, tgt, early, rest in rows:
            texts = [p for _, p in early] + ([rest] if rest.strip() else [])
            need.setdefault((c["lang"], tgt), set()).update(texts + [" ".join(asr_like(c["stt"]["finals"][-1][1], c["lang"]))])
    trans = {}
    for mkey, name in MODELS.items():
        dirs = [d for d in need if MODEL_OF[d] == mkey]
        if not dirs:
            continue
        tr = Translator(name)
        for s, t in dirs:
            xs = sorted(need[(s, t)])
            trans.update({(s, t, x): o for x, o in zip(xs, tr(xs, s, t))})
        del tr; torch.cuda.empty_cache()
    print(f"\n{'policy':18} first piece vs speech end   quality   pieces")
    report = {}
    for name, rows in runs.items():
        lead, q, n = [], [], []
        for c, tgt, early, rest in rows:
            end, final_t = c["speech"][1], c["stt"]["finals"][-1][0]
            first_t = early[0][0] if early else final_t
            lead.append(first_t - end)
            texts = [p for _, p in early] + ([rest] if rest.strip() else [])
            full = trans[(c["lang"], tgt, " ".join(asr_like(c["stt"]["finals"][-1][1], c["lang"])))]
            q.append(quality(" ".join(trans[(c["lang"], tgt, x)] for x in texts), full))
            n.append(len(texts))
        report[name] = {"first_piece_s_vs_speech_end": round(statistics.median(lead), 2),
                        "quality_chrF": round(statistics.mean(q), 1), "pieces": round(statistics.mean(n), 2)}
        r = report[name]
        print(f"{name:18} {r['first_piece_s_vs_speech_end']:+.2f} s (median)          {r['quality_chrF']:6}   {r['pieces']}")
    (ROOT / "runs/laal/real_clips.json").write_text(json.dumps(report, indent=1))


if __name__ == "__main__":
    main()
