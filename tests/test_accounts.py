"""Accounts, family, calendar and summaries, against a throwaway database. Free: mock mode.

    SETU_MOCK=1 uv run python tests/test_accounts.py
"""
import asyncio
import datetime as dt
import os
import sys
import tempfile
from pathlib import Path

os.environ["SETU_MOCK"] = "1"
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from setu import store  # noqa: E402

store.DB = Path(tempfile.mkdtemp()) / "test.db"

from fastapi.testclient import TestClient  # noqa: E402

from setu import diary  # noqa: E402
from setu.app import app  # noqa: E402

c = TestClient(app)


def main():
    # an old call from before accounts existed goes to the first account
    old = store.save_call("abc-defg", [{"t": 0, "speaker": "Dida", "lang": "bn", "text": "হ্যালো", "translations": {}}])

    r = c.post("/api/auth/signup", json={"name": "Arjun", "email": "arjun@example.com", "password": "short", "lang": "hi"})
    assert r.status_code == 422, r.text                       # password too short
    r = c.post("/api/auth/signup", json={"name": "Arjun", "email": "Arjun@Example.com", "password": "correct horse", "lang": "hi"})
    assert r.status_code == 200, r.text
    tok = r.json()["token"]; H = {"Authorization": f"Bearer {tok}"}
    assert c.post("/api/auth/signup", json={"name": "A", "email": "arjun@example.com", "password": "another one"}).status_code == 409
    assert c.post("/api/auth/login", json={"email": "arjun@example.com", "password": "wrong pass"}).status_code == 401
    assert c.post("/api/auth/login", json={"email": "ARJUN@example.com", "password": "correct horse"}).status_code == 200
    assert c.get("/api/me", headers=H).json()["name"] == "Arjun"
    assert c.get("/api/calls").status_code == 401
    assert [k["id"] for k in c.get("/api/calls", headers=H).json()] == [old]

    # a second user sees nothing of the first
    r2 = c.post("/api/auth/signup", json={"name": "Meera", "email": "meera@example.com", "password": "correct horse"})
    H2 = {"Authorization": f"Bearer {r2.json()['token']}"}
    assert c.get("/api/calls", headers=H2).json() == []
    assert c.get(f"/api/calls/{old}", headers=H2).status_code == 404

    # family and calendar
    dida = c.post("/api/contacts", headers=H, json={"name": "Dida", "relation": "Grandmother", "lang": "bn", "every_days": 3}).json()
    assert c.post("/api/contacts", headers=H, json={"name": "X", "lang": "fr"}).status_code == 422
    today = dt.date.today()
    ev = c.post("/api/events", headers=H, json={"kind": "call", "title": "Call Dida", "date": today.isoformat(),
                                                "time": "19:30", "contact_id": dida["id"]}).json()
    assert c.patch(f"/api/events/{ev['id']}", headers=H, json={"done": True}).json()["done"] is True
    assert c.patch(f"/api/events/{ev['id']}", headers=H2, json={"done": False}).status_code == 404
    assert c.post("/api/events", headers=H, json={"kind": "call", "title": "x", "date": "tomorrow"}).status_code == 422

    # a call started from Dida's card is owned, then summarised into the calendar
    code = c.post("/api/rooms", headers=H, json={"contact_id": dida["id"]}).json()["code"]
    assert code and c.post("/api/rooms").status_code == 200        # guests can still start calls
    cid = store.save_call(code, [{"t": 0, "speaker": "Dida", "lang": "bn", "text": "মঙ্গলবার চোখের ডাক্তার",
                                  "translations": {"hi": "मंगलवार को आँखों का डॉक्टर"}}], user_id=1, contact_id=dida["id"])
    s = asyncio.run(diary.summarise(cid))
    assert s["summary"] and len(s["items"]) == 2
    evs = c.get("/api/events", headers=H).json()
    auto = [e for e in evs if e["call_id"] == cid]
    assert len(auto) == 1 and auto[0]["kind"] == "checkup" and auto[0]["contact_id"] == dida["id"]

    d = c.get("/api/dashboard", headers=H).json()
    fam = d["contacts"][0]
    assert fam["calls"] == 2 and fam["next_due"] == (today + dt.timedelta(days=3)).isoformat(), fam
    assert [it["title"] for it in d["open_items"]] == ["Ask Rimi about her results"]
    assert c.post(f"/api/calls/{cid}/summary", headers=H).json()["summary"] == s["summary"]  # stored, not remade

    # the model's reply may carry text around the JSON
    raw = 'Here you go:\n{"summary": "Dida has a checkup.", "items": [{"kind": "checkup", "title": "Eye checkup", ' \
          '"who": "Dida", "date": "2020-01-01", "time": "25:00"}]}'
    p = diary._parse(raw)
    assert p["summary"] == "Dida has a checkup."
    items = diary._clean_items(p["items"], today)
    assert items[0]["date"] is None and items[0]["time"] is None    # past date and bad time dropped

    card = next(k for k in d["calls"] if k["id"] == cid)
    assert card["preview"]["tr_lang"] == "hi" and card["items"] == 2 and card["lines"] == 1, card
    assert c.delete(f"/api/calls/{cid}", headers=H2).status_code == 404
    assert c.delete(f"/api/calls/{cid}", headers=H).status_code == 200
    assert not [e for e in c.get("/api/events", headers=H).json() if e["call_id"] == cid]

    assert s.get("mood") == "okay"                               # Sarvam Prism (fixed in mock)

    # Dictate: an audio clip becomes text; anything else is refused
    assert c.post("/api/dictate", content=b"x" * 100, headers={**H, "Content-Type": "audio/webm"}).json()["text"]
    assert c.post("/api/dictate", content=b"x", headers={**H, "Content-Type": "text/plain"}).status_code == 415
    assert c.post("/api/dictate", content=b"x", headers={"Content-Type": "audio/webm"}).status_code == 401

    # a photo shared in a call: read, shown to both, translated for the listener, kept in the transcript
    code = c.post("/api/rooms").json()["code"]
    with c.websocket_connect(f"/ws/rooms/{code}?name=Arjun&lang=hi") as a, \
         c.websocket_connect(f"/ws/rooms/{code}?name=Dida&lang=bn") as b:
        me = a.receive_json()["you"]["id"]
        img = {"Content-Type": "image/jpeg"}
        assert c.post(f"/api/rooms/{code}/photo?peer=nobody", content=b"x", headers=img).status_code == 404
        assert c.post(f"/api/rooms/{code}/photo?peer={me}", content=b"x", headers={"Content-Type": "audio/ogg"}).status_code == 415
        assert c.post(f"/api/rooms/{code}/photo?peer={me}", content=b"\xff" * 100, headers=img).status_code == 200
        got = []
        while not any(m.get("stage") == "translated" for m in got):
            m = b.receive_json()
            if m.get("photo"):
                got.append(m)
        assert got[0]["stage"] == "final" and "Paracetamol" in got[0]["original"], got
        assert got[-1]["lang"] == "bn" and got[-1]["text"], got
        room = __import__("setu.app", fromlist=["hub"]).hub.get(code)
        assert room.transcript[-1]["photo"] and room.transcript[-1]["translations"].get("bn")

    assert c.post("/api/auth/logout", headers=H).status_code == 200
    assert c.get("/api/me", headers=H).status_code == 401
    print("PASS")


if __name__ == "__main__":
    main()
