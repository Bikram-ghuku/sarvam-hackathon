"""Accounts, family, calendar and call memory, in one SQLite file.

users     a person with an account (the one who starts calls; the person they call joins as a guest)
sessions  bearer tokens
contacts  family members a user calls: name, relation, language, how often they want to call
events    the calendar: planned calls, check-ups and follow-ups, by hand or from call summaries
calls     transcripts of finished calls, with a summary once made
"""

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from pathlib import Path

DB = Path(os.environ.get("SETU_DB") or Path(__file__).resolve().parents[2] / "data" / "setu.db")
KINDS = ("call", "checkup", "followup")


def _db() -> sqlite3.Connection:
    DB.parent.mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("pragma foreign_keys = on")
    c.executescript("""
    create table if not exists calls (
        id integer primary key, room text, ended real, transcript text, summary text);
    create table if not exists users (
        id integer primary key, email text unique not null, name text not null, lang text not null,
        pw_hash text not null, salt text not null, created real not null);
    create table if not exists sessions (
        token text primary key, user_id integer not null references users(id) on delete cascade,
        created real not null);
    create table if not exists contacts (
        id integer primary key, user_id integer not null references users(id) on delete cascade,
        name text not null, relation text, lang text not null, every_days integer);
    create table if not exists events (
        id integer primary key, user_id integer not null references users(id) on delete cascade,
        kind text not null, title text not null, who text, date text not null, time text,
        contact_id integer references contacts(id) on delete set null,
        call_id integer references calls(id) on delete set null,
        done integer not null default 0, created real not null);
    """)
    cols = {r["name"] for r in c.execute("pragma table_info(calls)")}
    for col, typ in (("user_id", "integer"), ("contact_id", "integer")):
        if col not in cols:
            c.execute(f"alter table calls add column {col} {typ}")
    return c


# --- accounts ----------------------------------------------------------------

def _hash(password: str, salt: bytes) -> str:
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1).hex()


def _user(r) -> dict:
    return {"id": r["id"], "email": r["email"], "name": r["name"], "lang": r["lang"]}


def create_user(email: str, name: str, lang: str, password: str) -> dict:
    """Raises ValueError if the email is taken. The very first account also takes the calls
    made before accounts existed, so nothing recorded earlier is lost."""
    salt = os.urandom(16)
    with _db() as c:
        try:
            cur = c.execute("insert into users (email, name, lang, pw_hash, salt, created) values (?,?,?,?,?,?)",
                            (email.lower().strip(), name.strip(), lang, _hash(password, salt), salt.hex(), time.time()))
        except sqlite3.IntegrityError:
            raise ValueError("An account with this email already exists")
        uid = cur.lastrowid
        if c.execute("select count(*) from users").fetchone()[0] == 1:
            c.execute("update calls set user_id = ? where user_id is null", (uid,))
        return _user(c.execute("select * from users where id = ?", (uid,)).fetchone())


def check_password(email: str, password: str) -> dict | None:
    with _db() as c:
        r = c.execute("select * from users where email = ?", (email.lower().strip(),)).fetchone()
    if not r or not hmac.compare_digest(r["pw_hash"], _hash(password, bytes.fromhex(r["salt"]))):
        return None
    return _user(r)


def new_session(user_id: int) -> str:
    token = secrets.token_urlsafe(32)
    with _db() as c:
        c.execute("insert into sessions values (?, ?, ?)", (token, user_id, time.time()))
    return token


def user_for_token(token: str) -> dict | None:
    with _db() as c:
        r = c.execute("select u.* from sessions s join users u on u.id = s.user_id where s.token = ?",
                      (token,)).fetchone()
    return _user(r) if r else None


def end_session(token: str) -> None:
    with _db() as c:
        c.execute("delete from sessions where token = ?", (token,))


# --- family ------------------------------------------------------------------

def _contact(r) -> dict:
    return {k: r[k] for k in ("id", "name", "relation", "lang", "every_days")}


def list_contacts(user_id: int) -> list[dict]:
    with _db() as c:
        rows = c.execute("select * from contacts where user_id = ? order by name", (user_id,)).fetchall()
    return [_contact(r) for r in rows]


def add_contact(user_id: int, name: str, relation: str | None, lang: str, every_days: int | None) -> dict:
    with _db() as c:
        cur = c.execute("insert into contacts (user_id, name, relation, lang, every_days) values (?,?,?,?,?)",
                        (user_id, name.strip(), (relation or "").strip() or None, lang, every_days))
        return _contact(c.execute("select * from contacts where id = ?", (cur.lastrowid,)).fetchone())


