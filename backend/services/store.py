"""
Farmer accounts, saved fields and analysis history (SQLite).

* Login is phone number + 4-6 digit PIN (no email/password — closer to how farmers use apps).
* PINs are stored as salted hashes (werkzeug / scrypt); tokens are signed and expire after 30 days.
* Five wrong PINs lock the number for 10 minutes.
* Every query is scoped to the authenticated user id.
"""
from __future__ import annotations

import json
import os
import re
import secrets
import sqlite3
import threading
import time
from functools import wraps
from pathlib import Path

from flask import g, jsonify, request
from itsdangerous import BadSignature, SignatureExpired, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash

DATA = Path(__file__).resolve().parents[2] / "data"
DB_PATH = Path(os.environ.get("AGRISENSE_DB", DATA / "agrisense.db"))
TOKEN_AGE = 30 * 24 * 3600
_LOCK = threading.Lock()
_FAILS: dict[str, list[float]] = {}


def _secret() -> str:
    env = os.environ.get("AGRISENSE_SECRET")
    if env:
        return env
    path = DATA / "secret.key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
        os.chmod(path, 0o600)
    return path.read_text().strip()


SIGNER = URLSafeTimedSerializer(_secret(), salt="agrisense-auth")

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
  id INTEGER PRIMARY KEY, phone TEXT UNIQUE NOT NULL, name TEXT NOT NULL, pin_hash TEXT NOT NULL,
  lang TEXT DEFAULT 'pa', created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS fields (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), name TEXT NOT NULL,
  geometry TEXT NOT NULL, area_acre REAL, village TEXT, district TEXT, state TEXT,
  created REAL NOT NULL, archived INTEGER DEFAULT 0);
