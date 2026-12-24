"""Cut labels written by sarvam-105b (reasoning off): where can a live sentence be cut so the
piece can be translated and spoken at once, without later words changing it?

Each sentence is shown as numbered words, the way a live transcript has it (no punctuation),
with the listener's language. The model returns the word numbers after which a cut is safe.
Several sentences go in one call to keep cost down.

Usage: uv run python spike/laal/llm_labels.py [--limit N] [--per-call 6] [--seed 0] [--out FILE]
"""
import argparse, asyncio, json, random, re, sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).parent))
from setu import sarvam  # noqa: E402

SRC = ROOT / "data" / "laal" / "sentences.jsonl"
NAME = {"hi": "Hindi", "bn": "Bengali", "en": "English"}
LANGS = ("hi", "bn", "en")

PROMPT = """You segment live speech for a simultaneous interpreter on a family phone call.
The speaker's words arrive one by one. At a cut, everything since the previous cut is translated
into the listener's language and SPOKEN ALOUD immediately. It can never be taken back.

A cut after word k is SAFE only if all of these hold:
- the piece since the previous cut can be translated into the listener's language on its own,
  correctly and naturally, so the words after k will not change how it should be translated or what it means
  (watch for word order: e.g. Hindi/Bengali put the verb last, English needs the verb early;
  a later "not", "if", "but", "that" can change the meaning of what came before)
- it does not split a name, a relation word with its name, a number, a time, a date, an amount,
  a verb with its auxiliary, or a noun phrase
- the piece says something meaningful to the listener (a form of address alone, like "Maa,", is fine)
Prefer more cuts when they are safe: earlier speech means less waiting. Never cut after the last word.

For each item, return the word numbers after which to cut, in increasing order (an empty list if
the sentence should only be translated whole).

{items}

Answer format:
- First, one short line per item naming its clause boundaries and any traps (max 25 words each).
- Then, on the last line, only the JSON: {{"<item id>": [cut word numbers], ...}}"""


def asr_words(text: str, lang: str) -> list[str]:
    t = re.sub(r"[,.?!;:।॥\"“”‘’()…]", " ", text)
    t = re.sub(r"(?<!\w)'|'(?!\w)", " ", t)
    return (t.lower() if lang == "en" else t).split()


def item_text(i: int, words: list[str], src: str, tgt: str) -> str:
    numbered = " ".join(f"{k}:{w}" for k, w in enumerate(words, 1))
    return f"Item {i} — speaker: {NAME[src]}, listener: {NAME[tgt]}\n{numbered}"


async def label_batch(http, batch, seed: int) -> dict[int, list[int]]:
    items = "\n\n".join(item_text(i, w, s, t) for i, (w, s, t) in enumerate(batch))
    out = await sarvam.chat(http, [{"role": "user", "content": PROMPT.format(items=items)}],
                            path="/v1/chat/completions", reasoning_effort=None,
                            temperature=0.2, max_tokens=3500, seed=seed)
    found = re.findall(r"\{[^{}]*\}", out, re.S)      # the last flat {...} is the answer
    res = json.loads(found[-1]) if found else {}
    clean = {}
    for k, v in res.items():
        try:
            i = int(re.sub(r"\D", "", str(k)))
        except ValueError:
            continue
        if 0 <= i < len(batch) and isinstance(v, list):
            n = len(batch[i][0])
            clean[i] = sorted({int(x) for x in v if str(x).isdigit() and 1 <= int(x) < n})
    return clean


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0, help="sentences per language")
    ap.add_argument("--per-call", type=int, default=6)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--out", default=str(ROOT / "data/laal/llm_labels.jsonl"))
    a = ap.parse_args()
    out = Path(a.out)
    rows = [json.loads(l) for l in SRC.open()]
    if a.limit:
        rows = [r for l in LANGS for r in [r for r in rows if r["lang"] == l][:a.limit]]
    done = set()
    if out.exists():
        done = {(r["src"], r["tgt"], r["text"]) for r in map(json.loads, out.open())}
    todo = [(r["text"], r["lang"], t) for r in rows for t in LANGS if t != r["lang"]
            if (r["lang"], t, r["text"]) not in done]
    batches = [todo[k:k + a.per_call] for k in range(0, len(todo), a.per_call)]
    print(f"{len(todo)} sentence-directions in {len(batches)} calls", flush=True)
    sem = asyncio.Semaphore(a.parallel)
    n_ok = 0

    async with httpx.AsyncClient() as http:
        async def run(bi, batch):
            nonlocal n_ok
            words = [(asr_words(x, s), s, t) for x, s, t in batch]
            async with sem:
                res = {}
                for attempt in range(6):
                    try:
                        res = await label_batch(http, words, a.seed * 100003 + bi + (attempt > 0) * attempt)
                        break
                    except httpx.HTTPStatusError as e:
                        if e.response.status_code == 429:      # rate limited: back off and retry
                            await asyncio.sleep(2 ** attempt + random.random())
                            continue
                        print("  failed:", str(e)[:120], flush=True); break
                    except Exception as e:
                        if attempt >= 2:
                            print("  failed:", str(e)[:120], flush=True); break
            with out.open("a") as f:
                for i, (x, s, t) in enumerate(batch):
                    if i in res:
                        f.write(json.dumps({"src": s, "tgt": t, "text": x, "words": words[i][0],
                                            "cuts": res[i]}, ensure_ascii=False) + "\n")
                        n_ok += 1
            if bi % 50 == 0:
                print(f"  {bi + 1}/{len(batches)} calls, {n_ok} labelled, ~Rs{sarvam._spent:.2f}", flush=True)

        await asyncio.gather(*(run(bi, b) for bi, b in enumerate(batches)))
    print(f"done: {n_ok} labelled, spent ~Rs{sarvam._spent:.2f}")


if __name__ == "__main__":
    asyncio.run(main())