def update_contact(user_id: int, cid: int, **fields) -> dict | None:
    fields = {k: v for k, v in fields.items() if k in ("name", "relation", "lang", "every_days")}
    with _db() as c:
        if fields:
            c.execute(f"update contacts set {', '.join(f'{k} = ?' for k in fields)} where id = ? and user_id = ?",
                      (*fields.values(), cid, user_id))
        r = c.execute("select * from contacts where id = ? and user_id = ?", (cid, user_id)).fetchone()
    return _contact(r) if r else None


def delete_contact(user_id: int, cid: int) -> None:
    with _db() as c:
        c.execute("delete from contacts where id = ? and user_id = ?", (cid, user_id))


# --- calendar ----------------------------------------------------------------

def _event(r) -> dict:
    return {k: r[k] for k in ("id", "kind", "title", "who", "date", "time", "contact_id", "call_id")} | {
        "done": bool(r["done"])}


def list_events(user_id: int, start: str | None = None, end: str | None = None) -> list[dict]:
    q, args = "select * from events where user_id = ?", [user_id]
    if start:
        q += " and date >= ?"; args.append(start)
    if end:
        q += " and date <= ?"; args.append(end)
    with _db() as c:
        rows = c.execute(q + " order by date, coalesce(time, '99:99'), id", args).fetchall()
    return [_event(r) for r in rows]


def add_event(user_id: int, kind: str, title: str, date: str, time_: str | None = None, who: str | None = None,
              contact_id: int | None = None, call_id: int | None = None) -> dict:
    with _db() as c:
        cur = c.execute("insert into events (user_id, kind, title, who, date, time, contact_id, call_id, created) "
                        "values (?,?,?,?,?,?,?,?,?)",
                        (user_id, kind, title.strip(), who, date, time_, contact_id, call_id, time.time()))
        return _event(c.execute("select * from events where id = ?", (cur.lastrowid,)).fetchone())


def update_event(user_id: int, eid: int, **fields) -> dict | None:
    fields = {k: v for k, v in fields.items() if k in ("kind", "title", "who", "date", "time", "done", "contact_id")}
    if "done" in fields:
        fields["done"] = int(bool(fields["done"]))
    with _db() as c:
        if fields:
            c.execute(f"update events set {', '.join(f'{k} = ?' for k in fields)} where id = ? and user_id = ?",
                      (*fields.values(), eid, user_id))
        r = c.execute("select * from events where id = ? and user_id = ?", (eid, user_id)).fetchone()
    return _event(r) if r else None


def delete_event(user_id: int, eid: int) -> None:
    with _db() as c:
        c.execute("delete from events where id = ? and user_id = ?", (eid, user_id))


# --- calls -------------------------------------------------------------------

def save_call(room: str, transcript: list[dict], user_id: int | None = None, contact_id: int | None = None) -> int:
    with _db() as c:
        cur = c.execute("insert into calls (room, ended, transcript, user_id, contact_id) values (?, ?, ?, ?, ?)",
                        (room, time.time(), json.dumps(transcript, ensure_ascii=False), user_id, contact_id))
        return cur.lastrowid


def list_calls(user_id: int, limit: int = 50) -> list[dict]:
    with _db() as c:
        rows = c.execute("select * from calls where user_id = ? order by ended desc limit ?",
                         (user_id, limit)).fetchall()
    return [_row(r) for r in rows]


def get_call(call_id: int, user_id: int | None = None) -> dict | None:
    """With user_id, only that user's call."""
    with _db() as c:
        r = c.execute("select * from calls where id = ?", (call_id,)).fetchone()
    if not r or (user_id is not None and r["user_id"] != user_id):
        return None
    return _row(r)


def set_summary(call_id: int, summary: dict) -> None:
    with _db() as c:
        c.execute("update calls set summary = ? where id = ?",
                  (json.dumps(summary, ensure_ascii=False), call_id))


def delete_call(call_id: int, user_id: int) -> bool:
    with _db() as c:
        n = c.execute("delete from calls where id = ? and user_id = ?", (call_id, user_id)).rowcount
        if n:
            c.execute("delete from events where call_id = ? and user_id = ?", (call_id, user_id))
    return bool(n)


def _row(r) -> dict:
    t = json.loads(r["transcript"])
    return {"id": r["id"], "room": r["room"], "ended": r["ended"], "transcript": t,
            "speakers": sorted({e["speaker"] for e in t}), "user_id": r["user_id"],
            "contact_id": r["contact_id"],
            "summary": json.loads(r["summary"]) if r["summary"] else None}
