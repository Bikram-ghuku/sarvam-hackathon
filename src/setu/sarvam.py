"""Thin async clients for the Sarvam APIs Setu uses.

Raw HTTP/WebSocket rather than the SDK's pydantic models, so we control
timing and never block on parsing. Facts from docs.sarvam.ai (2026-12-24).
"""

import asyncio
import base64
import gzip
import hashlib
import json
import os
import time
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import websockets
from dotenv import load_dotenv

load_dotenv()

API = "https://api.sarvam.ai"
WSS = "wss://api.sarvam.ai"
# Hindi, Bengali, English, and 8 more languages that Saaras, Sarvam Translate, Mayura and Bulbul v3
# all support. Odia is "od-IN" for translation and voice but "or-IN" for realtime speech-to-text.
LANGS = {"hi": "hi-IN", "bn": "bn-IN", "en": "en-IN", "ta": "ta-IN", "te": "te-IN", "mr": "mr-IN",
         "gu": "gu-IN", "kn": "kn-IN", "ml": "ml-IN", "pa": "pa-IN", "od": "od-IN"}
STT_LANGS = {**LANGS, "od": "or-IN"}
# bulbul:v3 voices are multilingual; one per listener language.
VOICES = {lang: "shubh" for lang in LANGS}
# the translated voice matches the speaker: Sarvam's docs name shubh as male and ishita as female
SPEAKERS = {"m": "shubh", "f": "ishita"}
GENDER = {"m": "Male", "f": "Female"}
# Reading speed. 1.2 made sentences ~33% shorter in a test (3.43 s -> 2.36 s); 1.15 keeps it
# comfortable for elders. SETU_TTS_PACE overrides.
TTS_PACE = float(os.environ.get("SETU_TTS_PACE", "1.15"))


# --- credit safety -----------------------------------------------------------
# Prices from sarvam.ai/api-pricing (2026-12-24), Rs = credits, pay-as-you-go.
PRICE = {"stt_min": 0.49, "translate_1k": 2.0, "tts_v3_1k": 3.0, "tts_v4_1k": 2.0,
         "chat_in_1m": 10.0, "chat_out_1m": 25.0, "dictate_min": 0.5,
         # shortcut: Prism and Document AI prices weren't published where we looked (2026-12-25);
         # these are guesses for the ledger, check the dashboard if either is used a lot
         "prism_1m": 10.0, "doc_page": 1.5}
ROOT = Path(__file__).resolve().parents[2]
LEDGER = Path(os.environ.get("SETU_LEDGER") or ROOT / "runs" / "ledger.jsonl")
CACHE = ROOT / "data" / "cache"
# Hard stop for this process: SETU_BUDGET credits (default 25).
BUDGET = float(os.environ.get("SETU_BUDGET", "25"))
# A public server counts what its ledger already holds, so a restart doesn't reset the cap.
_spent = (sum(json.loads(l)["cost"] for l in LEDGER.open() if l.strip())
          if os.environ.get("SETU_BUDGET_LEDGER") == "1" and LEDGER.exists() else 0.0)
NO_CACHE = os.environ.get("SETU_NO_CACHE") == "1"   # timing runs: every call is real


class BudgetExceeded(RuntimeError):
    pass


def charge(kind: str, cost: float, **info) -> None:
    """Record an estimated spend in runs/ledger.jsonl."""
    global _spent
    _spent += cost
    LEDGER.parent.mkdir(exist_ok=True)
    with LEDGER.open("a") as f:
        f.write(json.dumps({"t": time.strftime("%F %T"), "kind": kind,
                            "cost": round(cost, 4), **info}, ensure_ascii=False) + "\n")


def guard(cost: float) -> None:
    if _spent + cost > BUDGET:
        raise BudgetExceeded(f"would pass budget: spent ~Rs{_spent:.2f} of Rs{BUDGET} "
                             f"(raise SETU_BUDGET to allow)")


def spent_total() -> float:
    """Estimated credits spent across all runs, from the ledger."""
    if not LEDGER.exists():
        return 0.0
    return sum(json.loads(l)["cost"] for l in LEDGER.open())


def _cache(kind: str, body: dict):
    h = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()[:24]
    return CACHE / kind / h


def key() -> str:
    k = os.environ.get("SARVAM_API_KEY")
    if not k:
        raise SystemExit("SARVAM_API_KEY is not set (put it in .env)")
    return k


