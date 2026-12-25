"""After a call: a short summary, and the dated things in it put on the calendar.

One sarvam-105b call per finished call (/v1, reasoning off: a few paise). The model gets the
call's date so "Tuesday", "kal" or "parso" become real dates; every dated item becomes a calendar
event linked to the call, undated ones stay in the summary as things to ask about.
"""

import datetime as dt
import json
import logging
import re

import httpx

from setu import sarvam, store
from setu.engines import MOCK

log = logging.getLogger("setu.diary")

PROMPT = """You keep a family's call diary. The call took place on {weekday}, {date}.
Return JSON only, no other text:
{{"summary": "2-3 plain English sentences about what was said",
 "items": [{{"kind": "checkup|call|followup", "title": "short, e.g. Dida's eye checkup",
            "who": "the person it is about, by name or relation", "date": "YYYY-MM-DD or null",
            "time": "HH:MM (24 hour) or null"}}],
 "promises": ["who promised what"]}}
kind: "checkup" is a doctor, hospital or health visit; "call" is an agreed next call; "followup" is
anything else worth asking about or doing (results, travel, payments, an event).
Work out relative days (tomorrow, kal, parso, Tuesday, next week) from the call's date.
Keep names, relations (Dida, Dadu, Mom) and amounts exactly as said. Only include what was said."""


def _lines(call: dict) -> str:
    return "\n".join(f'{e["speaker"]} ({e["lang"]}): {e["text"]}'
                     + (f' [en: {e["translations"]["en"]}]' if "en" in e["translations"] else "")
                     for e in call["transcript"] if not e.get("superseded"))


def _parse(raw: str) -> dict:
    """The model may write a little before the JSON: take the last object that has a summary."""
    dec, best = json.JSONDecoder(), None
    for m in re.finditer(r"\{", raw):
        try:
            obj, _ = dec.raw_decode(raw[m.start():])
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict) and "summary" in obj:
            best = obj
    return best or {"summary": raw.strip()[:600]}


def _clean_items(items, day: dt.date) -> list[dict]:
    out = []
    for it in items if isinstance(items, list) else []:
        if not isinstance(it, dict) or not str(it.get("title", "")).strip():
            continue
        kind = it.get("kind") if it.get("kind") in store.KINDS else "followup"
        date = it.get("date")
        try:
            d = dt.date.fromisoformat(date) if date else None
            date = d.isoformat() if d and d >= day - dt.timedelta(days=1) else None   # no past slips
        except (TypeError, ValueError):
            date = None
        t = it.get("time")
        t = t if isinstance(t, str) and re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", t) else None
        out.append({"kind": kind, "title": str(it["title"]).strip()[:120],
                    "who": (str(it.get("who") or "").strip()[:40] or None), "date": date, "time": t})
    return out


# Sarvam Prism picks one, with a calibrated probability: how did the family sound?
MOOD = {"well": "the family sound well and cheerful",
        "okay": "an ordinary call, nothing worrying",
        "worried": "someone sounds unwell, lonely, upset or worried"}


async def summarise(call_id: int) -> dict | None:
    call = store.get_call(call_id)
    if not call or not call["transcript"]:
        return None
    if call["summary"]:
        return call["summary"]
    day = dt.date.fromtimestamp(call["ended"])
    if MOCK:
        s = {"summary": "Mock summary of the call.", "promises": [],
             "items": [{"kind": "checkup", "title": "Dida's eye checkup", "who": "Dida",
                        "date": (day + dt.timedelta(days=2)).isoformat(), "time": "18:00"},
                       {"kind": "followup", "title": "Ask Rimi about her results", "who": "Rimi",
                        "date": None, "time": None}], "mood": "okay"}
    else:
        async with httpx.AsyncClient() as http:
            raw = await sarvam.chat(http, [
                {"role": "system", "content": PROMPT.format(weekday=day.strftime("%A"), date=day.isoformat())},
                {"role": "user", "content": _lines(call)[:12000]}],
                path="/v1/chat/completions", reasoning_effort=None, max_tokens=1200, temperature=0.2)
            s = _parse(raw)
            try:
                a = (await sarvam.decide(http, _lines(call)[:12000], {"mood": {"type": "choice", "criteria": MOOD}}))["mood"]
                s["mood"] = a["choice"] if a.get("confidence", 0) >= 0.5 else None
            except Exception as e:  # noqa: BLE001
                log.warning("mood for call %s failed: %s", call_id, e)
    s["items"] = _clean_items(s.get("items"), day)
    s["follow_ups"] = [it["title"] + (f' ({it["date"]})' if it["date"] else "") for it in s["items"]]
    store.set_summary(call_id, s)
    if call["user_id"]:
        for it in s["items"]:
            if it["date"]:
                store.add_event(call["user_id"], it["kind"], it["title"], it["date"], it["time"], it["who"],
                                contact_id=call["contact_id"], call_id=call_id)
    log.info("call %s summarised: %d items, %d dated", call_id, len(s["items"]),
             sum(1 for it in s["items"] if it["date"]))
    return s


async def summarise_quietly(call_id: int) -> None:
    """For the end of a call: never let a summary failure surface anywhere else."""
    try:
        await summarise(call_id)
    except Exception as e:  # noqa: BLE001
        log.warning("summary for call %s failed: %s", call_id, e)
