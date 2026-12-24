"""Latency scorecard: the recorded clips through a real Setu server, as a browser would send them.

For every clip, a speaker streams its audio at real time (80 ms frames, the browser's voice gate
emulated) and two listeners, one per other language, record when translated text and voice
arrive. Reported against the moment speech ended, plus LAAL.

LAAL (Papi et al., 2022, "Over-Generation Cannot Be Rewarded"), computation-aware: for target
word i shown at time d_i (seconds since speech started), AL_i = d_i - (i-1) * |X| / max(|Y|, |Y*|),
averaged up to the first word shown after the source ended. Without reference translations,
|Y*| = |Y|, which makes it equal to AL here; the name is kept for comparison with the literature.

Usage: uv run python spike/scorecard.py --port 8100 --label early   (server must be running)
Costs real credits: about Rs 1 per clip with early pieces, Rs 0.7 without.
"""
import argparse, asyncio, json, statistics, sys, time
from pathlib import Path

import httpx, numpy as np, websockets

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "spike"))
from setu.audio import FRAME_BYTES, RATE, frames, read_wav  # noqa: E402
from latency import speech_bounds  # noqa: E402

LANGS = ("hi", "bn", "en")


def laal(words_at: list[float], src_dur: float) -> float | None:
    """words_at: time each target word was shown, seconds since speech start."""
    if not words_at:
        return None
    n = len(words_at)
    rate = src_dur / n
    tau = next((i + 1 for i, d in enumerate(words_at) if d >= src_dur), n)
    return statistics.mean(words_at[i] - i * rate for i in range(tau))


async def clip_run(base: str, wsbase: str, clip: dict) -> dict:
    lang = clip["lang"]
    pcm, _ = read_wav((ROOT / clip["audio"]).read_bytes())
    s0, s1 = speech_bounds(pcm)
    code = httpx.post(f"{base}/api/rooms", verify=False).json()["code"]
    url = f"{wsbase}/ws/rooms/{code}"
    others = [l for l in LANGS if l != lang]
    rec = {l: {"pieces": [], "complete": None, "revised": None, "voice_first": None} for l in others}
    async with websockets.connect(f"{url}?name=S&lang={lang}&voice=0") as spk, \
            websockets.connect(f"{url}?name=A&lang={others[0]}&voice=1") as la, \
            websockets.connect(f"{url}?name=B&lang={others[1]}&voice=1") as lb:
        t_speech = {}

        async def listen(ws, l):
            r = rec[l]
            async for raw in ws:
                now = time.monotonic()
                if isinstance(raw, bytes):
                    if raw[0] == 3 and r["voice_first"] is None:
                        r["voice_first"] = now
                    continue
                m = json.loads(raw)
                if m["type"] == "caption" and m["stage"] == "translated":
                    if m.get("revised"):
                        r["revised"] = (now, m["text"])
                    else:
                        r["pieces"].append((now, m["text"]))
                        if m["complete"]:
                            r["complete"] = (now, m["text"])

        tasks = [asyncio.create_task(listen(la, others[0])), asyncio.create_task(listen(lb, others[1]))]
        await asyncio.sleep(0.5)
        fs = list(frames(pcm))
        first = max(0, int((s0 - 0.32) * 1000 / 80))            # the gate's 4-frame preroll
        last = min(len(fs), int((s1 + 0.4) * 1000 / 80) + 1)    # and its 5-frame hangover
        t_start = time.monotonic()
        for i in range(first, last):
            target = t_start + (i - first) * 0.08
            await asyncio.sleep(max(0, target - time.monotonic()))
            if i * 0.08 >= s0 and "start" not in t_speech:
                t_speech["start"] = time.monotonic()
            if i * 0.08 >= s1 and "end" not in t_speech:
                t_speech["end"] = time.monotonic()
            await spk.send(b"\x01" + fs[i][:FRAME_BYTES])
        t_speech.setdefault("end", time.monotonic())
        await spk.send(json.dumps({"type": "speech_end"}))
        for _ in range(100):
            await asyncio.sleep(0.1)
            if all(r["complete"] and (r["voice_first"] or 0) for r in rec.values()):
                await asyncio.sleep(1.5)       # let a revision land
                break
        for t in tasks:
            t.cancel()
    te, ts = t_speech["end"], t_speech["start"]
    out = {"id": clip["id"], "lang": lang, "speech_s": round(s1 - s0, 2), "targets": {}}
    for l, r in rec.items():
        # when each word of the final (joined) translation first appeared
        words_at, shown = [], 0
        for t, text in r["pieces"]:
            n = len(text.split())
            words_at += [t - ts] * max(0, n - shown)
            shown = max(shown, n)
        out["targets"][l] = {
            "first_text": round(r["pieces"][0][0] - te, 3) if r["pieces"] else None,
            "text_done": round(r["complete"][0] - te, 3) if r["complete"] else None,
            "voice_first": round(r["voice_first"] - te, 3) if r["voice_first"] else None,
            "laal": round(laal(words_at, s1 - s0), 3) if words_at else None,
            "pieces": [p[1] for p in r["pieces"]],
            "revised": r["revised"][1] if r["revised"] else None,
        }
    return out


def med(xs):
    xs = [x for x in xs if x is not None]
    return round(statistics.median(xs), 2) if xs else None


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8100)
    ap.add_argument("--label", default="run")
    ap.add_argument("--limit", type=int, default=0)
    a = ap.parse_args()
    base, wsbase = f"http://127.0.0.1:{a.port}", f"ws://127.0.0.1:{a.port}"
    clips = json.loads((ROOT / "data" / "clips" / "manifest.json").read_text())
    if a.limit:
        clips = [c for l in LANGS for c in [c for c in clips if c["lang"] == l][:a.limit]]
    results = []
    for clip in clips:
        r = await clip_run(base, wsbase, clip)
        results.append(r)
        t = r["targets"]
        print(r["id"], "  ".join(f"{l}: text {v['first_text']}..{v['text_done']} voice {v['voice_first']} laal {v['laal']}"
                                for l, v in t.items()), flush=True)
    rows = [v for r in results for v in r["targets"].values()]
    summary = {k: med(v[k] for v in rows) for k in ("first_text", "text_done", "voice_first", "laal")}
    print(a.label, "median, seconds from speech end (laal: from speech start):", summary)
    out = ROOT / "runs" / f"scorecard-{a.label}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps({"label": a.label, "summary": summary, "results": results},
                              ensure_ascii=False, indent=1))
    print("wrote", out.relative_to(ROOT))


if __name__ == "__main__":
    asyncio.run(main())
