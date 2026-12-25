"""Setu API and room WebSocket.

    SETU_MOCK=1 uv run uvicorn setu.app:app --port 8000     # free, fake speech
    uv run uvicorn setu.app:app --port 8000                 # real Sarvam (costs credits)

An audio call: all of it goes over this one WebSocket (no WebRTC, no STUN/TURN).

Room socket: /ws/rooms/{code}?name=..&lang=hi|bn|en&voice=1
  client -> server  binary: [1] + 80 ms of own mic, 24 kHz mono s16le (3,840 bytes)
                    text:   {"type":"speech_end"}                     voice gate closed (400 ms quiet)
                            {"type":"speech_pause"} / {"type":"speech_resume"}  240 ms quiet / talking again
                            {"type":"prefs","lang":..,"voice":..}
  server -> client  binary: [1][slot] + call audio, mu-law 16 kHz
                            [3][slot] + translated voice, s16le 24 kHz
                    text:   welcome, peer_joined, peer_left, peer_updated,
                            caption {stage: partial|final|translated}, voice_start, notice
"""

import asyncio
import datetime as dt
import json
import logging
import secrets

import httpx
from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from setu import diary, laal, sarvam, store
from setu.audio import FRAME_BYTES
from setu.engines import MOCK, make_engine
from setu.rooms import LANGS, MAX_PEERS, Hub, Peer

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("setu")

app = FastAPI(title="Setu")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])
hub = Hub(make_engine())


@app.get("/health")
def health():
    return {"ok": True, "mock": MOCK, "cut_model": laal.get() is not None, **hub.stats(),
            "credits_spent_est": round(sarvam.spent_total(), 2)}


# --- accounts ----------------------------------------------------------------

