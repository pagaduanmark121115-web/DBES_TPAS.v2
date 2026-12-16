"""Database layer: Turso (over its HTTP API) or a local SQLite file.

* Turso is used when TURSO_DATABASE_URL and TURSO_AUTH_TOKEN are set (in
  .streamlit/secrets.toml or as environment variables).
* Otherwise a local SQLite file (dbes_tpas_local.db) is used, for testing only.

Talking to Turso over plain HTTPS (``requests``) avoids the native libsql
package, which has no reliable Windows build.
"""
from __future__ import annotations

import base64
import os
import sqlite3
import threading

import requests


class IntegrityError(Exception):
    """A UNIQUE / constraint violation (same error for both backends)."""


SCHEMA = [
    """CREATE TABLE IF NOT EXISTS settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS admins (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        username TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        created_at TEXT NOT NULL
    )""",
    # One row per teacher per school year; its token is the student link.
    """CREATE TABLE IF NOT EXISTS evaluations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        token TEXT NOT NULL UNIQUE,
        teacher_name TEXT NOT NULL,
        school TEXT NOT NULL,
        subjects TEXT NOT NULL DEFAULT '',
        sections TEXT NOT NULL DEFAULT '',
        sy TEXT NOT NULL,
        level TEXT NOT NULL DEFAULT '',
        is_open INTEGER NOT NULL DEFAULT 1,
        created_at TEXT NOT NULL
    )""",
    # Who has already rated (hash only). NOT linked to the answers.
    """CREATE TABLE IF NOT EXISTS submissions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        evaluation_id INTEGER NOT NULL,
        voter_hash TEXT NOT NULL,
        submitted_on TEXT NOT NULL,
        section TEXT NOT NULL DEFAULT '',
        student_name TEXT NOT NULL DEFAULT '',
        UNIQUE (evaluation_id, voter_hash)
    )""",
    # The anonymous answers: JSON list of 28 scores + verbatim comments.
    """CREATE TABLE IF NOT EXISTS responses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        evaluation_id INTEGER NOT NULL,
        submitted_on TEXT NOT NULL,
        scores TEXT NOT NULL,
        comment_strategy TEXT NOT NULL DEFAULT '',
        comment_classroom TEXT NOT NULL DEFAULT ''
    )""",
    """CREATE TABLE IF NOT EXISTS otps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        evaluation_id INTEGER NOT NULL,
        voter_hash TEXT NOT NULL,
        code_hash TEXT NOT NULL,
        expires_at INTEGER NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        created_at INTEGER NOT NULL
    )""",
    "CREATE INDEX IF NOT EXISTS idx_responses_eval ON responses (evaluation_id)",
    "CREATE INDEX IF NOT EXISTS idx_otps_lookup ON otps (evaluation_id, voter_hash)",
]


class SqliteDB:
    kind = "Local SQLite file (testing only)"

    def __init__(self, path):
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._lock = threading.Lock()

    def _run(self, sql, params=()):
        with self._lock:
            try:
                cur = self._conn.execute(sql, tuple(params))
                rows = [dict(r) for r in cur.fetchall()] if cur.description else []
                self._conn.commit()
                return rows, cur.lastrowid
            except sqlite3.IntegrityError as exc:
                self._conn.rollback()
                raise IntegrityError(str(exc)) from exc

    def query(self, sql, params=()):
        return self._run(sql, params)[0]

    def execute(self, sql, params=()):
        self._run(sql, params)

    def insert(self, sql, params=()):
        return self._run(sql, params)[1]

    def init_schema(self):
        for stmt in SCHEMA:
            self.execute(stmt)


def _arg(value):
    if value is None:
        return {"type": "null"}
    if isinstance(value, bool):
        return {"type": "integer", "value": str(int(value))}
    if isinstance(value, int):
        return {"type": "integer", "value": str(value)}
    if isinstance(value, float):
        return {"type": "float", "value": value}
    if isinstance(value, bytes):
        return {"type": "blob", "base64": base64.b64encode(value).decode()}
    return {"type": "text", "value": str(value)}


