"""Day-1 latency spike: how fast is each step of the Setu pipeline, per direction?

For every clip in data/clips/manifest.json:
  1. Stream it to realtime STT at real time (80 ms frames, Inter-IIT pacing),
     timing partials and the final transcript against the audio clock.
  2. Translate the final transcript into the other two languages:
     mayura:v1 direct, sarvam-translate:v1 direct, and (Indic<->Indic) via English.
  3. Speak each translation with streaming TTS and time the first audio chunk.

Prints a summary and writes runs/latency-<time>.json with every output, so
translation quality can be eyeballed next to the timings.

    uv run spike/latency.py [--limit N] [--stream-type fast|balanced]
"""

import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path

import httpx
import numpy as np

from setu import sarvam
from setu.audio import FRAME_MS, RATE, Downsampler, frames, read_wav

ROOT = Path(__file__).resolve().parent.parent
OTHERS = {"hi": ["bn", "en"], "bn": ["hi", "en"], "en": ["hi", "bn"]}


def speech_bounds(pcm: np.ndarray) -> tuple[float, float]:
    """Start/end of speech in seconds, by 20 ms frame energy."""
    win = RATE // 50
    n = len(pcm) // win
    rms = np.sqrt((pcm[: n * win].astype(np.float32).reshape(n, win) ** 2).mean(axis=1))
    loud = np.nonzero(rms > max(rms.max() * 0.05, 100))[0]
    return loud[0] * win / RATE, (loud[-1] + 1) * win / RATE


async def run_stt(pcm: np.ndarray, lang: str, stream_type: str) -> dict:
    events = []
    down = Downsampler()
    async with sarvam.stt_stream(lang, stream_type=stream_type) as ws:
        t0 = time.perf_counter()

        async def send():
            all_frames = list(frames(pcm))
            for k, f in enumerate(all_frames):
                # frame k goes out at t = k * 80 ms, never earlier
                delay = t0 + k * FRAME_MS / 1000 - time.perf_counter()
                if delay > 0:
                    await asyncio.sleep(delay)
                await ws.send(down(f, last=k == len(all_frames) - 1))
            await sarvam.stt_end(ws)

        async def recv():
            async for raw in ws:
                if isinstance(raw, bytes):
                    continue
                m = json.loads(raw)
                m["t"] = time.perf_counter() - t0
                events.append(m)
                if m.get("event") == "error" and m.get("is_fatal"):
                    raise RuntimeError(m)
                if m.get("event") == "session.end":
                    return

        await asyncio.gather(send(), recv())
    partials = [e for e in events if e.get("event") == "transcript.partial"]
    finals = [e for e in events if e.get("event") == "transcript.final"]
    return {"partials": [(round(e["t"], 3), e.get("text", "")) for e in partials],
            "finals": [(round(e["t"], 3), e.get("text", "")) for e in finals],
            "errors": [e for e in events if e.get("event") == "error"],
            "text": " ".join(e.get("text", "") for e in finals).strip()}


async def run_tts(text: str, lang: str) -> dict:
    async with sarvam.tts_stream(lang) as ws:
        t0 = time.perf_counter()
        await sarvam.tts_say(ws, text)
        first, nbytes = None, 0
        async for raw in ws:
            m = json.loads(raw)
            if m["type"] == "audio":
                first = first or time.perf_counter() - t0
                nbytes += len(m["data"]["audio"]) * 3 // 4
            elif m["type"] == "event" and m["data"].get("event_type") == "final":
                break
            elif m["type"] == "error":
                raise RuntimeError(m)
        return {"ttfa": first, "total": time.perf_counter() - t0,
                "audio_s": nbytes / 2 / RATE}


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="clips per language (0 = all)")
    ap.add_argument("--stream-type", default="fast", choices=["fast", "balanced"])
    ap.add_argument("--no-tts", action="store_true")
    args = ap.parse_args()

    manifest = json.loads((ROOT / "data" / "clips" / "manifest.json").read_text())
    if args.limit:
        manifest = [c for c in manifest if int(c["id"].split("_")[1]) < args.limit]

    results = []
    async with httpx.AsyncClient() as http:
        for clip in manifest:
            lang = clip["lang"]
            pcm, rate = read_wav((ROOT / clip["audio"]).read_bytes())
            assert rate == RATE
            s_start, s_end = speech_bounds(pcm)
            stt = await run_stt(pcm, lang, args.stream_type)
            r = {"id": clip["id"], "lang": lang, "ref": clip["text"], "stt_text": stt["text"],
                 "speech": [round(s_start, 3), round(s_end, 3)],
                 "first_partial_after_speech_start":
                     round(stt["partials"][0][0] - s_start, 3) if stt["partials"] else None,
                 "final_after_speech_end":
                     round(stt["finals"][-1][0] - s_end, 3) if stt["finals"] else None,
                 "n_partials": len(stt["partials"]), "stt": stt, "translations": []}
            print(f"\n[{clip['id']}] ref: {clip['text']}\n  stt: {stt['text']}"
                  f"\n  final {r['final_after_speech_end']}s after speech end,"
                  f" {r['n_partials']} partials")
            if not stt["text"]:
                results.append(r)
                continue
            for tgt in OTHERS[lang]:
                variants = [("mayura", "mayura:v1"), ("sarvam-translate", "sarvam-translate:v1")]
                for name, model in variants:
                    out, dt = await sarvam.translate(http, stt["text"], lang, tgt, model)
                    r["translations"].append({"tgt": tgt, "how": name, "s": round(dt, 3), "text": out})
                if "en" not in (lang, tgt):
                    en, d1 = await sarvam.translate(http, stt["text"], lang, "en")
                    out, d2 = await sarvam.translate(http, en, "en", tgt)
                    r["translations"].append({"tgt": tgt, "how": "via-en", "s": round(d1 + d2, 3),
                                              "text": out})
                best = r["translations"][-1 if "en" not in (lang, tgt) else -2]
                if not args.no_tts:
                    best["tts"] = await run_tts(best["text"], tgt)
            for t in r["translations"]:
                extra = f" tts-first {t['tts']['ttfa']:.2f}s" if "tts" in t else ""
                print(f"  -> {t['tgt']} {t['how']:<16} {t['s']:.2f}s{extra}: {t['text']}")
            results.append(r)

    runs = ROOT / "runs"
    runs.mkdir(exist_ok=True)
    out = runs / f"latency-{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps(results, ensure_ascii=False, indent=1))
    summarise(results)
    print(f"\nfull results: {out}")


def med(xs):
    xs = [x for x in xs if x is not None]
    return f"{statistics.median(xs):.2f}s (n={len(xs)}, max {max(xs):.2f}s)" if xs else "n/a"


def summarise(results):
    print("\n=== summary (medians) ===")
    print("STT first partial after speech start:", med(r["first_partial_after_speech_start"] for r in results))
    print("STT final after speech end:          ", med(r["final_after_speech_end"] for r in results))
    ts = [t for r in results for t in r["translations"]]
    for how in ("mayura", "sarvam-translate", "via-en"):
        print(f"translate {how:<17}:", med(t["s"] for t in ts if t["how"] == how))
    print("TTS time to first audio:             ", med(t["tts"]["ttfa"] for t in ts if "tts" in t))
    turn = [r["final_after_speech_end"] + t["s"] + t["tts"]["ttfa"]
            for r in results for t in r["translations"]
            if "tts" in t and r["final_after_speech_end"] is not None]
    print("=> speaker stops -> translated voice starts:", med(turn))


if __name__ == "__main__":
    asyncio.run(main())
