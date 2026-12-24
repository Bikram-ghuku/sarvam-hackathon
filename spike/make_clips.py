"""Synthesise test clips (24 kHz mono WAV) from spike/sentences.json with Bulbul.

Stand-in for real recordings until we record family voices. Each clip gets
1 s of leading and 1.5 s of trailing silence so VAD timing is realistic.

    uv run spike/make_clips.py
"""

import asyncio
import json
from pathlib import Path

import httpx
import numpy as np

from setu import sarvam
from setu.audio import RATE, read_wav, to_rate, write_wav

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "data" / "clips"


async def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sentences = json.loads((ROOT / "spike" / "sentences.json").read_text())
    manifest = []
    async with httpx.AsyncClient() as http:
        for lang, texts in sentences.items():
            for i, text in enumerate(texts):
                path = OUT / f"{lang}_{i:02d}.wav"
                if not path.exists():
                    pcm, rate = read_wav(await sarvam.tts(http, text, lang))
                    pcm = to_rate(pcm, rate)
                    pad = lambda s: np.zeros(int(RATE * s), dtype=np.int16)
                    write_wav(path, np.concatenate([pad(1.0), pcm, pad(1.5)]))
                    print("made", path.name)
                manifest.append({"id": path.stem, "lang": lang, "text": text,
                                 "audio": str(path.relative_to(ROOT))})
    (OUT / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=1))
    print(f"{len(manifest)} clips in {OUT}")


if __name__ == "__main__":
    asyncio.run(main())