def _val(cell):
    kind = cell.get("type")
    if kind == "null":
        return None
    if kind == "integer":
        return int(cell["value"])
    if kind == "float":
        return float(cell["value"])
    if kind == "blob":
        return base64.b64decode(cell.get("base64", ""))
    return cell.get("value")


class TursoDB:
    kind = "Turso"

    def __init__(self, url, token):
        self.base = url.strip().replace("libsql://", "https://").rstrip("/")
        self.token = token.strip()

    def _pipeline(self, statements):
        requests_body = [
            {"type": "execute",
             "stmt": {"sql": sql, "args": [_arg(p) for p in params]}}
            for sql, params in statements
        ]
        requests_body.append({"type": "close"})
        last_error = None
        for _attempt in range(2):  # one retry for cold starts / blips
            try:
                resp = requests.post(
                    f"{self.base}/v2/pipeline",
                    json={"requests": requests_body},
                    headers={"Authorization": f"Bearer {self.token}"},
                    timeout=30,
                )
                break
            except requests.RequestException as exc:
                last_error = exc
        else:
            raise RuntimeError(f"Cannot reach Turso: {last_error}")
        if resp.status_code != 200:
            raise RuntimeError(f"Turso HTTP {resp.status_code}: {resp.text[:300]}")
        results = []
        for res in resp.json()["results"][:-1]:
            if res.get("type") == "error":
                err = res.get("error", {})
                message = err.get("message", "Turso error")
                code = str(err.get("code", ""))
                if "constraint failed" in message.lower() or "CONSTRAINT" in code.upper():
                    raise IntegrityError(message)
                raise RuntimeError(f"{code} {message}".strip())
            results.append(res["response"]["result"])
        return results

    def _one(self, sql, params=()):
        return self._pipeline([(sql, params)])[0]

    def query(self, sql, params=()):
        result = self._one(sql, params)
        names = [c["name"] for c in result.get("cols", [])]
        return [dict(zip(names, (_val(c) for c in row))) for row in result.get("rows", [])]

    def execute(self, sql, params=()):
        self._one(sql, params)

    def insert(self, sql, params=()):
        result = self._one(sql, params)
        rowid = result.get("last_insert_rowid")
        return int(rowid) if rowid is not None else None

    def init_schema(self):
        self._pipeline([(stmt, ()) for stmt in SCHEMA])


def _migrate(db):
    """Adds columns introduced after the first release to existing databases."""
    try:
        db.query("SELECT section FROM submissions LIMIT 1")
    except Exception:
        db.execute("ALTER TABLE submissions ADD COLUMN section TEXT NOT NULL DEFAULT ''")
    try:
        db.query("SELECT student_name FROM submissions LIMIT 1")
    except Exception:
        db.execute("ALTER TABLE submissions ADD COLUMN student_name TEXT NOT NULL DEFAULT ''")
    try:
        db.query("SELECT level FROM evaluations LIMIT 1")
    except Exception:
        db.execute("ALTER TABLE evaluations ADD COLUMN level TEXT NOT NULL DEFAULT ''")


def ensure_schema(db):
    """Creates missing tables and adds newer columns. Safe to run many times."""
    db.init_schema()
    _migrate(db)


def make_db(url=None, token=None, local_path="dbes_tpas_local.db"):
    if url and token:
        db = TursoDB(url, token)
    else:
        db = SqliteDB(local_path)
    db.init_schema()
    _migrate(db)
    return db


# ------------------------------------------------- Streamlit integration ----
def _secret(name):
    try:
        import streamlit as st
        value = st.secrets.get(name)
        if value:
            return str(value)
    except Exception:  # no secrets file, or not running under Streamlit
        pass
    return os.environ.get(name)


def get_secret(name, default=None):
    return _secret(name) or default


def get_db():
    """Shared database object (created once per Streamlit server process)."""
    import streamlit as st

    @st.cache_resource(show_spinner="Connecting to the database...")
    def _connect():
        return make_db(_secret("TURSO_DATABASE_URL"), _secret("TURSO_AUTH_TOKEN"))

    return _connect()