class Signup(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$", max_length=120)
    password: str = Field(min_length=8, max_length=200)
    lang: str = "en"


class Login(BaseModel):
    email: str
    password: str


def current_user(authorization: str | None = Header(None)) -> dict | None:
    if authorization and authorization.lower().startswith("bearer "):
        return store.user_for_token(authorization[7:].strip())
    return None


def need_user(user: dict | None = Depends(current_user)) -> dict:
    if not user:
        raise HTTPException(401, "Log in to continue")
    return user


@app.post("/api/auth/signup")
def signup(body: Signup):
    if body.lang not in LANGS:
        raise HTTPException(422, "Unknown language")
    try:
        user = store.create_user(body.email, body.name, body.lang, body.password)
    except ValueError as e:
        raise HTTPException(409, str(e))
    return {"token": store.new_session(user["id"]), "user": user}


@app.post("/api/auth/login")
def login(body: Login):
    user = store.check_password(body.email, body.password)
    if not user:
        raise HTTPException(401, "That email and password don't match")
    return {"token": store.new_session(user["id"]), "user": user}


@app.post("/api/auth/logout")
def logout(authorization: str | None = Header(None)):
    if authorization and authorization.lower().startswith("bearer "):
        store.end_session(authorization[7:].strip())
    return {"ok": True}


@app.get("/api/me")
def me(user: dict = Depends(need_user)):
    return user


# --- rooms -------------------------------------------------------------------

class NewRoom(BaseModel):
    contact_id: int | None = None


@app.post("/api/rooms")
def create_room(body: NewRoom | None = None, user: dict | None = Depends(current_user)):
    """Anyone can start a call; with an account it is kept, summarised and put on the calendar."""
    contact_id = body.contact_id if body and user else None
    if contact_id and not any(c["id"] == contact_id for c in store.list_contacts(user["id"])):
        contact_id = None
    try:
        room = hub.create(user["id"] if user else None, contact_id)
    except RuntimeError as e:
        raise HTTPException(503, str(e))
    return {"code": room.code}


@app.get("/api/rooms/{code}")
def room_info(code: str):
    room = hub.get(code)
    if not room:
        raise HTTPException(404, "No call with that code")
    return {"code": code, "peers": [p.public() for p in room.peers.values()],
            "full": len(room.peers) >= MAX_PEERS}


# --- family --------------------------------------------------------------------

class ContactIn(BaseModel):
    name: str = Field(min_length=1, max_length=40)
    relation: str | None = Field(None, max_length=40)
    lang: str = "hi"
    every_days: int | None = Field(None, ge=1, le=365)


class ContactPatch(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=40)
    relation: str | None = Field(None, max_length=40)
    lang: str | None = None
    every_days: int | None = Field(None, ge=1, le=365)


@app.get("/api/contacts")
def contacts(user: dict = Depends(need_user)):
    return store.list_contacts(user["id"])


@app.post("/api/contacts")
def add_contact(body: ContactIn, user: dict = Depends(need_user)):
    if body.lang not in LANGS:
        raise HTTPException(422, "Unknown language")
    return store.add_contact(user["id"], body.name, body.relation, body.lang, body.every_days)


@app.patch("/api/contacts/{cid}")
def edit_contact(cid: int, body: ContactPatch, user: dict = Depends(need_user)):
    c = store.update_contact(user["id"], cid, **body.model_dump(exclude_unset=True))
    if not c:
        raise HTTPException(404)
    return c


@app.delete("/api/contacts/{cid}")
def remove_contact(cid: int, user: dict = Depends(need_user)):
    store.delete_contact(user["id"], cid)
    return {"ok": True}


# --- calendar ------------------------------------------------------------------

DATE = r"^\d{4}-\d{2}-\d{2}$"
TIME = r"^([01]\d|2[0-3]):[0-5]\d$"


class EventIn(BaseModel):
    kind: str = "call"
    title: str = Field(min_length=1, max_length=120)
    date: str = Field(pattern=DATE)
    time: str | None = Field(None, pattern=TIME)
    who: str | None = Field(None, max_length=40)
    contact_id: int | None = None


class EventPatch(BaseModel):
    kind: str | None = None
    title: str | None = Field(None, min_length=1, max_length=120)
    date: str | None = Field(None, pattern=DATE)
    time: str | None = Field(None, pattern=TIME)
    who: str | None = Field(None, max_length=40)
    done: bool | None = None


@app.get("/api/events")
def events(start: str | None = None, end: str | None = None, user: dict = Depends(need_user)):
    return store.list_events(user["id"], start, end)


@app.post("/api/events")
def add_event(body: EventIn, user: dict = Depends(need_user)):
    if body.kind not in store.KINDS:
        raise HTTPException(422, "Unknown kind")
    return store.add_event(user["id"], body.kind, body.title, body.date, body.time, body.who, body.contact_id)


@app.patch("/api/events/{eid}")
def edit_event(eid: int, body: EventPatch, user: dict = Depends(need_user)):
    if body.kind and body.kind not in store.KINDS:
        raise HTTPException(422, "Unknown kind")
    e = store.update_event(user["id"], eid, **body.model_dump(exclude_unset=True))
    if not e:
        raise HTTPException(404)
    return e


@app.delete("/api/events/{eid}")
def remove_event(eid: int, user: dict = Depends(need_user)):
    store.delete_event(user["id"], eid)
    return {"ok": True}


@app.get("/api/dashboard")
def dashboard(start: str | None = None, end: str | None = None, user: dict = Depends(need_user)):
    """Everything the home screen needs in one request: family with when each was last called
    and when the next call is due, calendar events, past calls, and undated things to ask about."""
    calls = store.list_calls(user["id"], limit=200)
    fam = []
    for c in store.list_contacts(user["id"]):
        name = c["name"].lower()
        mine = [k for k in calls if k["contact_id"] == c["id"]
                or any(name in s.lower() or s.lower() in name for s in k["speakers"])]
        last = max((k["ended"] for k in mine), default=None)
        due = None
        if c["every_days"]:
            base = dt.date.fromtimestamp(last) if last else dt.date.today()
            due = (base + dt.timedelta(days=c["every_days"] if last else 0)).isoformat()
        fam.append(c | {"last_call": last, "next_due": due, "calls": len(mine)})
    open_items = [it | {"call_id": k["id"], "ended": k["ended"]}
                  for k in calls[:15] if k["summary"]
                  for it in k["summary"].get("items", []) if not it.get("date")]
    return {"user": user, "contacts": fam, "events": store.list_events(user["id"], start, end),
            "calls": [_call_card(k) for k in calls],
            "open_items": open_items}


def _call_card(k: dict) -> dict:
    """A past call as the dashboard lists it: who, how long, one line in both scripts, summary."""
    t = [e for e in k["transcript"] if not e.get("superseded")]   # lines a correction replaced
    stamps = [e["t"] for e in t if isinstance(e.get("t"), (int, float))]
    line = next((e for e in t if e.get("translations")), t[0] if t else None)
    preview = None
    if line:
        tr = next(iter((line.get("translations") or {}).items()), None)
        preview = {"speaker": line["speaker"], "lang": line["lang"], "text": line["text"],
                   "tr_lang": tr[0] if tr else None, "tr_text": tr[1] if tr else None}
    s = k["summary"] or {}
    return {"id": k["id"], "ended": k["ended"], "speakers": k["speakers"], "contact_id": k["contact_id"],
            "langs": sorted({e["lang"] for e in t}), "lines": len(t),
            "seconds": round(max(stamps) - min(stamps)) if len(stamps) > 1 else None,
            "preview": preview, "summary": s.get("summary"),
            "items": len(s.get("items") or []), "promises": len(s.get("promises") or [])}


# --- call memory -----------------------------------------------------------------

@app.get("/api/calls")
def calls(user: dict = Depends(need_user)):
    return store.list_calls(user["id"])


@app.get("/api/calls/{call_id}")
def call(call_id: int, user: dict = Depends(need_user)):
    c = store.get_call(call_id, user["id"])
    if not c:
        raise HTTPException(404)
    c["transcript"] = [e for e in c["transcript"] if not e.get("superseded")]
    return c


@app.delete("/api/calls/{call_id}")
def delete_call(call_id: int, user: dict = Depends(need_user)):
    """Forget a call: its transcript, summary, and the calendar items made from it."""
    if not store.delete_call(call_id, user["id"]):
        raise HTTPException(404)
    return {"ok": True}


@app.post("/api/calls/{call_id}/summary")
async def summarise(call_id: int, user: dict = Depends(need_user)):
    """Normally made when the call ends; this makes it for older calls. One sarvam-105b call."""
    if not store.get_call(call_id, user["id"]):
        raise HTTPException(404)
    s = await diary.summarise(call_id)
    if s is None:
        raise HTTPException(422, "Nothing was said in this call")
    return s


async def _upload(request: Request, kind: str, limit: int) -> tuple[bytes, str]:
    """A raw file body (no multipart dependency): its bytes and type, checked."""
    mime = request.headers.get("content-type", "").split(";")[0]
    if not mime.startswith(kind + "/"):
        raise HTTPException(415, f"Send {kind}")
    data = b""
    async for chunk in request.stream():
        data += chunk
        if len(data) > limit:
            raise HTTPException(413, "Too large")
    if not data:
        raise HTTPException(400, "Empty")
    return data, mime


@app.post("/api/rooms/{code}/photo")
async def share_photo(code: str, peer: str, request: Request):
    """Share a photo in a call: Sarvam Document AI reads it, the other person gets it translated."""
    room = hub.get(code)
    pipe = room.pipes.get(peer) if room else None
    if not pipe:
        raise HTTPException(404, "Not in this call")
    data, mime = await _upload(request, "image", 8_000_000)
    if MOCK:
        text = "Paracetamol 500 mg, one tablet after dinner, for 5 days."
    else:
        if not room.charge(sarvam.PRICE["doc_page"]):
            raise HTTPException(402, "This call has used its budget")
        try:
            async with httpx.AsyncClient() as http:
                text = await sarvam.read_document(http, data, mime, pipe.peer.lang)
        except Exception as e:  # noqa: BLE001
            log.warning("photo in room %s failed: %s", code, e)
            raise HTTPException(502, "The photo could not be read")
    text = text.strip()[:900]               # one screen of text; long letters are cut
    if not text:
        raise HTTPException(422, "No text found in the photo")
    await pipe.share_photo(text)
    return {"ok": True}


@app.post("/api/dictate")
async def dictate(request: Request, user: dict = Depends(need_user)):
    """Speak instead of typing: Sarvam Dictate turns a short clip into finished text."""
    data, mime = await _upload(request, "audio", 2_000_000)
    if MOCK:
        return {"text": "Dida's eye checkup"}
    try:
        async with httpx.AsyncClient() as http:
            return {"text": await sarvam.dictate(http, data, mime, user["lang"])}
    except Exception as e:  # noqa: BLE001
        log.warning("dictate failed: %s", e)
        raise HTTPException(502, "That could not be heard. Try again")


@app.websocket("/ws/rooms/{code}")
async def room_socket(ws: WebSocket, code: str, name: str = "Guest", lang: str = "en",
                      voice: int = 1, gender: str = ""):
    room = hub.get(code)
    await ws.accept()
    if not room or len(room.peers) >= MAX_PEERS or lang not in LANGS:
        reason = "No call with that code" if not room else (
            "This call is full" if len(room.peers) >= MAX_PEERS else "Unknown language")
        await ws.close(code=4404, reason=reason)
        return
    peer = Peer(id=secrets.token_hex(4), name=name.strip()[:24] or "Guest", lang=lang, ws=ws,
                voice=bool(voice), gender=gender if gender in ("m", "f") else None)
    writer = asyncio.create_task(peer.writer())
    room.add(peer)
    pipe = room.pipes[peer.id]
    log.info("room %s: %s joined (%s), %d in call", code, peer.name, lang, len(room.peers))
    try:
        while True:
            msg = await ws.receive()
            if msg["type"] == "websocket.disconnect":
                break
            if (data := msg.get("bytes")) is not None:
                if data[:1] == b"\x01" and len(data) == FRAME_BYTES + 1:
                    await pipe.frame(data[1:])
                continue
            m = json.loads(msg.get("text") or "{}")
            kind = m.get("type")
            if kind == "speech_end":
                await pipe.speech_end()
            elif kind == "speech_pause":
                await pipe.speech_pause()
            elif kind == "speech_resume":
                pipe.speech_resume()
            elif kind == "prefs":
                room.update(peer, m.get("lang"), m.get("voice"))
    except WebSocketDisconnect:
        pass
    finally:
        writer.cancel()
        await room.remove(peer)
        log.info("room %s: %s left", code, peer.name)
