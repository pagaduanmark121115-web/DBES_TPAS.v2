"""Data access for DBES TPAS Form 6 (no Streamlit code)."""
from __future__ import annotations

import json
import random
import re
import secrets
import time
from datetime import date, datetime

import db as dbmod
import form6
import security

OTP_TTL = 600          # a code is valid for 10 minutes
OTP_MAX_ATTEMPTS = 5   # wrong guesses allowed per code
OTP_MAX_SENDS = 3      # codes per student per teacher ...
OTP_WINDOW = 900       # ... within 15 minutes


class AlreadySubmitted(Exception):
    pass


class RateLimited(Exception):
    pass


class EvaluationClosed(Exception):
    pass


# -------------------------------------------------------------- settings ----
def get_setting(db, key, default=""):
    rows = db.query("SELECT value FROM settings WHERE key=?", (key,))
    return rows[0]["value"] if rows else default


def set_setting(db, key, value):
    db.execute(
        "INSERT INTO settings (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, value),
    )


def verification_required(db):
    """True = students must verify their email with a code.
    False (the default) = students only type their email address."""
    return get_setting(db, "require_verification", "0") == "1"


def set_verification_required(db, required):
    set_setting(db, "require_verification", "1" if required else "0")


def get_pepper(db):
    """Secret used to hash emails; created once and then kept forever.
    (Changing it would let students rate again, so never delete it.)"""
    value = get_setting(db, "voter_pepper", "")
    if not value:
        db.execute("INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                   ("voter_pepper", secrets.token_hex(32)))
        value = get_setting(db, "voter_pepper", "")
    return value


# ---------------------------------------------------------------- admins ----
def admin_count(db):
    return db.query("SELECT COUNT(*) AS n FROM admins")[0]["n"]


def create_admin(db, username, password_hash):
    db.execute(
        "INSERT INTO admins (username, password_hash, created_at) VALUES (?, ?, ?)",
        (username, password_hash, datetime.now().isoformat(timespec="seconds")),
    )


def get_admin(db, username):
    rows = db.query("SELECT * FROM admins WHERE username=?", (username,))
    return rows[0] if rows else None


def set_admin_password(db, username, password_hash):
    db.execute("UPDATE admins SET password_hash=? WHERE username=?",
               (password_hash, username))


# ----------------------------------------------------------- evaluations ----
def _check_level(level):
    if level and level not in form6.LEVELS:
        raise ValueError("Please choose Junior High School, Senior High School "
                         "or College.")


def create_evaluation(db, teacher_name, school, subjects, sections, sy, level=""):
    teacher_name = " ".join(teacher_name.split())
    subjects = " ".join(subjects.split())
    sy = sy.strip()
    if not teacher_name or not subjects or not sy:
        raise ValueError("Teacher name, subject and school year are required.")
    _check_level(level)
    dupes = db.query(
        "SELECT id FROM evaluations WHERE lower(teacher_name)=lower(?) "
        "AND lower(subjects)=lower(?) AND school=? AND sy=? AND level=?",
        (teacher_name, subjects, school, sy, level))
    if dupes:
        raise ValueError("This teacher already has an evaluation link for that "
                         "subject, school and school year.")
    token = secrets.token_urlsafe(8)
    eid = db.insert(
        "INSERT INTO evaluations (token, teacher_name, school, subjects, sections, "
        "sy, level, is_open, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)",
        (token, teacher_name, school, subjects.strip(), sections.strip(), sy, level,
         datetime.now().isoformat(timespec="seconds")),
    )
    return eid, token


def update_evaluation(db, evaluation_id, teacher_name, school, subjects, sections, sy,
                      level=None):
    """level=None keeps the current level."""
    teacher_name = " ".join(teacher_name.split())
    subjects = " ".join(subjects.split())
    sy = sy.strip()
    if not teacher_name or not subjects or not sy:
        raise ValueError("Teacher name, subject and school year are required.")
    if level is None:
        level = db.query("SELECT level FROM evaluations WHERE id=?",
                         (evaluation_id,))[0]["level"]
    _check_level(level)
    dupes = db.query(
        "SELECT id FROM evaluations WHERE lower(teacher_name)=lower(?) "
        "AND lower(subjects)=lower(?) AND school=? AND sy=? AND level=? AND id<>?",
        (teacher_name, subjects, school, sy, level, evaluation_id))
    if dupes:
        raise ValueError("Another evaluation already exists for that teacher, "
                         "subject, school and school year.")
    db.execute(
        "UPDATE evaluations SET teacher_name=?, school=?, subjects=?, sections=?, "
        "sy=?, level=? WHERE id=?",
        (teacher_name, school, subjects.strip(), sections.strip(), sy, level,
         evaluation_id),
    )


def list_evaluations(db):
    return db.query(
        "SELECT e.*, (SELECT COUNT(*) FROM responses r WHERE r.evaluation_id=e.id) "
        "AS response_count FROM evaluations e "
        "ORDER BY e.sy DESC, e.level, e.school, e.teacher_name, e.subjects")


def section_options(ev):
    """The sections the administrator listed for this teacher (comma separated)."""
    seen, options = set(), []
    for part in re.split(r"[,;\n]", ev.get("sections") or ""):
        part = " ".join(part.split())
        if part and part.lower() not in seen:
            seen.add(part.lower())
            options.append(part)
    return options


def get_evaluation_by_token(db, token):
    rows = db.query("SELECT * FROM evaluations WHERE token=?", (token,))
    return rows[0] if rows else None


def set_open(db, evaluation_id, is_open):
    db.execute("UPDATE evaluations SET is_open=? WHERE id=?",
               (1 if is_open else 0, evaluation_id))


def delete_evaluation(db, evaluation_id):
    for table in ("responses", "submissions", "otps"):
        db.execute(f"DELETE FROM {table} WHERE evaluation_id=?", (evaluation_id,))
    db.execute("DELETE FROM evaluations WHERE id=?", (evaluation_id,))


# ----------------------------------------------------- email verification ----
def has_submitted(db, evaluation_id, voter):
    rows = db.query("SELECT 1 AS x FROM submissions WHERE evaluation_id=? "
                    "AND voter_hash=?", (evaluation_id, voter))
    return bool(rows)


def create_otp(db, evaluation_id, voter, code, pepper, now=None):
    now = int(now if now is not None else time.time())
    recent = db.query(
        "SELECT COUNT(*) AS n FROM otps WHERE evaluation_id=? AND voter_hash=? "
        "AND created_at>=?", (evaluation_id, voter, now - OTP_WINDOW))[0]["n"]
    if recent >= OTP_MAX_SENDS:
        raise RateLimited()
    db.execute("DELETE FROM otps WHERE expires_at<?", (now - 86400,))  # housekeeping
    db.execute(
        "INSERT INTO otps (evaluation_id, voter_hash, code_hash, expires_at, "
        "attempts, created_at) VALUES (?, ?, ?, ?, 0, ?)",
        (evaluation_id, voter, security.code_hash(pepper, voter, code),
         now + OTP_TTL, now),
    )


def verify_otp(db, evaluation_id, voter, code, pepper, now=None):
    """Returns 'ok', 'bad', 'expired' or 'locked'."""
    now = int(now if now is not None else time.time())
    rows = db.query(
        "SELECT id, code_hash, expires_at, attempts FROM otps WHERE "
        "evaluation_id=? AND voter_hash=? ORDER BY id DESC LIMIT 1",
        (evaluation_id, voter))
    if not rows or rows[0]["expires_at"] < now:
        return "expired"
    row = rows[0]
    if row["attempts"] >= OTP_MAX_ATTEMPTS:
        return "locked"
    db.execute("UPDATE otps SET attempts=attempts+1 WHERE id=?", (row["id"],))
    expected = security.code_hash(pepper, voter, (code or "").strip())
    if secrets.compare_digest(row["code_hash"], expected):
        db.execute("DELETE FROM otps WHERE evaluation_id=? AND voter_hash=?",
                   (evaluation_id, voter))
        return "ok"
    return "bad"


# ------------------------------------------------------------- responses ----
def submit_response(db, evaluation_id, voter, scores, comment_strategy="",
                    comment_classroom="", section="", student_name=""):
    """Record one student's Form 6. The submission marker (who, with the name
    used for clearance) and the answers (what) are stored in separate,
    unlinked rows: the name is never stored with the ratings or comments."""
    if not form6.valid_scores(scores):
        raise ValueError("All 28 items must be rated from 1 to 5.")
    ev = db.query("SELECT is_open, sections FROM evaluations WHERE id=?",
                  (evaluation_id,))
    if not ev or not ev[0]["is_open"]:
        raise EvaluationClosed()
    options = section_options(ev[0])
    section = " ".join((section or "").split())
    if options and section not in options:
        raise ValueError("Please choose your section.")
    if not options:
        section = ""
    student_name = " ".join((student_name or "").split())
    today = date.today().isoformat()
    try:
        sub_id = db.insert(
            "INSERT INTO submissions (evaluation_id, voter_hash, submitted_on, "
            "section, student_name) VALUES (?, ?, ?, ?, ?)",
            (evaluation_id, voter, today, section, student_name))
    except dbmod.IntegrityError as exc:
        raise AlreadySubmitted() from exc
    try:
        db.insert(
            "INSERT INTO responses (evaluation_id, submitted_on, scores, "
            "comment_strategy, comment_classroom) VALUES (?, ?, ?, ?, ?)",
            (evaluation_id, today, json.dumps(list(scores)),
             (comment_strategy or "").strip(), (comment_classroom or "").strip()))
    except Exception:
        db.execute("DELETE FROM submissions WHERE id=?", (sub_id,))  # let them retry
        raise


def section_counts(db, ev):
    """[(section, number of students who rated)] for the administrator only.
    Comes from the 'who rated' markers, which are not linked to the answers."""
    rows = db.query("SELECT section, COUNT(*) AS n FROM submissions "
                    "WHERE evaluation_id=? GROUP BY section", (ev["id"],))
    counts = {r["section"]: r["n"] for r in rows}
    result = [(opt, counts.pop(opt, 0)) for opt in section_options(ev)]
    for name, n in counts.items():  # old sections or answers without a section
        result.append((name or "(not recorded)", n))
    return result


def _parse(row):
    row = dict(row)
    row["scores"] = json.loads(row["scores"])
    return row


def _shuffled(rows, seed):
    """Fixed shuffle per evaluation, so the order of the comments cannot be
    matched with the order in which students submitted (and signed in)."""
    rows = list(rows)
    random.Random(f"dbes-tpas-{seed}").shuffle(rows)
    return rows


def fetch_responses(db, evaluation_id):
    rows = db.query("SELECT * FROM responses WHERE evaluation_id=? ORDER BY id",
                    (evaluation_id,))
    return _shuffled((_parse(r) for r in rows), evaluation_id)


def fetch_all_responses(db):
    """{evaluation_id: [responses]} for the all-teachers summary."""
    grouped = {}
    for row in db.query("SELECT * FROM responses ORDER BY id"):
        grouped.setdefault(row["evaluation_id"], []).append(_parse(row))
    return {eid: _shuffled(rows, eid) for eid, rows in grouped.items()}


def clearance_list(db, evaluation_id):
    """[(student name, section)] of students who completed this evaluation,
    in alphabetical order (never in submission order)."""
    rows = db.query("SELECT student_name, section FROM submissions "
                    "WHERE evaluation_id=? ORDER BY lower(student_name), section",
                    (evaluation_id,))
    return [(r["student_name"] or "(no name recorded)", r["section"]) for r in rows]


def find_student(db, text):
    """Which evaluations has a student (searched by part of the name) completed?"""
    text = " ".join((text or "").split()).lower()
    if len(text) < 2:
        return []
    like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    return db.query(
        "SELECT s.student_name, s.section, e.teacher_name, e.subjects, e.level, "
        "e.school, e.sy FROM submissions s JOIN evaluations e "
        "ON e.id=s.evaluation_id WHERE lower(s.student_name) LIKE ? ESCAPE '\\' "
        "ORDER BY lower(s.student_name), e.sy, e.level, e.teacher_name", (like,))