def headers() -> dict:
    return {"api-subscription-key": key()}


async def translate(http: httpx.AsyncClient, text: str, src: str, tgt: str,
                    model: str = "mayura:v1", gender: str | None = None) -> tuple[str, float]:
    """Returns (translation, seconds). src/tgt are short codes: hi, bn, en."""
    body = {"input": text, "source_language_code": LANGS[src],
            "target_language_code": LANGS[tgt], "model": model}
    if model == "mayura:v1":
        # code-mixed and modern-colloquial keep English words ("Train-টা morning-এ leave করে");
        # elders need native text, and formal is the only mode that gives it (tested 2026-12-25)
        body["mode"] = "formal"
    if gender in GENDER:
        body["speaker_gender"] = GENDER[gender]   # "मैं आऊँगी" for a woman, not "आऊँगा"
    c = _cache("translate", body)
    if c.exists() and not NO_CACHE:
        return c.read_text(), 0.0  # cached: free, and no timing
    cost = len(text) / 1000 * PRICE["translate_1k"]
    guard(cost)
    t = time.perf_counter()
    r = await http.post(f"{API}/translate", json=body, headers=headers(), timeout=30)
    r.raise_for_status()
    out = r.json()["translated_text"]
    charge("translate", cost, chars=len(text), model=model, pair=f"{src}-{tgt}")
    c.parent.mkdir(parents=True, exist_ok=True)
    c.write_text(out)
    return out, time.perf_counter() - t


async def tts(http: httpx.AsyncClient, text: str, lang: str,
              sample_rate: int = 24000, model: str = "bulbul:v3") -> bytes:
    """REST TTS. Returns WAV bytes (mono 16-bit at sample_rate)."""
    body = {"text": text, "language_code": LANGS[lang], "speaker": VOICES[lang],
            "model": model, "speech_sample_rate": sample_rate}
    c = _cache("tts", body)
    if c.exists():
        return c.read_bytes()
    cost = len(text) / 1000 * PRICE["tts_v3_1k" if model == "bulbul:v3" else "tts_v4_1k"]
    guard(cost)
    r = await http.post(f"{API}/text-to-speech", json=body, headers=headers(), timeout=60)
    r.raise_for_status()
    wav = base64.b64decode(r.json()["audios"][0])
    charge("tts", cost, chars=len(text), model=model, lang=lang)
    c.parent.mkdir(parents=True, exist_ok=True)
    c.write_bytes(wav)
    return wav


async def chat(http: httpx.AsyncClient, messages: list[dict], model: str = "sarvam-105b",
               path: str = "/v2/chat/completions", **kw) -> str:
    """Pass reasoning_effort=None with path="/v1/chat/completions" for no thinking (fast, cheap)."""
    body = {"model": model, "messages": messages, **kw}
    c = _cache("chat", body)
    if c.exists():
        return c.read_text()
    guard(0.05)  # a typical call is well under Rs0.05
    r = await http.post(f"{API}{path}", json=body, headers=headers(), timeout=60)
    r.raise_for_status()
    j = r.json()
    u = j.get("usage", {})
    charge("chat", u.get("prompt_tokens", 0) / 1e6 * PRICE["chat_in_1m"]
           + u.get("completion_tokens", 0) / 1e6 * PRICE["chat_out_1m"], model=model, **u)
    out = j["choices"][0]["message"]["content"]
    if not out:   # reasoning used up max_tokens: nothing to keep, nothing to cache
        raise RuntimeError(f"empty reply ({u.get('completion_tokens')} tokens, all reasoning)")
    c.parent.mkdir(parents=True, exist_ok=True)
    c.write_text(out)
    return out


async def decide(http: httpx.AsyncClient, state: str, questions: dict) -> dict:
    """Sarvam Prism: calibrated answers to typed questions about `state`. Returns `answers`."""
    guard(0.01)
    r = await http.post(f"{API}/v2/systemone", json={"model": "sarvam-prism", "state": state, "questions": questions},
                        headers=headers(), timeout=30)
    r.raise_for_status()
    j = r.json()
    charge("prism", j.get("usage", {}).get("input_tokens", 0) / 1e6 * PRICE["prism_1m"], questions=list(questions))
    return j["answers"]


