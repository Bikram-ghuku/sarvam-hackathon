"""Test clips for the languages we have no recordings of: a family sentence translated from
English with Sarvam Translate, then voiced by Bulbul (shubh, 24 kHz), with silence around it so
the voice gate sees a start and an end. Marked "generated" in clips.json.
    uv run python spike/lang_clips.py          # ~0.3 credits per language, cached after"""
import asyncio, io, json, sys, wave
from pathlib import Path

import httpx
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from setu import sarvam  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SOURCE = "Grandma, I will reach home on Sunday evening, please keep your medicines ready."
NEW = ["ta", "te", "mr", "gu", "kn", "ml", "pa", "od"]


async def main():
    pub = ROOT / "web/public/clips/clips.json"
    clips = [c for c in json.loads(pub.read_text()) if c["lang"] not in NEW]
    async with httpx.AsyncClient() as http:
        for lang in NEW:
            text, _ = await sarvam.translate(http, SOURCE, "en", lang, "sarvam-translate:v1", "m")
            wav = await sarvam.tts(http, text, lang)
            w = wave.open(io.BytesIO(wav))
            x = np.frombuffer(w.readframes(w.getnframes()), np.int16)
            sr = w.getframerate()
            x = np.concatenate([np.zeros(sr // 2, np.int16), x, np.zeros(sr, np.int16)])
            for out in (ROOT / f"data/clips/{lang}_00.wav", ROOT / f"web/public/clips/{lang}_00.wav"):
                out.parent.mkdir(parents=True, exist_ok=True)
                with wave.open(str(out), "wb") as o:
                    o.setnchannels(1); o.setsampwidth(2); o.setframerate(sr); o.writeframes(x.tobytes())
            clips.append({"id": f"{lang}_00", "lang": lang, "text": text, "url": f"/clips/{lang}_00.wav",
                          "seconds": round(len(x) / sr, 1), "generated": True})
            print(lang, sr, f"{len(x) / sr:.1f}s", text)
    pub.write_text(json.dumps(clips, ensure_ascii=False, indent=1) + "\n")


asyncio.run(main())