CREATE TABLE IF NOT EXISTS analyses (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), field_id INTEGER REFERENCES fields(id),
  season TEXT, irrigation TEXT, objective TEXT, top_crop TEXT, summary TEXT, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS plantings (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), field_id INTEGER NOT NULL REFERENCES fields(id),
  crop TEXT NOT NULL, season TEXT, sown_on TEXT NOT NULL, created REAL NOT NULL, active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS questions (
  id INTEGER PRIMARY KEY, user_id INTEGER NOT NULL REFERENCES users(id), field_id INTEGER REFERENCES fields(id),
  planting_id INTEGER REFERENCES plantings(id), lang TEXT, kind TEXT, transcript TEXT, answer TEXT NOT NULL,
  created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS ix_fields_user ON fields(user_id);
CREATE INDEX IF NOT EXISTS ix_plantings_field ON plantings(field_id);
CREATE INDEX IF NOT EXISTS ix_questions_field ON questions(field_id);
CREATE INDEX IF NOT EXISTS ix_analyses_user ON analyses(user_id);
"""


def db() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=10)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    return con


def init():
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with _LOCK, db() as con:
        con.execute("PRAGMA journal_mode = WAL")  # readers do not wait for a writer (diary opens while a question saves)
        con.executescript(SCHEMA)


def _json_capped(obj: dict, limit: int) -> str:
    """JSON text no longer than `limit`, made by shortening the longest strings, never by cutting the JSON itself
    (a cut JSON string cannot be read back and would break the whole diary)."""
    text = json.dumps(obj, ensure_ascii=False)
    cap = 4000
    while len(text) > limit and cap > 50:
        def trim(v):
            if isinstance(v, str):
                return v if len(v) <= cap else v[:cap] + "…"
            if isinstance(v, list):
                return [trim(x) for x in v][:50]
            if isinstance(v, dict):
                return {k: trim(x) for k, x in v.items()}
            return v
        text = json.dumps(trim(obj), ensure_ascii=False)
        cap //= 2
    return text if len(text) <= limit else json.dumps({"answer": "(answer too long to save)"})


def _loads(text: str | None, default):
    try:
        return json.loads(text) if text else default
    except ValueError:
        return default


def _phone(raw: str) -> str | None:
    digits = re.sub(r"\D", "", raw or "")
    if digits.startswith("91") and len(digits) == 12:
        digits = digits[2:]
    return digits if re.fullmatch(r"[6-9]\d{9}", digits) else None


def _pin_ok(pin: str) -> bool:
    return bool(re.fullmatch(r"\d{4,6}", pin or ""))


def _token(uid: int) -> str:
    return SIGNER.dumps({"uid": uid})


def _user_json(r) -> dict:
    return {"id": r["id"], "name": r["name"], "phone": r["phone"][:2] + "••••••" + r["phone"][-2:], "lang": r["lang"]}


def require_auth(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        h = request.headers.get("Authorization", "")
        if not h.startswith("Bearer "):
            return jsonify({"error": "login required"}), 401
        try:
            g.uid = SIGNER.loads(h[7:], max_age=TOKEN_AGE)["uid"]
        except (BadSignature, SignatureExpired):
            return jsonify({"error": "session expired, please log in again"}), 401
        with db() as con:  # a valid signature for an account that no longer exists (e.g. database reset)
            if not con.execute("SELECT 1 FROM users WHERE id=?", (g.uid,)).fetchone():
                return jsonify({"error": "session expired, please log in again"}), 401
        return fn(*a, **kw)
    return wrapper


def register(body: dict):
    phone, name, pin = _phone(body.get("phone")), (body.get("name") or "").strip()[:60], body.get("pin")
    if not phone:
        return {"error": "Enter a valid 10-digit mobile number"}, 400
    if not name:
        return {"error": "Enter your name"}, 400
    if not _pin_ok(pin):
        return {"error": "PIN must be 4 to 6 digits"}, 400
    with _LOCK, db() as con:
        if con.execute("SELECT 1 FROM users WHERE phone=?", (phone,)).fetchone():
            return {"error": "This number is already registered — log in instead"}, 409
        cur = con.execute("INSERT INTO users(phone,name,pin_hash,lang,created) VALUES (?,?,?,?,?)",
                          (phone, name, generate_password_hash(pin), body.get("lang") if body.get("lang") in ("pa", "hi", "en") else "pa",
                           time.time()))
        row = con.execute("SELECT * FROM users WHERE id=?", (cur.lastrowid,)).fetchone()
    return {"token": _token(row["id"]), "user": _user_json(row)}, 201


def login(body: dict):
    phone, pin = _phone(body.get("phone")), body.get("pin") or ""
    if not phone:
        return {"error": "Enter a valid 10-digit mobile number"}, 400
    now = time.time()
    fails = [t for t in _FAILS.get(phone, []) if now - t < 600]
    if len(fails) >= 5:
        return {"error": "Too many wrong PINs — try again in 10 minutes"}, 429
    with db() as con:
        row = con.execute("SELECT * FROM users WHERE phone=?", (phone,)).fetchone()
    if not row or not check_password_hash(row["pin_hash"], pin):
        _FAILS[phone] = fails + [now]
        return {"error": "Wrong number or PIN"}, 401
    _FAILS.pop(phone, None)
    return {"token": _token(row["id"]), "user": _user_json(row)}, 200


def me(uid: int):
    with db() as con:
        row = con.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    return (_user_json(row), 200) if row else ({"error": "not found"}, 404)


def list_fields(uid: int):
    with db() as con:
        rows = con.execute("""SELECT f.*, (SELECT top_crop FROM analyses a WHERE a.field_id=f.id ORDER BY created DESC LIMIT 1) AS last_crop,
                                     (SELECT created FROM analyses a WHERE a.field_id=f.id ORDER BY created DESC LIMIT 1) AS last_run,
                                     (SELECT crop FROM plantings p WHERE p.field_id=f.id AND p.active=1 ORDER BY created DESC LIMIT 1) AS pl_crop,
                                     (SELECT sown_on FROM plantings p WHERE p.field_id=f.id AND p.active=1 ORDER BY created DESC LIMIT 1) AS pl_sown
                              FROM fields f WHERE user_id=? AND archived=0 ORDER BY created DESC""", (uid,)).fetchall()
    return [{"id": r["id"], "name": r["name"], "geometry": json.loads(r["geometry"]), "area_acre": r["area_acre"],
             "village": r["village"], "district": r["district"], "state": r["state"], "created": r["created"],
             "last_crop": r["last_crop"], "last_run": r["last_run"],
             "planting": {"crop": r["pl_crop"], "sown_on": r["pl_sown"]} if r["pl_crop"] else None} for r in rows]


def save_field(uid: int, body: dict):
    geom = body.get("geometry") or {}
    ring = (geom.get("coordinates") or [[]])[0]
    if geom.get("type") != "Polygon" or len(ring) < 4:
        return {"error": "Field outline must be a polygon"}, 400
    from . import region
    if not region.field_inside(geom):
        return {"error": region.MESSAGE}, 400
    name = (body.get("name") or "My field").strip()[:60]
    with _LOCK, db() as con:
        cur = con.execute("""INSERT INTO fields(user_id,name,geometry,area_acre,village,district,state,created)
                             VALUES (?,?,?,?,?,?,?,?)""",
                          (uid, name, json.dumps(geom), body.get("area_acre"), body.get("village"), body.get("district"),
                           body.get("state"), time.time()))
    return {"id": cur.lastrowid, "name": name}, 201


def archive_field(uid: int, fid: int):
    with _LOCK, db() as con:
        n = con.execute("UPDATE fields SET archived=1 WHERE id=? AND user_id=?", (fid, uid)).rowcount
    return ({"ok": True}, 200) if n else ({"error": "not found"}, 404)


def add_history(uid: int, body: dict):
    fid = body.get("field_id")
    with _LOCK, db() as con:
        if fid and not con.execute("SELECT 1 FROM fields WHERE id=? AND user_id=?", (fid, uid)).fetchone():
            return {"error": "field not found"}, 404
        dup = con.execute("""SELECT id FROM analyses WHERE user_id=? AND IFNULL(field_id,0)=IFNULL(?,0) AND season IS ?
                             AND objective IS ? AND top_crop IS ? AND created > ?""",
                          (uid, fid, body.get("season"), body.get("objective"), body.get("top_crop"), time.time() - 600)).fetchone()
        if dup:  # same advice again within 10 minutes: keep one entry
            return {"id": dup["id"], "duplicate": True}, 200
        cur = con.execute("""INSERT INTO analyses(user_id,field_id,season,irrigation,objective,top_crop,summary,created)
                             VALUES (?,?,?,?,?,?,?,?)""",
                          (uid, fid, body.get("season"), body.get("irrigation"), body.get("objective"),
                           body.get("top_crop"), _json_capped(body.get("summary") or {}, 20000), time.time()))
    return {"id": cur.lastrowid}, 201


def history(uid: int):
    with db() as con:
        rows = con.execute("""SELECT a.*, f.name AS field_name FROM analyses a LEFT JOIN fields f ON f.id=a.field_id
                              WHERE a.user_id=? ORDER BY a.created DESC LIMIT 50""", (uid,)).fetchall()
    return [{"id": r["id"], "field_id": r["field_id"], "field_name": r["field_name"], "season": r["season"],
             "irrigation": r["irrigation"], "objective": r["objective"], "top_crop": r["top_crop"],
             "summary": _loads(r["summary"], {}), "created": r["created"]} for r in rows]


# ------------------------------------------------------------------ crop diary: what was sown when, and the farmer's questions
def _field_row(con, uid: int, fid: int):
    return con.execute("SELECT * FROM fields WHERE id=? AND user_id=? AND archived=0", (fid, uid)).fetchone()


def set_planting(uid: int, fid: int, crop: str, sown_on: str, season: str | None):
    """Record the crop and sowing date on a saved field. The previous planting on that field is closed."""
    with _LOCK, db() as con:
        if not _field_row(con, uid, fid):
            return {"error": "field not found"}, 404
        con.execute("UPDATE plantings SET active=0 WHERE field_id=? AND user_id=?", (fid, uid))
        cur = con.execute("INSERT INTO plantings(user_id,field_id,crop,season,sown_on,created) VALUES (?,?,?,?,?,?)",
                          (uid, fid, crop, season, sown_on, time.time()))
    return {"id": cur.lastrowid, "field_id": fid, "crop": crop, "sown_on": sown_on, "season": season}, 201


def _planting_json(r) -> dict | None:
    return {"id": r["id"], "crop": r["crop"], "season": r["season"], "sown_on": r["sown_on"], "created": r["created"]} if r else None


def _question_json(r) -> dict:
    return {"id": r["id"], "planting_id": r["planting_id"], "lang": r["lang"], "kind": r["kind"],
            "transcript": r["transcript"], "answer": _loads(r["answer"], {"answer": ""}), "created": r["created"]}


def field_detail(uid: int, fid: int) -> dict | None:
    with db() as con:
        f = _field_row(con, uid, fid)
        if not f:
            return None
        pl = con.execute("SELECT * FROM plantings WHERE field_id=? AND user_id=? AND active=1 ORDER BY created DESC LIMIT 1",
                         (fid, uid)).fetchone()
        past = con.execute("SELECT * FROM plantings WHERE field_id=? AND user_id=? AND active=0 ORDER BY sown_on DESC LIMIT 10",
                           (fid, uid)).fetchall()
        qs = con.execute("SELECT * FROM questions WHERE field_id=? AND user_id=? ORDER BY created DESC LIMIT 50",
                         (fid, uid)).fetchall()
        an = con.execute("SELECT * FROM analyses WHERE field_id=? AND user_id=? ORDER BY created DESC LIMIT 10",
                         (fid, uid)).fetchall()
    return {"field": {"id": f["id"], "name": f["name"], "geometry": json.loads(f["geometry"]), "area_acre": f["area_acre"],
                      "village": f["village"], "district": f["district"], "state": f["state"], "created": f["created"]},
            "planting": _planting_json(pl), "past_plantings": [_planting_json(r) for r in past],
            "questions": [_question_json(r) for r in qs],
            "analyses": [{"id": r["id"], "season": r["season"], "top_crop": r["top_crop"], "objective": r["objective"],
                          "created": r["created"]} for r in an]}


def add_question(uid: int, fid: int | None, planting_id: int | None, lang: str, kind: str, answer: dict) -> int:
    with _LOCK, db() as con:
        cur = con.execute("""INSERT INTO questions(user_id,field_id,planting_id,lang,kind,transcript,answer,created)
                             VALUES (?,?,?,?,?,?,?,?)""",
                          (uid, fid, planting_id, lang, kind, (answer.get("transcript") or "")[:2000],
                           _json_capped(answer, 40000), time.time()))
    return cur.lastrowid


def uid_from_header() -> int | None:
    """The logged-in user if a valid token was sent, else None (for routes that work with or without an account)."""
    h = request.headers.get("Authorization", "")
    if not h.startswith("Bearer "):
        return None
    try:
        uid = SIGNER.loads(h[7:], max_age=TOKEN_AGE)["uid"]
    except (BadSignature, SignatureExpired):
        return None
    with db() as con:
        return uid if con.execute("SELECT 1 FROM users WHERE id=?", (uid,)).fetchone() else None


def question(qid: int) -> dict | None:
    """One saved question (used by the signed speech link, which carries the id)."""
    with db() as con:
        r = con.execute("SELECT * FROM questions WHERE id=?", (qid,)).fetchone()
    return _question_json(r) if r else None