async def dictate(http: httpx.AsyncClient, audio: bytes, mime: str, lang: str) -> str:
    """Sarvam Dictate: a spoken clip (up to 30 s) as finished, punctuated text."""
    guard(0.25)
    r = await http.post(f"{API}/v2/dictate", files={"file": ("clip", audio, mime)},
                        data={"language_code": STT_LANGS[lang]}, headers=headers(), timeout=60)
    r.raise_for_status()
    j = r.json()
    charge("dictate", j.get("usage", {}).get("audio_duration_s", 0) / 60 * PRICE["dictate_min"], lang=lang)
    return j["text"]


async def read_document(http: httpx.AsyncClient, data: bytes, mime: str, lang: str) -> str:
    """Sarvam Document AI (sarvam-vision-v1): the text of a photo or scan, in reading order."""
    guard(PRICE["doc_page"])
    r = await http.post(f"{API}/doc-ai/v1/job/parse", files={"file": ("photo", data, mime)},
                        data={"language": STT_LANGS[lang], "output_format": "md"}, headers=headers(), timeout=60)
    r.raise_for_status()
    job = r.json()["job_id"]
    for _ in range(40):                     # a one-page photo took ~3 s in testing
        await asyncio.sleep(1)
        st = (await http.get(f"{API}/doc-ai/v1/job/{job}/status", headers=headers(), timeout=30)).json()
        if st["status"] == "completed" or "fail" in st["status"] or st["status"] == "error":
            break
    if st["status"] != "completed":
        raise RuntimeError(f"document job {st['status']}")
    raw = (await http.get(f"{API}/doc-ai/v1/job/{job}/results", headers=headers(), timeout=30)).content
    if raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)          # sent gzipped without a Content-Encoding header
    pages = [p for d in json.loads(raw)["documents"] for p in d["pages"]]
    charge("doc_ai", len(pages) * PRICE["doc_page"], pages=len(pages))
    return "\n".join(b["text"] for p in sorted(pages, key=lambda p: p["page_num"])
                     for b in sorted(p["blocks"], key=lambda b: b.get("reading_order", 0)) if b.get("text"))


@asynccontextmanager
async def stt_stream(lang: str, stream_type: str = "fast", silence_ms: int = 600):
    """Realtime STT socket. Send 16 kHz s16le PCM chunks (<=500 ms each) as
    binary frames; receive JSON events (transcript.partial / transcript.final)."""
    q = {"language_code": STT_LANGS[lang], "model": "saaras:v4", "stream_type": stream_type,
         "sample_rate": "16000", "encoding": "linear16",
         "silence_duration_ms": str(silence_ms)}
    url = f"{WSS}/speech-to-text-realtime/ws?" + str(httpx.QueryParams(q))
    guard(0.05)
    t = time.perf_counter()
    try:
        async with websockets.connect(url, additional_headers=headers(), max_size=None) as ws:
            yield ws
    finally:
        # billed per second of audio; wall time of the session is a safe upper bound
        s = time.perf_counter() - t
        charge("stt", s / 60 * PRICE["stt_min"], seconds=round(s, 1), lang=lang)


async def stt_end(ws) -> None:
    await ws.send(json.dumps({"event": "end"}))


@asynccontextmanager
async def tts_stream(lang: str, sample_rate: int = 24000, model: str = "bulbul:v3", speaker: str | None = None):
    """Streaming TTS socket, configured for raw 24 kHz PCM out.
    Send {"type":"text"} then {"type":"flush"}; receive {"type":"audio"} chunks
    and a final {"type":"event","data":{"event_type":"final"}}."""
    url = f"{WSS}/text-to-speech/ws?model={model}&send_completion_event=true"
    async with websockets.connect(url, additional_headers=headers(), max_size=None) as ws:
        ws.setu_lang, ws.setu_model = lang, model
        await ws.send(json.dumps({"type": "config", "data": {
            "language_code": LANGS[lang], "speaker": speaker or VOICES[lang], "pace": TTS_PACE,
            "speech_sample_rate": sample_rate, "output_audio_codec": "linear16",
            "min_buffer_size": 30, "max_chunk_length": 150}}))
        yield ws


async def tts_say(ws, text: str) -> None:
    cost = len(text) / 1000 * PRICE["tts_v3_1k" if ws.setu_model == "bulbul:v3" else "tts_v4_1k"]
    guard(cost)
    charge("tts_stream", cost, chars=len(text), model=ws.setu_model, lang=ws.setu_lang)
    await ws.send(json.dumps({"type": "text", "data": {"text": text}}))
    await ws.send(json.dumps({"type": "flush"}))
