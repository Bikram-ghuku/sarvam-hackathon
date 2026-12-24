"""Training sentences for the Laal readiness model, written by sarvam-105b.

Spoken family-call style in Hindi, Bengali and English: relatives, times, amounts said as words,
restarts ("नहीं नहीं, छह बजे"), natural code-mixing, one to three clauses. Not real speech, so
the model is checked on real Sarvam transcripts afterwards.

Usage: uv run python spike/laal/gen_data.py --per-lang 1000 [--batch 40]
Cost: about Rs 1.5 per 1000 sentences (see runs/ledger.jsonl).
"""
import argparse, asyncio, json, random, re, sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))
from setu import sarvam  # noqa: E402

OUT = ROOT / "data" / "laal" / "sentences.jsonl"
NAME = {"hi": "Hindi (Devanagari script)", "bn": "Bengali (Bengali script)", "en": "Indian English"}
TOPICS = [
    "a grandparent's health, doctor visits and medicines", "travel plans: trains, flights, arrival times",
    "money: fees, rent, shopping amounts, bank", "festivals: Diwali, Durga Puja, Eid, Holi, weddings",
    "exams, results, admissions, school and college", "food, cooking and what was eaten today",
    "weather, rain, power cuts, house repairs", "news about cousins, uncles, aunts and neighbours",
    "a child's day, games, homework, tuition", "job, office, leave, salary, transfer",
    "phone, internet, video call trouble, recharge", "reminders: pick up, call back, pay the bill",
    "a wedding or naming ceremony being planned", "a small argument or misunderstanding, then making up",
    "visiting the village or hometown", "pets, garden, plants, cows",
]
STYLE = """Write {n} different sentences that one family member says to another on a phone call, in {lang}.
Topic: {topic}.
Make them sound spoken, not written:
- 6 to 28 words each; about half with two or three clauses (joined by and/but/because/so, or the {lang} equivalents)
- relatives addressed the way Indian families do (Dida, Dadi, Nani, Dadu, Maa, Baba, Papa, Didi, Bhaiya, Mamu, Kaku...)
- times, dates, amounts and numbers written as spoken WORDS, never digits
- some self-corrections ("no no, six o'clock"), fillers and repeats, as real speech has
- English words mixed in where a {lang} speaker naturally would (office, ticket, exam), except in English sentences
- vary length, tense, questions and statements
Return only a JSON array of {n} strings."""


async def batch(http, lang: str, n: int, topic: str, seed: int) -> list[str]:
    msgs = [{"role": "user", "content": STYLE.format(n=n, lang=NAME[lang], topic=topic)}]
    out = await sarvam.chat(http, msgs, temperature=0.9, max_tokens=4000, seed=seed,
                            reasoning_effort=None,   # thinking off: plain writing
                            path="/v1/chat/completions")
    m = re.search(r"\[.*\]", out, re.S)
    if not m:
        return []
    try:
        xs = json.loads(m.group())
    except json.JSONDecodeError:
        return []
    return [x.strip() for x in xs if isinstance(x, str) and 4 <= len(x.split()) <= 40]


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--per-lang", type=int, default=1000)
    ap.add_argument("--batch", type=int, default=40)
    ap.add_argument("--langs", default="hi,bn,en")
    a = ap.parse_args()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    have: dict[str, set] = {}
    if OUT.exists():
        for l in OUT.open():
            r = json.loads(l); have.setdefault(r["lang"], set()).add(r["text"])
    async with httpx.AsyncClient() as http:
        for lang in a.langs.split(","):
            got = have.setdefault(lang, set())
            seed = len(got)
            while len(got) < a.per_lang:
                jobs = []
                for _ in range(4):        # 4 calls at a time
                    seed += 1
                    random.seed(seed)
                    jobs.append(batch(http, lang, a.batch, random.choice(TOPICS), seed))
                new = 0
                for xs in await asyncio.gather(*jobs, return_exceptions=True):
                    if isinstance(xs, Exception):
                        print("  call failed:", xs); continue
                    with OUT.open("a") as f:
                        for x in xs:
                            if x not in got:
                                got.add(x); new += 1
                                f.write(json.dumps({"lang": lang, "text": x}, ensure_ascii=False) + "\n")
                print(f"{lang}: {len(got)} sentences (+{new}), spent so far ~Rs{sarvam._spent:.2f}", flush=True)
                if new == 0:
                    break


if __name__ == "__main__":
    asyncio.run(main())
