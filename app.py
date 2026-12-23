"""
============================================================
 Mr. Golisoda Training Portal — Python (Flask) Backend
============================================================
 Self-contained LMS backend. Uses:
   - Flask     -> web server / backend
   - SQLite    -> database (single file: golisoda.db)
   - Werkzeug  -> secure password hashing

 DELIVERY 1 UPGRADE (admin dashboard + employee management)
   - Dashboard stats (totals, completion rate, avg score)
   - Full employee list (name, emp_id, designation, phone, role, status)
   - Edit employee / change role / delete employee
   - Admin-driven password reset (temporary password)
   - Bulk add employees via CSV
   All EXISTING routes (signup, login, approve, scores) are unchanged.

 DEFAULT ADMIN LOGIN (change after first login)
   Employee ID:  ADMIN
   Password:     Golisoda@2026
============================================================
"""

import os
import io
import csv
import re
from datetime import datetime
from urllib.parse import urlparse, unquote
from flask import (Flask, request, session, redirect, url_for,
                   render_template, jsonify, g, send_from_directory)
from werkzeug.security import generate_password_hash, check_password_hash

import psycopg2
import psycopg2.extras
import psycopg2.pool

# ---------------------------------------------------------------
#  Basic setup
# ---------------------------------------------------------------
app = Flask(__name__)
# Strong random secret key (set for production). Keep this private.
app.secret_key = os.environ.get("SECRET_KEY", "9fe42eef27a6bfbbd6764513ed4d5b10ec0e2b4e803984c917b3d89cd8960016")

# Print-ready full L&D report (user saves as PDF from the browser print dialog).
_FULL_REPORT_HTML = """<!doctype html><html><head><meta charset="utf-8">
<title>SAFC L&D Full Report</title>
<style>
 *{box-sizing:border-box} body{font-family:Arial,Helvetica,sans-serif;color:#1a2430;margin:0;padding:24px;font-size:12px}
 h1{font-size:20px;margin:0 0 2px;color:#12284B} .sub{color:#667;margin:0 0 16px;font-size:12px}
 h2{font-size:14px;margin:22px 0 8px;color:#12284B;border-bottom:2px solid #12284B;padding-bottom:3px}
 table{width:100%;border-collapse:collapse;margin-bottom:10px} th,td{border:1px solid #cdd7e1;padding:5px 7px;text-align:left}
 th{background:#12284B;color:#fff;font-size:11px} td{font-size:11px}
 tr:nth-child(even) td{background:#f6f9fc}
 .sumgrid{display:grid;grid-template-columns:repeat(4,1fr);gap:8px;margin-bottom:8px}
 .scard{border:1px solid #cdd7e1;border-radius:8px;padding:8px 10px} .scard .n{font-size:18px;font-weight:800;color:#12284B}
 .scard .l{font-size:10px;color:#667;text-transform:uppercase;letter-spacing:.3px}
 .pass{color:#0a7d4f;font-weight:700} .fail{color:#c0392b;font-weight:700}
 .btnbar{margin-bottom:14px} .btnbar button{background:#12284B;color:#fff;border:none;border-radius:8px;padding:8px 16px;font-size:13px;cursor:pointer}
 @media print{.btnbar{display:none} body{padding:0}}
</style></head><body>
<div class="btnbar"><button onclick="window.print()">🖨 Save as PDF / Print</button></div>
<h1>Mr. Golisoda — L&D Full Report</h1>
<p class="sub">South Asian Foods Corporation · generated {{ now }}</p>

<h2>Summary</h2>
<div class="sumgrid">
 <div class="scard"><div class="n">{{ cc.learners }}</div><div class="l">Active learners</div></div>
 <div class="scard"><div class="n">{{ cc.live_modules }}</div><div class="l">Live modules</div></div>
 <div class="scard"><div class="n">{{ cc.module_completion_pct }}%</div><div class="l">Module completion</div></div>
 <div class="scard"><div class="n">{{ cc.assess_attempts }}</div><div class="l">Assessment attempts</div></div>
 <div class="scard"><div class="n">{{ cc.pass_rate }}%</div><div class="l">Pass rate</div></div>
 <div class="scard"><div class="n">{{ cc.avg_assessment }}%</div><div class="l">Avg score</div></div>
 <div class="scard"><div class="n">{{ cc.passed_learners }}</div><div class="l">Learners passed</div></div>
 <div class="scard"><div class="n">{{ cc.cert_total }}</div><div class="l">Certificates</div></div>
 <div class="scard"><div class="n">{{ cc.ojt_active }}</div><div class="l">OJT active</div></div>
 <div class="scard"><div class="n">{{ cc.confirmed_deliveries }}</div><div class="l">Confirmed deliveries</div></div>
 <div class="scard"><div class="n">{{ cc.active_trainers }}</div><div class="l">Active trainers</div></div>
 <div class="scard"><div class="n">{{ cc.avg_trainer_rating or '—' }}</div><div class="l">Avg rating</div></div>
</div>

<h2>Trainer KPI</h2>
<table><thead><tr><th>Trainer</th><th>KPI</th><th>Learners</th><th>Pass %</th><th>Avg %</th><th>1st-att %</th><th>Rating</th><th>Modules %</th><th>OJT %</th></tr></thead><tbody>
{% for t in ds.trainers %}<tr><td>{{ t.trainer }}</td><td><b>{{ t.kpi_score if t.kpi_score is not none else '—' }}</b></td><td>{{ t.learners }}</td><td>{{ t.pass_rate if t.pass_rate is not none else '—' }}</td><td>{{ t.avg_score if t.avg_score is not none else '—' }}</td><td>{{ t.first_attempt_rate if t.first_attempt_rate is not none else '—' }}</td><td>{{ '%.1f'|format(t.trainer_rating) if t.trainer_rating else '—' }}</td><td>{{ t.module_pct if t.module_pct is not none else '—' }}</td><td>{{ t.ojt_pct if t.ojt_pct is not none else '—' }}</td></tr>{% endfor %}
</tbody></table>

<h2>Employee training records ({{ ds.employees|length }})</h2>
<table><thead><tr><th>Name</th><th>Designation</th><th>Modules</th><th>Taken</th><th>Passed</th><th>Avg %</th><th>OJT</th><th>Certs</th><th>Trained by</th></tr></thead><tbody>
{% for e in ds.employees %}<tr><td>{{ e.name }}<br><span style="color:#8a97a1;font-size:10px">{{ e.emp_id }}</span></td><td>{{ e.designation }}</td><td>{{ e.modules_done }}</td><td>{{ e.assess_attempts }}</td><td>{{ e.assess_passes }}</td><td>{{ e.avg_score if e.avg_score is not none else '—' }}</td><td>{{ e.ojt_status }}</td><td>{{ e.certificates }}</td><td style="font-size:10px">Ind: {{ e.induction_by }}<br>Trn: {{ e.training_by }}</td></tr>{% endfor %}
</tbody></table>

<h2>Assessment detail ({{ ds.assessments|length }})</h2>
<table><thead><tr><th>Date</th><th>Name</th><th>Assessment</th><th>Score</th><th>%</th><th>Result</th></tr></thead><tbody>
{% for a in ds.assessments %}<tr><td>{{ (a.taken_at or '')[:10] }}</td><td>{{ a.name }}</td><td>{{ a.title }}</td><td>{{ a.score }}/{{ a.total }}</td><td>{{ a.percent }}</td><td class="{{ 'pass' if a.passed else 'fail' }}">{{ 'Pass' if a.passed else 'Fail' }}</td></tr>{% endfor %}
</tbody></table>
</body></html>"""

# Make login sessions survive reliably behind the Render proxy and across
# short idle periods (free-plan sleep). Without these, the session cookie can
# be dropped between loading a page and submitting a form, causing spurious
# "Not authorised" errors on POSTs.
from datetime import timedelta
app.config.update(
    PERMANENT_SESSION_LIFETIME=timedelta(days=7),
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SECURE=True,   # site is served over HTTPS on Render
)

# ---------------------------------------------------------------
#  DATABASE: Supabase (PostgreSQL)
#  The connection string can be provided via the DATABASE_URL env var
#  (recommended on Render). If not set, the fallback below is used.
#  NOTE: the password contains an '@', which is handled safely because
#  we parse the parts explicitly rather than relying on URL parsing.
# ---------------------------------------------------------------
DATABASE_URL = os.environ.get("DATABASE_URL", "").strip()

# Fallback connection details (used if DATABASE_URL is not set).
# Password has an '@' in it — kept as a literal here, not URL-encoded.
_PG = {
    "host": os.environ.get("PGHOST", "aws-1-ap-south-1.pooler.supabase.com"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "postgres"),
    "user": os.environ.get("PGUSER", "postgres.mpcsvagagbhimjloumgx"),
    "password": os.environ.get("PGPASSWORD", "mrgolisoda@123"),
}


def _pg_params():
    """Return connection kwargs for psycopg2, from DATABASE_URL if given,
    otherwise from the _PG dict. Handles passwords containing '@'."""
    if DATABASE_URL:
        # Parse carefully. If the URL has an '@' in the password, urlparse
        # can misread it, so we split on the LAST '@' before the host.
        raw = DATABASE_URL
        if raw.startswith("postgresql://") or raw.startswith("postgres://"):
            raw = raw.split("://", 1)[1]
        # raw is now like  user:pass@host:port/dbname  (pass may contain @)
        creds, _, hostpart = raw.rpartition("@")
        user, _, password = creds.partition(":")
        hostport, _, dbname = hostpart.partition("/")
        host, _, port = hostport.partition(":")
        return {
            "host": host,
            "port": int(port or "6543"),
            "dbname": dbname or "postgres",
            "user": unquote(user),
            "password": unquote(password),
        }
    return dict(_PG)


DEFAULT_ADMIN_ID = "ADMIN"
DEFAULT_ADMIN_PW = "Golisoda@2026"

# Roles allowed in the system
VALID_ROLES = ("staff", "instructor", "admin")

# ---------------------------------------------------------------
#  Supabase Storage (for direct file uploads)
#  Files (PDF, Word, PPT, images) are uploaded to a public bucket
#  and the portal stores the resulting public URL as the module link.
# ---------------------------------------------------------------
SUPABASE_URL = os.environ.get("SUPABASE_URL", "https://mpcsvagagbhimjloumgx.supabase.co").rstrip("/")
SUPABASE_BUCKET = os.environ.get("SUPABASE_BUCKET", "training-files")
# Secret key used server-side to upload files. Set via env var on Render only.
# Reads SUPABASE_SERVICE_KEY first (Render env var), then SUPABASE_SECRET.
# No hardcoded fallback — a secret key must never live in source control.
SUPABASE_SECRET = (os.environ.get("SUPABASE_SERVICE_KEY", "").strip()
                   or os.environ.get("SUPABASE_SECRET", "").strip())

# File types allowed for direct upload (everything the user asked for)
ALLOWED_UPLOAD_EXT = {
    ".pdf", ".doc", ".docx", ".ppt", ".pptx", ".xls", ".xlsx",
    ".png", ".jpg", ".jpeg", ".gif", ".webp", ".txt"
}
MAX_UPLOAD_MB = 45  # keep under the bucket's 50MB limit


# ---------------------------------------------------------------
#  SQLite-compatibility layer over PostgreSQL
#  The rest of this app was written for sqlite3 (using "?" placeholders
#  and db.execute(...).fetchone()). These wrappers let all that code keep
#  working unchanged on Postgres:
#    - convert "?" placeholders to "%s"
#    - make execute() return a cursor with fetchone/fetchall
#    - rows behave like dicts AND tuples (like sqlite3.Row)
# ---------------------------------------------------------------
def _q(sql):
    """Convert sqlite-style '?' placeholders to psycopg2 '%s'.
    Leaves already-'%s' strings alone and ignores '?' inside quotes."""
    out, in_s, in_d = [], False, False
    for ch in sql:
        if ch == "'" and not in_d:
            in_s = not in_s
        elif ch == '"' and not in_s:
            in_d = not in_d
        if ch == "?" and not in_s and not in_d:
            out.append("%s")
        else:
            out.append(ch)
    return "".join(out)


class _Cur:
    """Wraps a psycopg2 cursor to mimic sqlite3's execute().fetchone() usage."""
    def __init__(self, cur):
        self._c = cur

    def fetchone(self):
        return self._c.fetchone()

    def fetchall(self):
        return self._c.fetchall()

    @property
    def lastrowid(self):
        # emulate sqlite's lastrowid via RETURNING id when available
        try:
            row = self._c.fetchone()
            if row is not None:
                return row["id"] if "id" in row.keys() else row[0]
        except Exception:
            pass
        return None


class _Conn:
    """Wraps a psycopg2 connection to mimic the sqlite3 connection API
    used across this app (db.execute(...), db.commit())."""
    def __init__(self, conn):
        self._conn = conn

    def execute(self, sql, params=()):
        cur = self._conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(_q(sql), params)
        return _Cur(cur)

    def executescript(self, sql):
        cur = self._conn.cursor()
        cur.execute(sql)
        cur.close()

    def commit(self):
        self._conn.commit()

    def rollback(self):
        self._conn.rollback()

    def close(self):
        self._conn.close()

    @property
    def raw(self):
        return self._conn


_POOL = None

def _get_pool():
    """A small pool of reusable database connections. Opening a fresh
    connection to Supabase on every request is slow; a pool keeps a few
    open and hands them out, which makes every page noticeably faster."""
    global _POOL
    if _POOL is None:
        _POOL = psycopg2.pool.ThreadedConnectionPool(
            minconn=1, maxconn=8, connect_timeout=15, **_pg_params()
        )
    return _POOL


def get_db():
    """Borrow a database connection for this request from the pool."""
    if "db" not in g:
        try:
            conn = _get_pool().getconn()
        except Exception:
            # if the pool is exhausted or broke, fall back to a direct
            # connection so the request still works
            conn = psycopg2.connect(connect_timeout=15, **_pg_params())
            g._db_direct = True
        conn.autocommit = False
        g.db = _Conn(conn)
        g._raw_conn = conn
    return g.db


@app.teardown_appcontext
def close_db(exception):
    db = g.pop("db", None)
    raw = g.pop("_raw_conn", None)
    direct = g.pop("_db_direct", False)
    if db is None:
        return
    try:
        # roll back anything uncommitted so a returned connection is clean
        if exception is not None:
            try: raw.rollback()
            except Exception: pass
        if direct:
            db.close()
        else:
            # return the connection to the pool for reuse (don't close it)
            _get_pool().putconn(raw)
    except Exception:
        try: db.close()
        except Exception: pass


import traceback as _traceback


def _log_system_error(exc, path=None, method=None):
    """Record a backend exception to system_errors on a FRESH connection (the
    request's own db may be mid-rollback). Best-effort — never raises."""
    try:
        tb = _traceback.extract_tb(exc.__traceback__)
        where_at = ""
        if tb:
            last = tb[-1]
            where_at = (str(last.filename).split("/")[-1] + ":" + str(last.lineno) + " in " + str(last.name))
        err = (type(exc).__name__ + ": " + str(exc))[:800]
        try:
            emp = (current_user() or {}).get("emp_id") if callable(globals().get("current_user")) else None
        except Exception:
            emp = None
        conn = psycopg2.connect(connect_timeout=10, **_pg_params())
        conn.autocommit = True
        cur = conn.cursor()
        cur.execute(
            "INSERT INTO system_errors (path, method, error, where_at, emp_id, created_at) "
            "VALUES (%s,%s,%s,%s,%s,%s)",
            (path or "", method or "", err, where_at, emp, datetime.utcnow().isoformat()))
        cur.close(); conn.close()
    except Exception:
        pass


@app.errorhandler(Exception)
def _handle_any_error(exc):
    # Let Flask's normal HTTP errors (404, 403, redirects…) pass through unlogged.
    from werkzeug.exceptions import HTTPException
    if isinstance(exc, HTTPException):
        return exc
    # a real unhandled backend error — log it, then return a clean 500
    try:
        _log_system_error(exc, path=request.path, method=request.method)
    except Exception:
        pass
    # JSON for API calls, plain text otherwise
    if request.path.startswith("/api/"):
        return jsonify(ok=False, msg="Something went wrong on our side. The team has been notified."), 500
    return ("Something went wrong. Please try again.", 500)


_db_ready = False
@app.before_request
def _ensure_db():
    global _db_ready
    if not _db_ready:
        init_db()
        _db_ready = True


def _column_exists(db, table, column):
    row = db.execute(
        "SELECT 1 FROM information_schema.columns WHERE table_name=? AND column_name=?",
        (table, column)
    ).fetchone()
    return row is not None


def init_db():
    """Create tables and the default admin if they do not exist (PostgreSQL).
    Safe to run every startup — uses CREATE TABLE IF NOT EXISTS."""
    conn = psycopg2.connect(connect_timeout=15, **_pg_params())
    conn.autocommit = True
    db = _Conn(conn)

    db.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id            SERIAL PRIMARY KEY,
            emp_id        TEXT UNIQUE NOT NULL,
            name          TEXT NOT NULL,
            phone         TEXT,
            designation   TEXT,
            password_hash TEXT NOT NULL,
            status        TEXT NOT NULL DEFAULT 'pending',
            role          TEXT NOT NULL DEFAULT 'staff',
            created_at    TEXT,
            must_reset    INTEGER NOT NULL DEFAULT 0,
            last_login    TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS scores (
            id         SERIAL PRIMARY KEY,
            emp_id     TEXT NOT NULL,
            module_id  TEXT NOT NULL,
            set_no     INTEGER NOT NULL,
            score      INTEGER NOT NULL,
            total      INTEGER NOT NULL,
            percent    INTEGER NOT NULL,
            passed     INTEGER NOT NULL,
            taken_at   TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS assessments (
            id            SERIAL PRIMARY KEY,
            title         TEXT NOT NULL,
            description   TEXT,
            roles         TEXT NOT NULL DEFAULT 'all',
            num_questions INTEGER NOT NULL DEFAULT 10,
            pass_percent  INTEGER NOT NULL DEFAULT 90,
            time_limit    INTEGER NOT NULL DEFAULT 0,
            active        INTEGER NOT NULL DEFAULT 1,
            status        TEXT NOT NULL DEFAULT 'live',
            created_by    TEXT,
            created_at    TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS questions (
            id            SERIAL PRIMARY KEY,
            assessment_id INTEGER NOT NULL,
            question      TEXT NOT NULL,
            opt_a         TEXT NOT NULL,
            opt_b         TEXT NOT NULL,
            opt_c         TEXT,
            opt_d         TEXT,
            correct       TEXT NOT NULL,
            category      TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS assessment_results (
            id            SERIAL PRIMARY KEY,
            assessment_id INTEGER NOT NULL,
            emp_id        TEXT NOT NULL,
            score         INTEGER NOT NULL,
            total         INTEGER NOT NULL,
            percent       INTEGER NOT NULL,
            passed        INTEGER NOT NULL,
            taken_at      TEXT,
            time_taken    INTEGER DEFAULT 0
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS answer_details (
            id            SERIAL PRIMARY KEY,
            result_id     INTEGER NOT NULL,
            assessment_id INTEGER NOT NULL,
            emp_id        TEXT NOT NULL,
            question_id   INTEGER,
            question_text TEXT,
            chosen        TEXT,
            correct       TEXT,
            is_correct    INTEGER NOT NULL DEFAULT 0,
            category      TEXT,
            taken_at      TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS content_modules (
            id           SERIAL PRIMARY KEY,
            kind         TEXT NOT NULL DEFAULT 'induction',
            title        TEXT NOT NULL,
            description  TEXT,
            link         TEXT NOT NULL,
            file_type    TEXT,
            min_minutes  INTEGER NOT NULL DEFAULT 0,
            roles        TEXT NOT NULL DEFAULT 'all',
            sort_order   INTEGER NOT NULL DEFAULT 0,
            status       TEXT NOT NULL DEFAULT 'live',
            created_by   TEXT,
            created_at   TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS videos (
            id           SERIAL PRIMARY KEY,
            title        TEXT NOT NULL,
            description  TEXT,
            link         TEXT NOT NULL,
            roles        TEXT NOT NULL DEFAULT 'all',
            sort_order   INTEGER NOT NULL DEFAULT 0,
            status       TEXT NOT NULL DEFAULT 'live',
            created_by   TEXT,
            created_at   TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS module_completions (
            id          SERIAL PRIMARY KEY,
            module_id   INTEGER NOT NULL,
            emp_id      TEXT NOT NULL,
            completed_at TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS video_completions (
            id          SERIAL PRIMARY KEY,
            video_id    INTEGER NOT NULL,
            emp_id      TEXT NOT NULL,
            completed_at TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS certificate_tracks (
            id            SERIAL PRIMARY KEY,
            cert_name     TEXT NOT NULL,
            kind          TEXT NOT NULL DEFAULT 'training',
            roles         TEXT NOT NULL DEFAULT 'all',
            require_modules INTEGER NOT NULL DEFAULT 1,
            require_assessment_id INTEGER,
            retake_assessment_id INTEGER,
            valid_months  INTEGER,
            status        TEXT NOT NULL DEFAULT 'live',
            created_by    TEXT,
            created_at    TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS issued_certificates (
            id          SERIAL PRIMARY KEY,
            track_id    INTEGER NOT NULL,
            emp_id      TEXT NOT NULL,
            cert_name   TEXT NOT NULL,
            issued_at   TEXT
        )
    """)

    # --- Safe migration for older tables (add columns if missing) ---
    db.execute("""
        CREATE TABLE IF NOT EXISTS designations (
            id         SERIAL PRIMARY KEY,
            name       TEXT UNIQUE NOT NULL,
            sort_order INTEGER DEFAULT 0,
            created_at TEXT
        )
    """)
    db.execute("""
        CREATE TABLE IF NOT EXISTS pending_actions (
            id            SERIAL PRIMARY KEY,
            action_type   TEXT NOT NULL,        -- 'delete' (later: 'edit')
            target_type   TEXT NOT NULL,        -- 'user' | 'assessment' | 'module' | 'video'
            target_id     TEXT NOT NULL,        -- emp_id or numeric id (stored as text)
            target_label  TEXT,                 -- human name shown to admin
            payload       TEXT,                 -- JSON for edits (unused for delete)
            requested_by  TEXT,                 -- instructor emp_id
            requested_by_name TEXT,
            status        TEXT NOT NULL DEFAULT 'pending',  -- pending | approved | rejected
            created_at    TEXT
        )
    """)
    # Activity/audit log — records who did what, to whom, and when. Populated
    # from the moment this feature is live; earlier actions were never recorded.
    db.execute("""
        CREATE TABLE IF NOT EXISTS activity_log (
            id            SERIAL PRIMARY KEY,
            actor_id      TEXT,                 -- emp_id of who did it
            actor_name    TEXT,                 -- their name at the time
            actor_role    TEXT,                 -- admin | instructor
            action        TEXT NOT NULL,        -- short verb, e.g. 'resigned', 'created assessment'
            target_type   TEXT,                 -- user | assessment | module | video | certificate
            target_label  TEXT,                 -- human name of the thing/person affected
            details       TEXT,                 -- optional extra note
            created_at    TEXT
        )
    """)
    # System errors — backend exceptions are logged here so the admin can see
    # issues as they happen (from the moment this is live). A ring of recent
    # errors; old rows can be cleared from the System Health tab.
    db.execute("""
        CREATE TABLE IF NOT EXISTS system_errors (
            id          SERIAL PRIMARY KEY,
            path        TEXT,
            method      TEXT,
            error       TEXT,
            where_at    TEXT,
            emp_id      TEXT,
            seen        INTEGER NOT NULL DEFAULT 0,
            created_at  TEXT
        )
    """)
    # seed the defaults the first time only
    seeded = db.execute("SELECT COUNT(*) c FROM designations").fetchone()["c"]
    if not seeded:
        for i, r in enumerate(["BDE", "BDM", "State Head", "RSM", "NSM", "Corporate", "Back Office"]):
            db.execute(
                "INSERT INTO designations (name, sort_order, created_at) VALUES (?,?,?)",
                (r, i, datetime.utcnow().isoformat())
            )

    if not _column_exists(db, "users", "must_reset"):
        db.execute("ALTER TABLE users ADD COLUMN must_reset INTEGER NOT NULL DEFAULT 0")
    if not _column_exists(db, "users", "added_by"):
        db.execute("ALTER TABLE users ADD COLUMN added_by TEXT")
    if not _column_exists(db, "assessments", "status"):
        db.execute("ALTER TABLE assessments ADD COLUMN status TEXT NOT NULL DEFAULT 'live'")
    if not _column_exists(db, "users", "last_login"):
        db.execute("ALTER TABLE users ADD COLUMN last_login TEXT")
    if not _column_exists(db, "certificate_tracks", "valid_months"):
        db.execute("ALTER TABLE certificate_tracks ADD COLUMN valid_months INTEGER")
    if not _column_exists(db, "certificate_tracks", "retake_assessment_id"):
        db.execute("ALTER TABLE certificate_tracks ADD COLUMN retake_assessment_id INTEGER")
    # add time_taken to assessment_results if an older DB doesn't have it
    if not _column_exists(db, "assessment_results", "time_taken"):
        db.execute("ALTER TABLE assessment_results ADD COLUMN time_taken INTEGER DEFAULT 0")
    # a training assessment can link to the training module it tests, so we can
    # attribute the assessment to that module's trainer
    if not _column_exists(db, "assessments", "linked_module_id"):
        db.execute("ALTER TABLE assessments ADD COLUMN linked_module_id INTEGER")

    # --- Multi-language assessments: per-language question + option text ---
    # Each question can carry Tamil/Telugu/Hindi/Kannada versions alongside the
    # English original. English always stays in `question`/`opt_a..d`; these are
    # extra, optional columns. The correct answer is language-independent (it is
    # the option POSITION), so scoring never changes.
    _lang_cols = []
    for _suf in ("ta", "te", "hi", "kn"):
        _lang_cols.append(f"q_{_suf}")
        for _o in ("a", "b", "c", "d"):
            _lang_cols.append(f"opt_{_o}_{_suf}")
    for _c in _lang_cols:
        if not _column_exists(db, "questions", _c):
            db.execute(f"ALTER TABLE questions ADD COLUMN {_c} TEXT")
    # translation status per question: 'none' | 'draft' | 'approved'
    if not _column_exists(db, "questions", "tr_status"):
        db.execute("ALTER TABLE questions ADD COLUMN tr_status TEXT DEFAULT 'none'")
    # which language a learner took the exam in (reporting)
    if not _column_exists(db, "assessment_results", "exam_lang"):
        db.execute("ALTER TABLE assessment_results ADD COLUMN exam_lang TEXT DEFAULT 'en'")

    # Create default admin if not present
    cur = db.execute("SELECT 1 FROM users WHERE emp_id = ?", (DEFAULT_ADMIN_ID,))
    if cur.fetchone() is None:
        db.execute(
            "INSERT INTO users (emp_id,name,phone,designation,password_hash,status,role,created_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (DEFAULT_ADMIN_ID, "Administrator", "", "Management / Leadership",
             generate_password_hash(DEFAULT_ADMIN_PW), "approved", "admin",
             datetime.utcnow().isoformat())
        )
    conn.close()


# ---------------------------------------------------------------
#  Auth helpers
# ---------------------------------------------------------------
def current_user():
    if "emp_id" not in session:
        return None
    db = get_db()
    return db.execute("SELECT * FROM users WHERE emp_id = ?",
                      (session["emp_id"],)).fetchone()


def log_activity(action, target_type=None, target_label=None, details=None, actor=None):
    """Record an action in the activity log. Best-effort: never let a logging
    failure break the actual operation. `actor` defaults to the current user."""
    try:
        u = actor if actor is not None else current_user()
        db = get_db()
        db.execute(
            "INSERT INTO activity_log (actor_id,actor_name,actor_role,action,"
            "target_type,target_label,details,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (
                (u["emp_id"] if u else None),
                (u["name"] if u else None),
                (u["role"] if u else None),
                action, target_type, target_label, details,
                datetime.utcnow().isoformat(),
            )
        )
        db.commit()
    except Exception:
        pass


def _close_ojt_for_resigned(db, emp_id):
    """When an employee resigns, close any ACTIVE OJT enrollment they have so
    they drop out of OJT follow-up, counts and trainer productivity. Uses a
    distinct status 'resigned' (not 'completed') so the data stays honest.
    Best-effort: never let this break the resignation itself."""
    try:
        db.execute(
            "UPDATE ojt_enrollments SET status='resigned' WHERE emp_id=? AND status='active'",
            (emp_id,)
        )
    except Exception:
        pass


def _reopen_ojt_for_reactivated(db, emp_id):
    """Symmetric to the above: if a resigned employee is reactivated (rejoins),
    reopen the OJT we auto-closed, so their follow-up resumes where it was."""
    try:
        db.execute(
            "UPDATE ojt_enrollments SET status='active' WHERE emp_id=? AND status='resigned'",
            (emp_id,)
        )
    except Exception:
        pass


def _reassign_reports_on_exit(db, emp_id):
    """When a manager leaves (resigns or is removed), re-point everyone who
    reported to them UP the real reporting chain to the next ACTIVE manager.

    Walk-up rule (confirmed with the user):
      - go to the leaving manager's own manager (reports_to);
      - skip anyone who is resigned, removed/deleted, or has no manager set,
        and keep climbing until an 'approved' (active) manager is found;
      - if the chain runs out with no active manager, set reports_to = NULL so
        the System Health 'no manager' check flags them for manual assignment.
    A loop guard (seen-set) stops a self-referential chain (A->B->A) from
    looping forever — it lands on NULL + flag in that case.
    Best-effort: never let this break the resignation/removal itself.
    """
    try:
        def _row(eid):
            if not eid:
                return None
            return db.execute(
                "SELECT emp_id, COALESCE(status,'') AS status, "
                "COALESCE(reports_to,'') AS reports_to FROM users WHERE emp_id=?",
                (eid,)
            ).fetchone()

        leaving = _row(emp_id)
        # climb from the leaving manager's OWN manager upward
        seen = {emp_id}
        new_mgr = None
        cur = (leaving["reports_to"] if leaving else "") or ""
        while cur and cur not in seen:
            seen.add(cur)
            m = _row(cur)
            if m is None:
                break
            if m["status"] == "approved":      # found an active manager
                new_mgr = m["emp_id"]
                break
            cur = m["reports_to"] or ""        # resigned/removed/blank -> keep climbing

        # everyone who currently reports to the leaving person
        reports = db.execute(
            "SELECT emp_id FROM users WHERE reports_to=?", (emp_id,)
        ).fetchall()
        if not reports:
            return
        for r in reports:
            db.execute("UPDATE users SET reports_to=? WHERE emp_id=?",
                       (new_mgr, r["emp_id"]))
        try:
            where = ("moved to " + new_mgr) if new_mgr else "left unassigned (flagged)"
            log_activity("auto-reassigned reports", "user", emp_id,
                         details=f"{len(reports)} report(s) {where} after exit")
        except Exception:
            pass
    except Exception:
        # hierarchy fix is best-effort; a failure here must not block the exit
        pass


def login_required(view):
    from functools import wraps
    @wraps(view)
    def wrapped(*a, **k):
        if current_user() is None:
            return redirect(url_for("login_page"))
        return view(*a, **k)
    return wrapped


def admin_required(view):
    from functools import wraps
    @wraps(view)
    def wrapped(*a, **k):
        u = current_user()
        if u is None or u["role"] != "admin":
            return redirect(url_for("login_page"))
        return view(*a, **k)
    return wrapped


def view_admin_required(view):
    """Allows admin OR instructor. For READ-ONLY admin pages (dashboards,
    reports, progress, viewing lists). Actions that change/delete/approve
    stay on @admin_required so only admins can perform them."""
    from functools import wraps
    @wraps(view)
    def wrapped(*a, **k):
        u = current_user()
        if u is None or u["role"] not in ("admin", "instructor"):
            if request.path.startswith("/api/"):
                return jsonify(ok=False, msg="Not authorised."), 403
            return redirect(url_for("login_page"))
        return view(*a, **k)
    return wrapped


# ---------------------------------------------------------------
#  Pages
# ---------------------------------------------------------------
@app.route("/sw.js")
def service_worker():
    """Serve the service worker from the site root so it can control the
    whole app (scope '/'). Must not be cached, so updates take effect."""
    resp = send_from_directory(app.static_folder, "sw.js")
    resp.headers["Content-Type"] = "application/javascript"
    resp.headers["Service-Worker-Allowed"] = "/"
    resp.headers["Cache-Control"] = "no-cache"
    return resp


@app.route("/manifest.webmanifest")
def web_manifest():
    resp = send_from_directory(app.static_folder, "manifest.webmanifest")
    resp.headers["Content-Type"] = "application/manifest+json"
    return resp


@app.route("/favicon.ico")
def favicon():
    """Browsers auto-request /favicon.ico. We don't ship one, so return
    204 No Content instead of a noisy 404 in the console. If a favicon.ico
    is later added to the static folder, this will serve it instead."""
    try:
        resp = send_from_directory(app.static_folder, "favicon.ico")
        resp.headers["Cache-Control"] = "public, max-age=86400"
        return resp
    except Exception:
        return ("", 204)


@app.route("/")
def login_page():
    u = current_user()
    if u:
        if u["role"] in ("admin", "instructor"):
            return redirect(url_for("admin_page"))
        return redirect(url_for("portal_page"))
    return render_template("login.html")


@app.route("/portal")
@login_required
def portal_page():
    # Instructors and admins manage content in the admin portal. If they land
    # here — e.g. the installed phone app opens /portal as its start URL — send
    # them to the admin side so they get the same view as on desktop.
    u = current_user()
    if u and u["role"] in ("admin", "instructor"):
        return redirect(url_for("admin_page"))
    return render_template("portal.html", user=u,
                           training_done=_training_complete(get_db(), u))


@app.route("/my-training")
@login_required
def my_training_page():
    # The learner training experience (assessments, modules, certificates),
    # reachable by instructors/admins too so they can complete training on the
    # same account. Learners just use /portal; this is the door for staff who
    # normally live in the admin portal.
    u = current_user()
    return render_template("portal.html", user=u,
                           training_done=_training_complete(get_db(), u))


@app.route("/admin")
@view_admin_required
def admin_page():
    return render_template("admin.html", user=current_user())


@app.route("/assessment")
@login_required
def assessment_page():
    return render_template("assessment.html", user=current_user())


# ---------------------------------------------------------------
#  API: signup / login / logout  (UNCHANGED behaviour)
# ---------------------------------------------------------------
@app.route("/api/signup", methods=["POST"])
def api_signup():
    d = request.get_json(force=True)
    name = (d.get("name") or "").strip()
    emp_id = (d.get("emp_id") or "").strip()
    phone = (d.get("phone") or "").strip()
    desg = (d.get("designation") or "").strip()
    pw = d.get("password") or ""

    if not all([name, emp_id, phone, desg, pw]):
        return jsonify(ok=False, msg="Please fill in all fields."), 400
    if len(pw) < 6:
        return jsonify(ok=False, msg="Password must be at least 6 characters."), 400

    db = get_db()
    exists = db.execute("SELECT 1 FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if exists:
        return jsonify(ok=False, msg="This Employee ID is already registered. Try signing in."), 400

    db.execute(
        "INSERT INTO users (emp_id,name,phone,designation,password_hash,status,role,created_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (emp_id, name, phone, desg, generate_password_hash(pw),
         "pending", "staff", datetime.utcnow().isoformat())
    )
    db.commit()
    return jsonify(ok=True, msg="Request submitted! An admin will approve your account shortly.")


@app.route("/api/login", methods=["POST"])
def api_login():
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    pw = d.get("password") or ""
    if not emp_id or not pw:
        return jsonify(ok=False, msg="Enter your Employee ID and password."), 400

    db = get_db()
    u = db.execute("SELECT * FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if u is None or not check_password_hash(u["password_hash"], pw):
        return jsonify(ok=False, msg="Employee ID or password is incorrect."), 401
    if u["status"] == "pending":
        return jsonify(ok=False, msg="Your account is awaiting admin approval."), 403
    if u["status"] == "resigned":
        return jsonify(ok=False, msg="This account is no longer active. Please contact your administrator."), 403

    session.permanent = True
    session["emp_id"] = u["emp_id"]
    # record last login time
    db.execute("UPDATE users SET last_login = ? WHERE emp_id = ?",
               (datetime.utcnow().isoformat(), u["emp_id"]))
    db.commit()
    dest = url_for("admin_page") if u["role"] in ("admin", "instructor") else url_for("portal_page")
    return jsonify(ok=True, redirect=dest)


@app.route("/api/change-password", methods=["POST"])
@login_required
def api_change_password():
    """Any logged-in user can change their own password (needs current password)."""
    u = current_user()
    d = request.get_json(force=True)
    current_pw = d.get("current_password") or ""
    new_pw = d.get("new_password") or ""
    if not current_pw or not new_pw:
        return jsonify(ok=False, msg="Enter your current and new password."), 400
    if not check_password_hash(u["password_hash"], current_pw):
        return jsonify(ok=False, msg="Your current password is incorrect."), 401
    if len(new_pw) < 6:
        return jsonify(ok=False, msg="New password must be at least 6 characters."), 400
    db = get_db()
    db.execute("UPDATE users SET password_hash=?, must_reset=0 WHERE emp_id=?",
               (generate_password_hash(new_pw), u["emp_id"]))
    db.commit()
    return jsonify(ok=True, msg="Password changed successfully.")


@app.route("/api/logout", methods=["POST"])
def api_logout():
    session.clear()
    return jsonify(ok=True)


# ---------------------------------------------------------------
#  API: quiz score saving + progress  (UNCHANGED)
# ---------------------------------------------------------------
@app.route("/api/save-score", methods=["POST"])
@login_required
def api_save_score():
    d = request.get_json(force=True)
    u = current_user()
    score = int(d.get("score", 0))
    total = int(d.get("total", 0))
    percent = round((score / total) * 100) if total else 0
    passed = 1 if percent >= 90 else 0
    db = get_db()
    db.execute(
        "INSERT INTO scores (emp_id,module_id,set_no,score,total,percent,passed,taken_at) "
        "VALUES (?,?,?,?,?,?,?,?)",
        (u["emp_id"], d.get("module_id", ""), int(d.get("set_no", 1)),
         score, total, percent, passed, datetime.utcnow().isoformat())
    )
    db.commit()
    return jsonify(ok=True, percent=percent, passed=bool(passed))


@app.route("/api/my-progress")
@login_required
def api_my_progress():
    u = current_user()
    db = get_db()
    rows = db.execute(
        "SELECT module_id, MAX(percent) AS best, MAX(passed) AS passed "
        "FROM scores WHERE emp_id = ? GROUP BY module_id", (u["emp_id"],)
    ).fetchall()
    return jsonify(ok=True, progress={r["module_id"]: {"best": r["best"], "passed": bool(r["passed"])} for r in rows})


# ---------------------------------------------------------------
#  API: admin approve / reject  (UNCHANGED)
# ---------------------------------------------------------------
@app.route("/api/my-submissions")
@view_admin_required
def api_my_submissions():
    """Read-only history for an instructor: the status (pending/live/declined)
    of content they created, employees they added, and delete requests they
    raised. Admins get an empty set (they use the Approvals tab)."""
    u = current_user()
    db = get_db()
    if u["role"] != "instructor":
        return jsonify(ok=True, items=[])

    me = u["emp_id"]
    items = []

    def status_label(s):
        return {"live": "Approved", "pending": "Pending", "declined": "Declined",
                "needs_changes": "Needs changes"}.get(s, s or "")

    def collect(sql, kind):
        try:
            for r in db.execute(sql, (me,)).fetchall():
                rk = r.keys()
                items.append({
                    "kind": kind, "title": r["title"],
                    "status": status_label(r["status"]),
                    "raw_status": r["status"],
                    "note": (r["review_note"] if "review_note" in rk else "") or "",
                    "created_at": r["created_at"] if "created_at" in rk else ""
                })
        except Exception:
            pass

    # try with review_note (may not exist on older DBs — fall back without it)
    def collect2(table, title_col, kind):
        try:
            collect(f"SELECT {title_col} AS title, status, created_at, review_note FROM {table} WHERE created_by=? ORDER BY id DESC", kind)
        except Exception:
            collect(f"SELECT {title_col} AS title, status, created_at FROM {table} WHERE created_by=? ORDER BY id DESC", kind)

    collect2("content_modules", "title", "Module")
    collect2("videos", "title", "Video")
    collect2("certificate_tracks", "cert_name", "Certificate")
    collect2("assessments", "title", "Assessment")

    # employees this instructor added (pending or already approved)
    try:
        for r in db.execute("SELECT name, status, created_at FROM users WHERE added_by=? ORDER BY created_at DESC", (me,)).fetchall():
            st = "Approved" if r["status"] == "approved" else ("Pending" if r["status"] == "pending" else r["status"])
            items.append({"kind": "Employee", "title": r["name"], "status": st,
                          "raw_status": r["status"], "created_at": r["created_at"]})
    except Exception:
        pass

    # every approval request this instructor raised (delete, resign, edit,
    # activation, question change/edit, ...). Label by the real action type so
    # the instructor sees exactly what each one was and whether it went through.
    try:
        import json as _json2
        kind_label = {
            "delete": "Delete request",
            "resign": "Resignation request",
            "assign_manager": "Reporting change",
            "user_edit": "Employee edit",
            "activate": "Activation request",
            "question_replace": "Question upload",
            "question_edit": "Question edit",
            "edit": "Content edit",
        }
        for r in db.execute(
            "SELECT action_type, target_type, target_label, payload, status, created_at "
            "FROM pending_actions WHERE requested_by=? ORDER BY created_at DESC", (me,)
        ).fetchall():
            at = r["action_type"] or ""
            kind = kind_label.get(at, (at.replace("_", " ").title() if at else "Request"))
            # for a question edit, say add/edit/delete
            if at == "question_edit":
                try:
                    op = (_json2.loads(r["payload"] or "{}")).get("op") or ""
                    if op:
                        kind = "Question " + ({"add": "add", "update": "edit", "delete": "delete"}.get(op, op))
                except Exception:
                    pass
            if at == "delete":
                st = {"approved": "Approved (deleted)", "pending": "Pending", "rejected": "Declined"}.get(r["status"], r["status"])
            else:
                st = {"approved": "Approved", "pending": "Pending", "rejected": "Declined"}.get(r["status"], r["status"])
            items.append({"kind": kind, "title": r["target_label"] or "",
                          "status": st, "raw_status": r["status"], "created_at": r["created_at"]})
    except Exception:
        pass

    return jsonify(ok=True, items=items)


@app.route("/api/admin/edit-diff")
@admin_required
def api_admin_edit_diff():
    """For a pending edit request: return the current (live) values and the
    proposed new values, field by field, so the admin can compare."""
    import json as _json
    rid = request.args.get("id")
    db = get_db()
    act = db.execute("SELECT * FROM pending_actions WHERE id=? AND action_type='edit' AND status='pending'", (rid,)).fetchone()
    if not act:
        return jsonify(ok=False, msg="Edit request not found."), 404
    try:
        proposed = _json.loads(act["payload"] or "{}")
    except Exception:
        proposed = {}

    tt = act["target_type"]
    tid = act["target_id"]
    current = {}
    labels = {}
    if tt == "module":
        row = db.execute("SELECT * FROM content_modules WHERE id=?", (tid,)).fetchone()
        labels = {"title":"Title","description":"Description","link":"Link/URL","kind":"Type",
                  "file_type":"File type","min_minutes":"Min minutes","roles":"Roles","sort_order":"Order"}
        if row:
            r = dict(row)
            current = {k: r.get(k) for k in labels}
    elif tt == "video":
        row = db.execute("SELECT * FROM videos WHERE id=?", (tid,)).fetchone()
        labels = {"title":"Title","description":"Description","link":"Link/URL","roles":"Roles","sort_order":"Order"}
        if row:
            r = dict(row)
            current = {k: r.get(k) for k in labels}
    elif tt == "assessment":
        row = db.execute("SELECT * FROM assessments WHERE id=?", (tid,)).fetchone()
        labels = {"title":"Title","roles":"Roles","num_questions":"No. of questions",
                  "pass_percent":"Pass %","time_limit":"Time limit (min)"}
        if row:
            r = dict(row)
            current = {k: r.get(k) for k in labels}
    elif tt == "cert":
        row = db.execute("SELECT * FROM certificate_tracks WHERE id=?", (tid,)).fetchone()
        labels = {"cert_name":"Certificate name","kind":"Type","roles":"Roles",
                  "require_modules":"Require modules","require_assessment_id":"Required assessment",
                  "retake_assessment_id":"Re-take assessment","valid_months":"Valid (months)"}
        if row:
            r = dict(row)
            current = {k: r.get(k) for k in labels}
    fields = []
    for key, lab in labels.items():
        ov = current.get(key)
        nv = proposed.get(key)
        fields.append({
            "label": lab,
            "old": "" if ov is None else str(ov),
            "new": "" if nv is None else str(nv),
            "changed": (str(ov) if ov is not None else "") != (str(nv) if nv is not None else "")
        })
    return jsonify(ok=True, target_type=tt, target_label=act["target_label"],
                   requested_by_name=act["requested_by_name"], fields=fields)


@app.route("/api/admin/resolve-edit", methods=["POST"])
@admin_required
def api_admin_resolve_edit():
    """Approve or reject a pending edit. Approve applies the staged new values
    to the live item; reject discards them and the old version stays."""
    import json as _json
    d = request.get_json(force=True)
    rid = d.get("id")
    decision = (d.get("decision") or "").strip()
    db = get_db()
    act = db.execute("SELECT * FROM pending_actions WHERE id=? AND action_type='edit' AND status='pending'", (rid,)).fetchone()
    if not act:
        return jsonify(ok=False, msg="Edit request not found or already handled."), 404

    if decision == "reject":
        db.execute("UPDATE pending_actions SET status='rejected' WHERE id=?", (rid,))
        db.commit()
        return jsonify(ok=True, msg="Edit rejected — the current version stays live.")

    if decision != "approve":
        return jsonify(ok=False, msg="Invalid decision."), 400

    try:
        p = _json.loads(act["payload"] or "{}")
    except Exception:
        p = {}
    tt = act["target_type"]
    tid = act["target_id"]
    if tt == "module":
        db.execute(
            "UPDATE content_modules SET kind=?,title=?,description=?,link=?,file_type=?,min_minutes=?,roles=?,sort_order=?,status='live' WHERE id=?",
            (p.get("kind"), p.get("title"), p.get("description"), p.get("link"),
             p.get("file_type"), p.get("min_minutes"), p.get("roles"), p.get("sort_order"), tid)
        )
    elif tt == "video":
        db.execute(
            "UPDATE videos SET title=?,description=?,link=?,roles=?,sort_order=?,status='live' WHERE id=?",
            (p.get("title"), p.get("description"), p.get("link"), p.get("roles"), p.get("sort_order"), tid)
        )
    elif tt == "assessment":
        db.execute(
            "UPDATE assessments SET title=?,roles=?,num_questions=?,pass_percent=?,time_limit=?,linked_module_id=? WHERE id=?",
            (p.get("title"), p.get("roles"), p.get("num_questions"), p.get("pass_percent"),
             p.get("time_limit"), p.get("linked_module_id"), tid)
        )
    elif tt == "cert":
        db.execute(
            "UPDATE certificate_tracks SET cert_name=?,kind=?,roles=?,require_modules=?,require_assessment_id=?,retake_assessment_id=?,valid_months=?,status='live' WHERE id=?",
            (p.get("cert_name"), p.get("kind"), p.get("roles"), p.get("require_modules"),
             p.get("require_assessment_id"), p.get("retake_assessment_id"), p.get("valid_months"), tid)
        )
    db.execute("UPDATE pending_actions SET status='approved' WHERE id=?", (rid,))
    db.commit()
    return jsonify(ok=True, msg="Edit approved — the new version is now live.")


@app.route("/api/admin/send-back-content", methods=["POST"])
@admin_required
def api_admin_send_back_content():
    """Send a pending content item back to the instructor to fix, with a note.
    The item is marked 'needs_changes' (not live, leaves the approvals queue)
    and the admin's note is saved so the instructor can see what to fix."""
    d = request.get_json(force=True)
    kind = (d.get("kind") or "").strip()
    cid = d.get("id")
    note = (d.get("note") or "").strip()
    db = get_db()
    table = {"module": "content_modules", "video": "videos",
             "assessment": "assessments", "cert": "certificate_tracks"}.get(kind)
    if not table:
        return jsonify(ok=False, msg="Unknown type."), 400
    # ensure a review_note column exists (added on the fly, safe)
    if not _column_exists(db, table, "review_note"):
        try:
            db.execute(f"ALTER TABLE {table} ADD COLUMN review_note TEXT")
        except Exception:
            pass
    db.execute(f"UPDATE {table} SET status='needs_changes', review_note=? WHERE id=?", (note, cid))
    db.commit()
    return jsonify(ok=True, msg="Sent back to the instructor with your note.")


@app.route("/api/admin/content-details")
@admin_required
def api_admin_content_details():
    """Full details of one pending content item, so the admin can review
    everything before approving. For assessments, includes the questions."""
    kind = (request.args.get("kind") or "").strip()   # module|video|assessment|cert
    cid = request.args.get("id")
    db = get_db()

    def creator_name(emp_id):
        if not emp_id:
            return ""
        r = db.execute("SELECT name FROM users WHERE emp_id=?", (emp_id,)).fetchone()
        return r["name"] if r else emp_id

    fields = []
    title = ""
    extra = None
    if kind == "module":
        row = db.execute("SELECT * FROM content_modules WHERE id=?", (cid,)).fetchone()
        if not row: return jsonify(ok=False, msg="Not found."), 404
        r = dict(row); title = r.get("title", "")
        fields = [
            ("Title", r.get("title")), ("Type", r.get("kind")),
            ("Description", r.get("description")), ("Link / file", r.get("link")),
            ("File type", r.get("file_type")), ("Min minutes", r.get("min_minutes")),
            ("For roles", r.get("roles")), ("Order", r.get("sort_order")),
            ("Created by", creator_name(r.get("created_by"))),
        ]
    elif kind == "video":
        row = db.execute("SELECT * FROM videos WHERE id=?", (cid,)).fetchone()
        if not row: return jsonify(ok=False, msg="Not found."), 404
        r = dict(row); title = r.get("title", "")
        fields = [
            ("Title", r.get("title")), ("Description", r.get("description")),
            ("Link", r.get("link")), ("For roles", r.get("roles")),
            ("Order", r.get("sort_order")), ("Created by", creator_name(r.get("created_by"))),
        ]
    elif kind == "assessment":
        row = db.execute("SELECT * FROM assessments WHERE id=?", (cid,)).fetchone()
        if not row: return jsonify(ok=False, msg="Not found."), 404
        r = dict(row); title = r.get("title", "")
        fields = [
            ("Title", r.get("title")), ("For roles", r.get("roles")),
            ("No. of questions", r.get("num_questions")), ("Pass %", r.get("pass_percent")),
            ("Time limit (min)", r.get("time_limit")), ("Created by", creator_name(r.get("created_by"))),
        ]
        # include the questions so the admin can read them
        qs = db.execute(
            "SELECT question, opt_a, opt_b, opt_c, opt_d, correct, category "
            "FROM questions WHERE assessment_id=? ORDER BY id", (cid,)
        ).fetchall()
        extra = {"type": "questions", "items": [dict(q) for q in qs]}
    elif kind == "cert":
        row = db.execute("SELECT * FROM certificate_tracks WHERE id=?", (cid,)).fetchone()
        if not row: return jsonify(ok=False, msg="Not found."), 404
        r = dict(row); title = r.get("cert_name", "")
        # resolve linked assessment names
        def assess_name(aid):
            if not aid: return "—"
            a = db.execute("SELECT title FROM assessments WHERE id=?", (aid,)).fetchone()
            return a["title"] if a else str(aid)
        fields = [
            ("Certificate name", r.get("cert_name")), ("Type", r.get("kind")),
            ("For roles", r.get("roles")),
            ("Requires modules", "Yes" if r.get("require_modules") else "No"),
            ("Required assessment", assess_name(r.get("require_assessment_id"))),
            ("Re-take assessment", assess_name(r.get("retake_assessment_id"))),
            ("Valid (months)", r.get("valid_months") or "No expiry"),
            ("Created by", creator_name(r.get("created_by"))),
        ]
    else:
        return jsonify(ok=False, msg="Unknown type."), 400

    # normalise field values to strings
    out_fields = [{"label": lab, "value": ("" if v is None else str(v))} for lab, v in fields]
    return jsonify(ok=True, kind=kind, title=title, fields=out_fields, extra=extra)


@app.route("/api/admin/all-approvals")
@admin_required
def api_admin_all_approvals():
    """Everything waiting for admin approval, in one place:
    pending employees, pending content (modules/videos/assessments/certs),
    and instructor delete requests."""
    db = get_db()

    # 1) pending employees (self-signup or instructor-added), with adder's name
    try:
        emp_rows = db.execute(
            "SELECT us.emp_id, us.name, us.designation, us.role, us.added_by, us.created_at, "
            "       ad.name AS added_by_name "
            "FROM users us LEFT JOIN users ad ON ad.emp_id = us.added_by "
            "WHERE us.status='pending' ORDER BY us.created_at DESC"
        ).fetchall()
    except Exception:
        emp_rows = []
    employees = []
    for e in emp_rows:
        by = None
        by_name = None
        try:
            by = e["added_by"]
            by_name = e["added_by_name"]
        except Exception:
            by = None
        employees.append({
            "emp_id": e["emp_id"], "name": e["name"],
            "designation": e["designation"] or "", "role": e["role"],
            "added_by": by, "added_by_name": by_name
        })

    # 2) pending content — include who created each (name), via join to users
    def pend(sql):
        try:
            return [dict(r) for r in db.execute(sql).fetchall()]
        except Exception:
            return []
    modules = pend("SELECT m.id, m.title, m.kind, m.roles, m.created_by, u.name AS by_name "
                   "FROM content_modules m LEFT JOIN users u ON u.emp_id=m.created_by "
                   "WHERE m.status='pending' ORDER BY m.id DESC")
    videos = pend("SELECT v.id, v.title, v.roles, v.created_by, u.name AS by_name "
                  "FROM videos v LEFT JOIN users u ON u.emp_id=v.created_by "
                  "WHERE v.status='pending' ORDER BY v.id DESC")
    # assessments now have a status column (instructor-created start pending)
    try:
        assessments = [dict(r) for r in db.execute(
            "SELECT a.id, a.title, a.created_by, u.name AS by_name "
            "FROM assessments a LEFT JOIN users u ON u.emp_id=a.created_by "
            "WHERE a.status='pending' ORDER BY a.id DESC").fetchall()]
    except Exception:
        assessments = []
    certs = pend("SELECT c.id, c.cert_name AS title, c.roles, c.created_by, u.name AS by_name "
                 "FROM certificate_tracks c LEFT JOIN users u ON u.emp_id=c.created_by "
                 "WHERE c.status='pending' ORDER BY c.id DESC")

    # 3) delete requests + edit requests (from pending_actions)
    try:
        del_rows = db.execute(
            "SELECT * FROM pending_actions WHERE status='pending' AND action_type IN ('delete','resign') ORDER BY created_at DESC"
        ).fetchall()
        deletes = [dict(r) for r in del_rows]
    except Exception:
        deletes = []
    try:
        edit_rows = db.execute(
            "SELECT id, target_type, target_id, target_label, requested_by, requested_by_name, created_at "
            "FROM pending_actions WHERE status='pending' AND action_type='edit' ORDER BY created_at DESC"
        ).fetchall()
        edits = [dict(r) for r in edit_rows]
    except Exception:
        edits = []

    # 4) question requests from instructors: bulk replace/clear/add AND single
    #    add/edit/delete on a live assessment.
    import json as _json
    question_changes = []
    try:
        for r in db.execute(
            "SELECT * FROM pending_actions WHERE status='pending' AND action_type IN ('question_replace','question_edit') ORDER BY created_at DESC"
        ).fetchall():
            row = dict(r)
            try:
                p = _json.loads(row.get("payload") or "{}")
            except Exception:
                p = {}
            if row.get("action_type") == "question_edit":
                row["mode"] = "edit_" + (p.get("op") or "change")   # edit_add / edit_update / edit_delete
                row["count"] = 1
                row["question_preview"] = (p.get("question") or "")[:140]
            else:
                row["mode"] = p.get("mode", "add")
                row["count"] = p.get("count", "")
            question_changes.append(row)
    except Exception:
        question_changes = []

    # 5) other instructor action requests not covered by the buckets above
    #    (employee edit, reporting change, activation, designation change)
    other_actions = []
    try:
        for r in db.execute(
            "SELECT * FROM pending_actions WHERE status='pending' "
            "AND action_type IN ('assign_manager','user_edit','activate','designation_change') "
            "ORDER BY created_at DESC"
        ).fetchall():
            row = dict(r)
            _kl = {"assign_manager": "Reporting change", "user_edit": "Employee edit",
                   "activate": "Activation", "designation_change": "Designation change"}
            row["kind_label"] = _kl.get(row.get("action_type"), row.get("action_type") or "Request")
            other_actions.append(row)
    except Exception:
        other_actions = []

    total = (len(employees) + len(modules) + len(videos) + len(assessments)
             + len(certs) + len(deletes) + len(edits) + len(question_changes)
             + len(other_actions))
    return jsonify(ok=True, total=total,
                   employees=employees, modules=modules, videos=videos,
                   assessments=assessments, certs=certs, deletes=deletes, edits=edits,
                   question_changes=question_changes, other_actions=other_actions)


@app.route("/api/admin/pending-actions")
@admin_required
def api_admin_pending_actions():
    """All pending action requests (instructor delete/resign/assign-manager/user-edit)."""
    db = get_db()
    rows = db.execute(
        "SELECT * FROM pending_actions WHERE status='pending' AND action_type IN ('delete','resign','assign_manager','user_edit','activate','question_replace','question_edit','designation_change') ORDER BY created_at DESC"
    ).fetchall()
    out = [dict(r) for r in rows]
    return jsonify(ok=True, actions=out, count=len(out))


@app.route("/api/admin/activity-history")
@view_admin_required
def api_admin_activity_history():
    """Activity/audit history — who did what, to whom, when. Visible to admins
    and instructors. Combines the activity_log (from when logging went live)
    with resolved requests already recorded in pending_actions (older data)."""
    db = get_db()
    items = []
    try:
        for r in db.execute(
            "SELECT actor_name, actor_role, action, target_type, target_label, details, created_at "
            "FROM activity_log ORDER BY id DESC LIMIT 500"
        ).fetchall():
            items.append({
                "who": r["actor_name"] or "—",
                "role": r["actor_role"] or "",
                "action": r["action"] or "",
                "target": r["target_label"] or "",
                "details": r["details"] or "",
                "when": r["created_at"] or "",
            })
    except Exception:
        pass
    # Fold in older resolved requests that predate the activity_log
    try:
        for r in db.execute(
            "SELECT action_type, target_type, target_label, requested_by_name, status, created_at "
            "FROM pending_actions WHERE status IN ('approved','rejected') ORDER BY id DESC LIMIT 300"
        ).fetchall():
            verb = {"delete": "delete", "resign": "resignation", "edit": "edit"}.get(r["action_type"], r["action_type"])
            items.append({
                "who": r["requested_by_name"] or "—",
                "role": "",
                "action": f"{r['status']} {verb} request",
                "target": r["target_label"] or "",
                "details": "(from approval records)",
                "when": r["created_at"] or "",
            })
    except Exception:
        pass
    # newest first by timestamp
    items.sort(key=lambda x: x["when"] or "", reverse=True)
    return jsonify(ok=True, items=items[:600], count=len(items))


@app.route("/api/admin/resolve-action", methods=["POST"])
@admin_required
def api_admin_resolve_action():
    """Admin approves or rejects a pending action. Approving a delete performs
    the actual delete now."""
    d = request.get_json(force=True)
    aid = d.get("id")
    decision = (d.get("decision") or "").strip()  # 'approve' | 'reject'
    db = get_db()
    act = db.execute("SELECT * FROM pending_actions WHERE id=? AND status='pending'", (aid,)).fetchone()
    if not act:
        return jsonify(ok=False, msg="Request not found or already handled."), 404

    if decision == "reject":
        db.execute("UPDATE pending_actions SET status='rejected' WHERE id=?", (aid,))
        db.commit()
        log_activity("rejected request", act["target_type"],
                     f"{act['action_type']}: {act['target_label'] or act['target_id']}")
        return jsonify(ok=True, msg="Request rejected.")

    if decision != "approve":
        return jsonify(ok=False, msg="Invalid decision."), 400

    # A resign request just changes the user's status (keeps all their history).
    if act["action_type"] == "resign":
        tgt = db.execute("SELECT role FROM users WHERE emp_id=?", (act["target_id"],)).fetchone()
        if tgt and tgt["role"] != "admin":
            db.execute("UPDATE users SET status='resigned' WHERE emp_id=?", (act["target_id"],))
            _close_ojt_for_resigned(db, act["target_id"])
            _reassign_reports_on_exit(db, act["target_id"])
        db.execute("UPDATE pending_actions SET status='approved' WHERE id=?", (aid,))
        db.commit()
        log_activity("approved resignation", "user", act["target_label"] or act["target_id"],
                     details=f"requested by {act['requested_by_name'] or act['requested_by'] or ''}")
        return jsonify(ok=True, msg="Approved — the employee is now marked resigned.")

    # An employee-edit request (from an instructor) applies the staged fields.
    if act["action_type"] == "user_edit":
        import json as _json
        try:
            pay = _json.loads(act["payload"] or "{}")
        except Exception:
            pay = {}
        tgt_emp = (pay.get("emp_id") or act["target_id"] or "").strip()
        if tgt_emp:
            cur = db.execute("SELECT * FROM users WHERE emp_id=?", (tgt_emp,)).fetchone()
            if cur is not None:
                name = (pay.get("name") or cur["name"] or "").strip()
                phone = (pay.get("phone") or cur["phone"] or "").strip()
                desg = (pay.get("designation") or cur["designation"] or "").strip()
                role = (pay.get("role") or cur["role"] or "staff").strip()
                if role not in VALID_ROLES:
                    role = cur["role"]
                rt = (pay.get("reports_to") or "").strip() or None
                rg = (pay.get("region") or "").strip() or None
                if rt == tgt_emp:
                    rt = None
                # lockout protection: don't demote the last admin
                if cur["role"] == "admin" and role != "admin":
                    ac = db.execute("SELECT COUNT(*) c FROM users WHERE role='admin'").fetchone()["c"]
                    if ac <= 1:
                        role = "admin"
                db.execute(
                    "UPDATE users SET name=?, phone=?, designation=?, role=?, reports_to=?, region=? WHERE emp_id=?",
                    (name, phone, desg, role, rt, rg, tgt_emp))
        db.execute("UPDATE pending_actions SET status='approved' WHERE id=?", (aid,))
        db.commit()
        log_activity("approved employee edit", "user", act["target_label"] or tgt_emp,
                     details=f"requested by {act['requested_by_name'] or act['requested_by'] or ''}")
        return jsonify(ok=True, msg="Approved — employee updated.")

    # An assign-manager request (from an instructor) sets reports_to + region.
    if act["action_type"] == "assign_manager":
        import json as _json
        try:
            pay = _json.loads(act["payload"] or "{}")
        except Exception:
            pay = {}
        tgt_emp = (pay.get("emp_id") or act["target_id"] or "").strip()
        rt = (pay.get("reports_to") or "").strip() or None
        rg = (pay.get("region") or "").strip() or None
        if tgt_emp and rt == tgt_emp:
            rt = None  # safety: never self-report
        if tgt_emp:
            db.execute("UPDATE users SET reports_to=?, region=? WHERE emp_id=?",
                       (rt, rg, tgt_emp))
        db.execute("UPDATE pending_actions SET status='approved' WHERE id=?", (aid,))
        db.commit()
        log_activity("approved reporting change", "user", act["target_label"] or tgt_emp,
                     details=f"requested by {act['requested_by_name'] or act['requested_by'] or ''}")
        return jsonify(ok=True, msg="Approved — reporting updated.")

    if act["action_type"] == "activate":
        import json as _json
        try:
            pay = _json.loads(act["payload"] or "{}")
        except Exception:
            pay = {}
        want = 1 if pay.get("activated", 1) else 0
        tgt_emp = (act["target_id"] or "").strip()
        if tgt_emp:
            db.execute("UPDATE users SET activated=? WHERE emp_id=?", (want, tgt_emp))
        db.execute("UPDATE pending_actions SET status='approved' WHERE id=?", (aid,))
        db.commit()
        log_activity("approved activation", "user", act["target_label"] or tgt_emp,
                     details=f"requested by {act['requested_by_name'] or act['requested_by'] or ''}")
        return jsonify(ok=True, msg="Approved — employee activated.")

    if act["action_type"] == "question_replace":
        import json as _json
        try:
            pay = _json.loads(act["payload"] or "{}")
        except Exception:
            pay = {}
        a_id = (act["target_id"] or "").strip()
        mode = pay.get("mode", "add")
        # re-parse the stored CSV now, at approval time
        parsed2 = []
        if mode in ("add", "replace"):
            reader2 = csv.DictReader(io.StringIO(pay.get("csv") or ""))

            def _cell2(v):
                # a surplus CSV column comes back as a list, a missing one as None
                if v is None:
                    return ""
                if isinstance(v, (list, tuple)):
                    v = " ".join(str(x) for x in v if x is not None)
                return str(v).strip()

            for raw in reader2:
                row = {(_cell2(k)).lower(): _cell2(v) for k, v in raw.items() if k is not None}
                q = row.get("question", "")
                aa = row.get("option_a") or row.get("opt_a") or row.get("a", "")
                bb = row.get("option_b") or row.get("opt_b") or row.get("b", "")
                cc = row.get("option_c") or row.get("opt_c") or row.get("c", "")
                dd = row.get("option_d") or row.get("opt_d") or row.get("d", "")
                correct = (row.get("correct") or row.get("answer") or "").strip().upper()
                cat = row.get("category", "")
                if not q or not aa or not bb or correct not in ("A", "B", "C", "D"):
                    continue
                parsed2.append((q, aa, bb, cc, dd, correct, cat))
        # apply: clear only for 'clear' or 'replace'; keep assessment & results
        if mode in ("clear", "replace"):
            db.execute("DELETE FROM questions WHERE assessment_id=?", (a_id,))
        for (q, aa, bb, cc, dd, correct, cat) in parsed2:
            db.execute("INSERT INTO questions (assessment_id,question,opt_a,opt_b,opt_c,opt_d,correct,category) VALUES (?,?,?,?,?,?,?,?)",
                       (a_id, q, aa, bb, cc, dd, correct, cat))
        db.execute("UPDATE pending_actions SET status='approved' WHERE id=?", (aid,))
        db.commit()
        log_activity("approved question change", "assessment", act["target_label"] or a_id,
                     details=f"{mode}; requested by {act['requested_by_name'] or act['requested_by'] or ''}")
        return jsonify(ok=True, msg="Approved — questions updated.")

    # A single question add/update/delete requested by an instructor on a
    # LIVE assessment. Apply the exact change now.
    if act["action_type"] == "question_edit":
        import json as _json
        try:
            pay = _json.loads(act["payload"] or "{}")
        except Exception:
            pay = {}
        a_id = pay.get("assessment_id") or act["target_id"]
        op = pay.get("op")
        if op == "delete":
            db.execute("DELETE FROM questions WHERE id=? AND assessment_id=?", (pay.get("id"), a_id))
            # shrink num_questions if it now exceeds the pool
            pool = db.execute("SELECT COUNT(*) c FROM questions WHERE assessment_id=?", (a_id,)).fetchone()["c"]
            arow = db.execute("SELECT num_questions FROM assessments WHERE id=?", (a_id,)).fetchone()
            if arow and pool > 0 and arow["num_questions"] > pool:
                db.execute("UPDATE assessments SET num_questions=? WHERE id=?", (pool, a_id))
        elif op == "update":
            db.execute("UPDATE questions SET question=?,opt_a=?,opt_b=?,opt_c=?,opt_d=?,correct=?,category=? WHERE id=? AND assessment_id=?",
                       (pay.get("question"), pay.get("opt_a"), pay.get("opt_b"), pay.get("opt_c"),
                        pay.get("opt_d"), pay.get("correct"), pay.get("category"), pay.get("id"), a_id))
        else:  # add
            db.execute("INSERT INTO questions (assessment_id,question,opt_a,opt_b,opt_c,opt_d,correct,category) VALUES (?,?,?,?,?,?,?,?)",
                       (a_id, pay.get("question"), pay.get("opt_a"), pay.get("opt_b"), pay.get("opt_c"),
                        pay.get("opt_d"), pay.get("correct"), pay.get("category")))
        db.execute("UPDATE pending_actions SET status='approved' WHERE id=?", (aid,))
        db.commit()
        log_activity("approved question edit", "assessment", act["target_label"] or a_id,
                     details=f"{op}; requested by {act['requested_by_name'] or act['requested_by'] or ''}")
        return jsonify(ok=True, msg="Approved — question " + (op or "change") + " applied.")

    # A designation add / rename / delete requested by an instructor.
    if act["action_type"] == "designation_change":
        import json as _json
        try:
            pay = _json.loads(act["payload"] or "{}")
        except Exception:
            pay = {}
        op = pay.get("op")
        name = (pay.get("name") or "").strip()
        did = pay.get("id")
        if op == "add":
            # guard against a clash created meanwhile
            clash = db.execute("SELECT 1 FROM designations WHERE LOWER(name)=?", (name.lower(),)).fetchone()
            if not clash and name:
                nxt = db.execute("SELECT COALESCE(MAX(sort_order),0)+1 AS n FROM designations").fetchone()["n"]
                db.execute("INSERT INTO designations (name, sort_order, created_at) VALUES (?,?,?)",
                           (name, nxt, datetime.utcnow().isoformat()))
        elif op == "rename" and did:
            old = db.execute("SELECT name FROM designations WHERE id=?", (did,)).fetchone()
            if old and name:
                old_name = old["name"]
                db.execute("UPDATE designations SET name=? WHERE id=?", (name, did))
                if old_name.strip().lower() != name.strip().lower():
                    db.execute("UPDATE users SET designation=? WHERE LOWER(TRIM(designation))=?",
                               (name, old_name.strip().lower()))
                    for table in ("assessments", "content_modules", "certificate_tracks"):
                        try:
                            for r in db.execute(f"SELECT id, roles FROM {table}").fetchall():
                                parts = [p.strip() for p in (r["roles"] or "").split(",")]
                                if any(p.lower() == old_name.strip().lower() for p in parts):
                                    new_parts = [name if p.lower() == old_name.strip().lower() else p
                                                 for p in parts if p]
                                    db.execute(f"UPDATE {table} SET roles=? WHERE id=?",
                                               (",".join(new_parts), r["id"]))
                        except Exception:
                            pass
        elif op == "delete" and did:
            db.execute("DELETE FROM designations WHERE id=?", (did,))
        db.execute("UPDATE pending_actions SET status='approved' WHERE id=?", (aid,))
        db.commit()
        log_activity("approved designation change", "designation", act["target_label"] or name,
                     details=f"{op}; requested by {act['requested_by_name'] or act['requested_by'] or ''}")
        return jsonify(ok=True, msg="Approved — designation " + (op or "change") + " applied.")

    # perform the delete that was requested
    tt = act["target_type"]
    tid = act["target_id"]
    if tt == "user":
        tgt = db.execute("SELECT role FROM users WHERE emp_id=?", (tid,)).fetchone()
        if tgt and tgt["role"] != "admin":
            # SOFT delete (recoverable) instead of destroying the row
            db.execute("UPDATE users SET status='deleted' WHERE emp_id=?", (tid,))
            try:
                _close_ojt_for_resigned(db, tid)
            except Exception:
                pass
            _reassign_reports_on_exit(db, tid)
    elif tt == "assessment":
        db.execute("DELETE FROM questions WHERE assessment_id=?", (tid,))
        db.execute("DELETE FROM assessment_results WHERE assessment_id=?", (tid,))
        db.execute("DELETE FROM assessments WHERE id=?", (tid,))
    elif tt == "module":
        db.execute("DELETE FROM content_modules WHERE id=?", (tid,))
        db.execute("DELETE FROM module_completions WHERE module_id=?", (tid,))
    elif tt == "video":
        db.execute("DELETE FROM videos WHERE id=?", (tid,))

    db.execute("UPDATE pending_actions SET status='approved' WHERE id=?", (aid,))
    db.commit()
    log_activity("approved delete", act["target_type"], act["target_label"] or act["target_id"],
                 details=f"requested by {act['requested_by_name'] or act['requested_by'] or ''}")
    return jsonify(ok=True, msg="Approved — the item has been deleted.")


@app.route("/api/approve", methods=["POST"])
@admin_required
def api_approve():
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    db = get_db()
    tgt = db.execute("SELECT name FROM users WHERE emp_id=?", (emp_id,)).fetchone()
    db.execute("UPDATE users SET status='approved' WHERE emp_id = ?", (emp_id,))
    db.commit()
    log_activity("approved employee", "user", (tgt["name"] if tgt else emp_id))
    return jsonify(ok=True)


@app.route("/api/reject", methods=["POST"])
@admin_required
def api_reject():
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    db = get_db()
    tgt = db.execute("SELECT name FROM users WHERE emp_id=?", (emp_id,)).fetchone()
    db.execute("DELETE FROM users WHERE emp_id = ? AND role != 'admin'", (emp_id,))
    db.commit()
    log_activity("rejected signup", "user", (tgt["name"] if tgt else emp_id))
    return jsonify(ok=True)


# ===============================================================
#  NEW — DELIVERY 1: Admin dashboard + employee management
# ===============================================================

@app.route("/api/admin/dashboard")
@view_admin_required
def api_admin_dashboard():
    """Stats for the dashboard home + full employee list."""
    db = get_db()

    total = db.execute("SELECT COUNT(*) c FROM users WHERE role != 'admin'").fetchone()["c"]
    pending = db.execute("SELECT COUNT(*) c FROM users WHERE status='pending'").fetchone()["c"]
    approved = db.execute("SELECT COUNT(*) c FROM users WHERE status='approved' AND role != 'admin'").fetchone()["c"]

    # learners who have passed at least one assessment / total active learners.
    # Count the SAME population on both sides: only currently-active, non-admin
    # learners. Otherwise passes by admins, instructors, or resigned staff would
    # be counted in the numerator but not the denominator, pushing this over 100%.
    passed_any = db.execute(
        "SELECT COUNT(DISTINCT r.emp_id) c FROM assessment_results r "
        "JOIN users u ON u.emp_id = r.emp_id "
        "WHERE r.passed = 1 AND u.status = 'approved' AND u.role != 'admin'"
    ).fetchone()["c"]
    completion = min(100, round((passed_any / approved) * 100)) if approved else 0

    # average score across active non-admin learners only (consistent population)
    avg_row = db.execute(
        "SELECT AVG(r.percent) a FROM assessment_results r "
        "JOIN users u ON u.emp_id = r.emp_id "
        "WHERE u.status = 'approved' AND u.role != 'admin'"
    ).fetchone()
    avg_score = round(avg_row["a"]) if avg_row["a"] is not None else 0

    # full employee list (include admins too, marked, so all accounts are visible)
    rows = db.execute(
        "SELECT emp_id,name,phone,designation,role,status,created_at,last_login,"
        "COALESCE(reports_to,'') reports_to, COALESCE(region,'') region, "
        "COALESCE(activated,0) activated "
        "FROM users ORDER BY (status='pending') DESC, name"
    ).fetchall()
    employees = [dict(r) for r in rows]

    u = current_user()
    me = {
        "emp_id": u["emp_id"],
        "name": u["name"],
        "last_login": u["last_login"] if "last_login" in u.keys() else None,
    }

    return jsonify(
        ok=True,
        stats={"total": total, "pending": pending,
               "approved": approved, "completion": completion, "avg": avg_score},
        employees=employees,
        me=me,
    )


@app.route("/api/admin/command-center")
@view_admin_required
def api_admin_command_center():
    """One overview of the whole L&D picture for the admin home: training
    completion, OJT, assessments, certificates, and trainer activity."""
    db = get_db()

    def _scalar(sql, params=()):
        r = db.execute(sql, params).fetchone()
        try:
            return (list(r.values())[0] if r else 0) or 0
        except Exception:
            return 0

    # ---- people ----
    learners = _scalar("SELECT COUNT(*) FROM users WHERE role='staff' AND status='approved'")
    trainers_total = _scalar("SELECT COUNT(*) FROM users WHERE role IN ('instructor','admin') AND status='approved'")

    # ---- training completion (module completions vs expected) ----
    live_modules = _scalar("SELECT COUNT(*) FROM content_modules WHERE status='live'")
    # learners who completed at least one module / learners
    learners_started = _scalar(
        "SELECT COUNT(DISTINCT mc.emp_id) FROM module_completions mc "
        "JOIN users u ON u.emp_id=mc.emp_id WHERE u.role='staff' AND u.status='approved'")
    # overall module completion rate = completions / (learners × live modules), capped
    total_completions = _scalar(
        "SELECT COUNT(*) FROM module_completions mc JOIN users u ON u.emp_id=mc.emp_id "
        "WHERE u.role='staff' AND u.status='approved'")
    denom = (learners * live_modules) if (learners and live_modules) else 0
    module_completion_pct = min(100, round(total_completions * 100 / denom)) if denom else 0

    # ---- OJT ----
    ojt_active = _scalar("SELECT COUNT(*) FROM ojt_enrollments WHERE status='active'")
    ojt_completed = _scalar("SELECT COUNT(*) FROM ojt_enrollments WHERE status='completed'")
    # average OJT task-score across active enrollments (activity blends in once logged)
    ojt_avg = _scalar(
        "SELECT ROUND(AVG(s.score)) FROM ojt_signoffs s "
        "JOIN ojt_enrollments e ON e.id=s.enrollment_id "
        "WHERE e.status='active' AND s.score IS NOT NULL")

    # ---- assessments ----
    attempts = _scalar("SELECT COUNT(*) FROM assessment_results")
    passes = _scalar("SELECT COUNT(*) FROM assessment_results WHERE passed=1")
    pass_rate = round(passes * 100 / attempts) if attempts else 0
    avg_assessment = _scalar("SELECT ROUND(AVG(percent)) FROM assessment_results")
    # learners who passed at least one, over active learners
    passed_learners = _scalar(
        "SELECT COUNT(DISTINCT r.emp_id) FROM assessment_results r "
        "JOIN users u ON u.emp_id=r.emp_id WHERE r.passed=1 AND u.role='staff' AND u.status='approved'")

    # ---- certificates (reuse _expiry_state) ----
    cert_total = _scalar("SELECT COUNT(*) FROM issued_certificates")
    cert_expiring = cert_expired = cert_valid = 0
    try:
        rows = db.execute(
            "SELECT ic.issued_at, ct.valid_months FROM issued_certificates ic "
            "LEFT JOIN certificate_tracks ct ON ct.cert_name=ic.cert_name").fetchall()
        for r in rows:
            st, _dt, _dl = _expiry_state(r["issued_at"], r["valid_months"])
            if st == "expired":
                cert_expired += 1
            elif st == "expiring":
                cert_expiring += 1
            elif st == "valid":
                cert_valid += 1
    except Exception:
        pass

    # ---- trainer activity ----
    confirmed_deliveries = _scalar("SELECT COUNT(*) FROM training_delivery WHERE status='approved'")
    active_trainers = _scalar("SELECT COUNT(DISTINCT trainer_id) FROM training_delivery WHERE status='approved'")
    pending_approvals = _scalar("SELECT COUNT(*) FROM training_delivery WHERE status='pending'")
    try:
        provisional = _scalar("SELECT COUNT(*) FROM training_delivery WHERE status='provisional'")
        open_disputes = _scalar("SELECT COUNT(*) FROM training_disputes WHERE status='open'")
    except Exception:
        provisional = open_disputes = 0

    # ---- feedback (avg trainer rating), if present ----
    avg_trainer_rating = None
    try:
        r = db.execute("SELECT ROUND(AVG(trainer_rating)::numeric,1) a FROM training_ratings WHERE trainer_rating IS NOT NULL").fetchone()
        avg_trainer_rating = float(r["a"]) if r and r["a"] is not None else None
    except Exception:
        avg_trainer_rating = None

    return jsonify(ok=True, data={
        "learners": learners, "trainers_total": trainers_total,
        "live_modules": live_modules, "learners_started": learners_started,
        "module_completion_pct": module_completion_pct, "total_completions": total_completions,
        "ojt_active": ojt_active, "ojt_completed": ojt_completed, "ojt_avg": ojt_avg,
        "assess_attempts": attempts, "assess_passes": passes, "pass_rate": pass_rate,
        "avg_assessment": avg_assessment, "passed_learners": passed_learners,
        "cert_total": cert_total, "cert_valid": cert_valid,
        "cert_expiring": cert_expiring, "cert_expired": cert_expired,
        "confirmed_deliveries": confirmed_deliveries, "active_trainers": active_trainers,
        "pending_approvals": pending_approvals, "provisional": provisional,
        "open_disputes": open_disputes, "avg_trainer_rating": avg_trainer_rating,
    })


def _report_dataset(db):
    """Gather the full end-to-end L&D dataset once, shared by the Excel and the
    print-to-PDF report. Resigned learners are excluded throughout."""
    # resigned set (user OR OJT resigned)
    resigned = set()
    for r in db.execute("SELECT emp_id FROM users WHERE COALESCE(status,'')='resigned'").fetchall():
        resigned.add(r["emp_id"])
    try:
        for r in db.execute("SELECT emp_id FROM ojt_enrollments WHERE COALESCE(status,'')='resigned'").fetchall():
            resigned.add(r["emp_id"])
    except Exception:
        pass

    # who trained each learner (approved deliveries)
    trained_by = {}
    for r in db.execute(
        "SELECT d.learner_id, d.kind, tr.name tn FROM training_delivery d "
        "LEFT JOIN users tr ON tr.emp_id=d.trainer_id WHERE d.status='approved'").fetchall():
        e = trained_by.setdefault(r["learner_id"], {"ind": set(), "trn": set()})
        if r["kind"] == "induction" and r["tn"]:
            e["ind"].add(r["tn"])
        elif r["kind"] == "training" and r["tn"]:
            e["trn"].add(r["tn"])

    # modules completed per learner
    mc = {}
    try:
        for r in db.execute("SELECT emp_id, COUNT(DISTINCT module_id) c FROM module_completions GROUP BY emp_id").fetchall():
            mc[r["emp_id"]] = r["c"]
    except Exception:
        pass

    # assessment roll-up per learner
    ar = {}
    for r in db.execute(
        "SELECT emp_id, COUNT(*) attempts, SUM(CASE WHEN passed=1 THEN 1 ELSE 0 END) passes, "
        "ROUND(AVG(percent)) avgp, MAX(percent) bestp FROM assessment_results GROUP BY emp_id").fetchall():
        ar[r["emp_id"]] = r

    # OJT status per learner
    ojt = {}
    try:
        for r in db.execute("SELECT emp_id, status FROM ojt_enrollments").fetchall():
            ojt[r["emp_id"]] = r["status"]
    except Exception:
        pass

    # certificates per learner
    certs = {}
    try:
        for r in db.execute("SELECT emp_id, COUNT(*) c FROM issued_certificates GROUP BY emp_id").fetchall():
            certs[r["emp_id"]] = r["c"]
    except Exception:
        pass

    # ---- employees (active staff) ----
    employees = []
    for u in db.execute(
        "SELECT emp_id, name, COALESCE(designation,'') desg, COALESCE(reports_to,'') rt "
        "FROM users WHERE role='staff' AND status='approved' ORDER BY desg, name").fetchall():
        emp = u["emp_id"]
        a = ar.get(emp)
        tb = trained_by.get(emp, {"ind": set(), "trn": set()})
        employees.append({
            "emp_id": emp, "name": u["name"] or emp, "designation": u["desg"],
            "modules_done": mc.get(emp, 0),
            "assess_attempts": (a["attempts"] if a else 0),
            "assess_passes": (a["passes"] if a else 0),
            "avg_score": (a["avgp"] if a else None),
            "best_score": (a["bestp"] if a else None),
            "ojt_status": ojt.get(emp, "—"),
            "certificates": certs.get(emp, 0),
            "induction_by": ", ".join(sorted(tb["ind"])) or "—",
            "training_by": ", ".join(sorted(tb["trn"])) or "—",
        })

    # ---- trainers (KPI via the shared scorecard) ----
    trainers = []
    try:
        from analytics import _build_trainer_kpis
        for t in _build_trainer_kpis(db, only_trainers=False):
            trainers.append(t)
    except Exception:
        trainers = []

    # ---- assessment-level detail (resigned excluded) ----
    assessments = []
    for r in db.execute(
        "SELECT r.taken_at, r.emp_id, u.name, u.designation, a.title, "
        "r.score, r.total, r.percent, r.passed "
        "FROM assessment_results r LEFT JOIN users u ON u.emp_id=r.emp_id "
        "LEFT JOIN assessments a ON a.id=r.assessment_id "
        "ORDER BY r.taken_at DESC").fetchall():
        if r["emp_id"] in resigned:
            continue
        assessments.append(dict(r))

    return {"employees": employees, "trainers": trainers, "assessments": assessments}


@app.route("/api/admin/full-report.xlsx")
@view_admin_required
def api_admin_full_report_xlsx():
    """Full end-to-end L&D report as a 4-sheet Excel workbook."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    db = get_db()
    cc = api_admin_command_center().get_json()["data"]
    ds = _report_dataset(db)

    wb = Workbook()
    HDR = Font(bold=True, color="FFFFFF")
    FILL = PatternFill("solid", fgColor="12284B")
    def _sheet(title, headers, rows):
        ws = wb.create_sheet(title)
        ws.append(headers)
        for c in ws[1]:
            c.font = HDR; c.fill = FILL; c.alignment = Alignment(horizontal="center")
        for row in rows:
            ws.append(row)
        for i, h in enumerate(headers, 1):
            ws.column_dimensions[chr(64 + i) if i <= 26 else "A"].width = max(12, min(40, len(str(h)) + 6))
        ws.freeze_panes = "A2"
        return ws

    # Summary
    s = wb.active; s.title = "Summary"
    s.append(["Mr. Golisoda — L&D Full Report"]); s["A1"].font = Font(bold=True, size=14)
    s.append([])
    pairs = [
        ("Active learners", cc["learners"]), ("Trainers", cc["trainers_total"]),
        ("Live modules", cc["live_modules"]), ("Learners started modules", cc["learners_started"]),
        ("Module completion %", cc["module_completion_pct"]), ("Total completions", cc["total_completions"]),
        ("OJT active", cc["ojt_active"]), ("OJT completed", cc["ojt_completed"]),
        ("Assessment attempts", cc["assess_attempts"]), ("Assessment passes", cc["assess_passes"]),
        ("Pass rate %", cc["pass_rate"]), ("Avg assessment %", cc["avg_assessment"]),
        ("Learners passed (>=1)", cc["passed_learners"]),
        ("Certificates issued", cc["cert_total"]), ("Certificates valid", cc["cert_valid"]),
        ("Certificates expiring", cc["cert_expiring"]), ("Certificates expired", cc["cert_expired"]),
        ("Confirmed deliveries", cc["confirmed_deliveries"]), ("Active trainers", cc["active_trainers"]),
        ("Avg trainer rating", cc["avg_trainer_rating"]),
    ]
    for k, v in pairs:
        s.append([k, v if v is not None else "—"])
    s.column_dimensions["A"].width = 26; s.column_dimensions["B"].width = 16

    # Employees
    _sheet("Employees",
           ["Name", "Emp ID", "Designation", "Modules done", "Assess taken",
            "Assess passed", "Avg %", "Best %", "OJT status", "Certificates",
            "Induction by", "Training by"],
           [[e["name"], e["emp_id"], e["designation"], e["modules_done"],
             e["assess_attempts"], e["assess_passes"],
             e["avg_score"] if e["avg_score"] is not None else "—",
             e["best_score"] if e["best_score"] is not None else "—",
             e["ojt_status"], e["certificates"], e["induction_by"], e["training_by"]]
            for e in ds["employees"]])

    # Trainers (KPI)
    _sheet("Trainers",
           ["Trainer", "Emp ID", "KPI", "Learners", "Pass rate %", "Avg score %",
            "1st-attempt %", "Rating", "Modules %", "OJT %"],
           [[t.get("trainer"), t.get("trainer_id"), t.get("kpi_score"),
             t.get("learners"), t.get("pass_rate"), t.get("avg_score"),
             t.get("first_attempt_rate"), t.get("trainer_rating"),
             t.get("module_pct"), t.get("ojt_pct")]
            for t in ds["trainers"]])

    # Assessment detail
    _sheet("Assessments",
           ["Date", "Name", "Emp ID", "Designation", "Assessment", "Score", "Total", "%", "Result"],
           [[(a.get("taken_at") or "")[:19].replace("T", " "), a.get("name"), a.get("emp_id"),
             a.get("designation"), a.get("title"), a.get("score"), a.get("total"),
             a.get("percent"), ("Pass" if a.get("passed") else "Fail")]
            for a in ds["assessments"]])

    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    from flask import send_file
    return send_file(buf, as_attachment=True,
                     download_name="SAFC_LD_Full_Report.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/api/admin/full-report-pdf")
@view_admin_required
def api_admin_full_report_pdf():
    """A clean, print-ready HTML report page (full detail) — the user saves it as
    PDF via the browser print dialog. No server-side PDF dependency."""
    db = get_db()
    cc = api_admin_command_center().get_json()["data"]
    ds = _report_dataset(db)
    from flask import render_template_string
    from datetime import datetime, timezone, timedelta
    now = (datetime.now(timezone.utc) + timedelta(hours=5, minutes=30)).strftime("%d %b %Y, %I:%M %p")
    return render_template_string(_FULL_REPORT_HTML, cc=cc, ds=ds, now=now)


@app.route("/api/admin/system-health")
@view_admin_required
def api_admin_system_health():
    """Admin System Health tab: recent backend errors + a few live sanity checks."""
    db = get_db()
    # recent errors (most recent first)
    errs = []
    unseen = 0
    try:
        rows = db.execute("SELECT * FROM system_errors ORDER BY id DESC LIMIT 100").fetchall()
        errs = [dict(r) for r in rows]
        unseen = db.execute("SELECT COUNT(*) c FROM system_errors WHERE COALESCE(seen,0)=0").fetchone()["c"]
    except Exception:
        errs = []

    # ---- live sanity checks ----
    checks = []
    def chk(ok, label, detail):
        checks.append({"ok": bool(ok), "label": label, "detail": detail})

    # DB reachable (we got here, so yes)
    chk(True, "Database", "Connected")

    # live assessments with no questions (the Field & Tools class of bug)
    try:
        empty = db.execute(
            "SELECT a.id, a.title FROM assessments a WHERE a.active=1 AND (a.status IS NULL OR a.status='live') "
            "AND NOT EXISTS (SELECT 1 FROM questions q WHERE q.assessment_id=a.id)").fetchall()
        chk(len(empty) == 0, "Assessments have questions",
            (("All live assessments have questions") if not empty else
             (str(len(empty)) + " live assessment(s) have NO questions: " + ", ".join((e["title"] or ("#"+str(e["id"]))) for e in empty))))
    except Exception:
        pass

    # approved learners with no manager set
    try:
        nomgr = db.execute("SELECT COUNT(*) c FROM users WHERE role='staff' AND status='approved' AND COALESCE(reports_to,'')=''").fetchone()["c"]
        chk(nomgr == 0, "Learners have a manager",
            ("All learners have a manager") if not nomgr else (str(nomgr) + " learner(s) have no manager set"))
    except Exception:
        pass

    # active OJT enrolments whose trainer is unassigned
    try:
        notr = db.execute("SELECT COUNT(*) c FROM ojt_enrollments WHERE status='active' AND COALESCE(trainer_id,'')=''").fetchone()["c"]
        chk(notr == 0, "Active OJT has a trainer",
            ("All active OJT trainees have a trainer") if not notr else (str(notr) + " active OJT trainee(s) have no trainer"))
    except Exception:
        pass

    return jsonify(ok=True, errors=errs, unseen=unseen, checks=checks)


@app.route("/api/admin/leadership-summary.xlsx")
@view_admin_required
def api_admin_leadership_summary_xlsx():
    """A one-page executive L&D summary for leadership — the Command Center KPIs
    in a clean single sheet (not per-employee; that's the Full report)."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    except Exception:
        return jsonify(ok=False, msg="Excel export not available."), 500
    db = get_db()

    def _scalar(sql, params=()):
        r = db.execute(sql, params).fetchone()
        try:
            return (list(r.values())[0] if r else 0) or 0
        except Exception:
            return 0

    learners = _scalar("SELECT COUNT(*) FROM users WHERE role='staff' AND status='approved'")
    live_modules = _scalar("SELECT COUNT(*) FROM content_modules WHERE status='live'")
    total_completions = _scalar("SELECT COUNT(*) FROM module_completions mc JOIN users u ON u.emp_id=mc.emp_id WHERE u.role='staff' AND u.status='approved'")
    denom = (learners * live_modules) if (learners and live_modules) else 0
    module_pct = min(100, round(total_completions * 100 / denom)) if denom else 0
    attempts = _scalar("SELECT COUNT(*) FROM assessment_results")
    passes = _scalar("SELECT COUNT(*) FROM assessment_results WHERE passed=1")
    pass_rate = round(passes * 100 / attempts) if attempts else 0
    avg_assessment = _scalar("SELECT ROUND(AVG(percent)) FROM assessment_results")
    ojt_active = _scalar("SELECT COUNT(*) FROM ojt_enrollments WHERE status='active'")
    ojt_avg = _scalar("SELECT ROUND(AVG(s.score)) FROM ojt_signoffs s JOIN ojt_enrollments e ON e.id=s.enrollment_id WHERE e.status='active' AND s.score IS NOT NULL")
    cert_total = _scalar("SELECT COUNT(*) FROM issued_certificates")
    confirmed = _scalar("SELECT COUNT(*) FROM training_delivery WHERE status='approved'")

    # cert expiry split
    cert_expiring = cert_expired = 0
    try:
        for r in db.execute("SELECT ic.issued_at, ct.valid_months FROM issued_certificates ic LEFT JOIN certificate_tracks ct ON ct.cert_name=ic.cert_name").fetchall():
            st, _d, _l = _expiry_state(r["issued_at"], r["valid_months"])
            if st == "expired": cert_expired += 1
            elif st == "expiring": cert_expiring += 1
    except Exception:
        pass

    # trainer leaderboard (confirmed deliveries)
    names = {r["emp_id"]: r["name"] for r in db.execute("SELECT emp_id, name FROM users").fetchall()}
    tstats = {}
    for r in db.execute("SELECT trainer_id, learner_id FROM training_delivery WHERE status='approved'").fetchall():
        s = tstats.setdefault(r["trainer_id"], {"d": 0, "l": set()})
        s["d"] += 1; s["l"].add(r["learner_id"])
    board = sorted(([names.get(t, t), s["d"], len(s["l"])] for t, s in tstats.items()), key=lambda x: -x[1])

    wb = Workbook(); ws = wb.active; ws.title = "L&D Summary"
    navy = PatternFill("solid", fgColor="12284B"); blue = PatternFill("solid", fgColor="EAF3FB")
    thin = Side(style="thin", color="DDE3EA"); box = Border(left=thin, right=thin, top=thin, bottom=thin)
    ws.column_dimensions["A"].width = 3
    ws.column_dimensions["B"].width = 34
    ws.column_dimensions["C"].width = 20
    ws.column_dimensions["D"].width = 34

    ws["B2"] = "Mr. Golisoda — L&D Leadership Summary"
    ws["B2"].font = Font(bold=True, size=16, color="12284B")
    ws["B3"] = "Generated " + datetime.utcnow().strftime("%d %B %Y")
    ws["B3"].font = Font(italic=True, color="7A8893")

    def section(r, title):
        ws.cell(row=r, column=2, value=title)
        c = ws.cell(row=r, column=2); c.font = Font(bold=True, color="FFFFFF"); c.fill = navy
        ws.cell(row=r, column=3).fill = navy
        return r + 1
    def kv(r, label, value):
        a = ws.cell(row=r, column=2, value=label); a.border = box; a.font = Font(size=11)
        b = ws.cell(row=r, column=3, value=value); b.border = box; b.font = Font(bold=True, size=11)
        return r + 1

    r = 5
    r = section(r, "Training")
    r = kv(r, "Active learners", learners)
    r = kv(r, "Live modules in catalogue", live_modules)
    r = kv(r, "Module completion rate", str(module_pct) + "%")
    r = kv(r, "Total modules completed", total_completions)
    r += 1
    r = section(r, "Assessments")
    r = kv(r, "Attempts", attempts)
    r = kv(r, "Pass rate", str(pass_rate) + "%")
    r = kv(r, "Average score", str(avg_assessment) + "%")
    r += 1
    r = section(r, "On-the-Job Training (OJT)")
    r = kv(r, "Trainees in OJT now", ojt_active)
    r = kv(r, "Average OJT score", str(ojt_avg) + "%")
    r += 1
    r = section(r, "Trainer Credit & Certificates")
    r = kv(r, "Confirmed training credits", confirmed)
    r = kv(r, "Certificates issued", cert_total)
    r = kv(r, "Certificates expiring soon", cert_expiring)
    r = kv(r, "Certificates expired", cert_expired)

    # trainer leaderboard block on the right
    lr = 5
    ws.cell(row=lr, column=4, value="Top trainers (confirmed credits)")
    tc = ws.cell(row=lr, column=4); tc.font = Font(bold=True, color="FFFFFF"); tc.fill = navy
    lr += 1
    for nm, dcount, lcount in board[:8]:
        cell = ws.cell(row=lr, column=4, value=str(nm) + " — " + str(dcount) + " credits · " + str(lcount) + " learners")
        cell.border = box; cell.font = Font(size=10.5)
        lr += 1

    bio = io.BytesIO(); wb.save(bio); bio.seek(0)
    fname = "MRGOLISODA_LD_Leadership_Summary_" + datetime.utcnow().strftime("%Y%m%d") + ".xlsx"
    from flask import send_file
    return send_file(bio, as_attachment=True, download_name=fname,
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@app.route("/api/admin/nudges")
@view_admin_required
def api_admin_nudges():
    """'Who needs a nudge' for the admin: learners who haven't confirmed their
    trainer on completed modules, and trainers idle this week. In-app only."""
    db = get_db()
    names = {r["emp_id"]: r["name"] for r in db.execute("SELECT emp_id, name FROM users").fetchall()}

    # learners who completed modules but haven't confirmed the trainer on some
    picked = set()
    for r in db.execute("SELECT emp_id, module_id FROM training_ratings WHERE target_type='module' AND module_id IS NOT NULL AND trainer_id IS NOT NULL AND trainer_id<>''").fetchall():
        picked.add((r["emp_id"], r["module_id"]))
    unconfirmed = {}
    for r in db.execute("SELECT DISTINCT mc.emp_id, mc.module_id FROM module_completions mc JOIN users u ON u.emp_id=mc.emp_id WHERE u.role='staff' AND u.status='approved'").fetchall():
        if (r["emp_id"], r["module_id"]) not in picked:
            unconfirmed[r["emp_id"]] = unconfirmed.get(r["emp_id"], 0) + 1
    unconfirmed_list = sorted(
        ([{"emp_id": k, "name": names.get(k, k), "count": v} for k, v in unconfirmed.items()]),
        key=lambda x: -x["count"])[:50]

    # trainers with no confirmed delivery in the last 7 days
    from datetime import timedelta as _td
    wk = (datetime.utcnow().date() - _td(days=7)).isoformat()
    active_ids = {r["trainer_id"] for r in db.execute(
        "SELECT DISTINCT trainer_id FROM training_delivery WHERE status='approved' "
        "AND substr(COALESCE(approved_at, created_at),1,10) >= ?", (wk,)).fetchall()}
    all_trainers = [r["emp_id"] for r in db.execute("SELECT emp_id FROM users WHERE role IN ('instructor','admin') AND status='approved'").fetchall()]
    idle = [{"emp_id": t, "name": names.get(t, t)} for t in all_trainers if t not in active_ids]
    idle.sort(key=lambda x: x["name"] or "")

    return jsonify(ok=True,
                   unconfirmed_learners=unconfirmed_list,
                   unconfirmed_total=sum(unconfirmed.values()),
                   idle_trainers=idle)


@app.route("/api/my-nudges")
@login_required
def api_my_nudges():
    """For the signed-in learner: what still needs their action (so the portal
    can show a gentle banner). In-app only."""
    u = current_user()
    db = get_db()
    # completed modules with no trainer confirmed
    picked = set()
    for r in db.execute("SELECT module_id FROM training_ratings WHERE emp_id=? AND target_type='module' AND module_id IS NOT NULL AND trainer_id IS NOT NULL AND trainer_id<>''", (u["emp_id"],)).fetchall():
        picked.add(r["module_id"])
    done = [r["module_id"] for r in db.execute("SELECT DISTINCT module_id FROM module_completions WHERE emp_id=?", (u["emp_id"],)).fetchall()]
    unconfirmed = sum(1 for m in done if m not in picked)
    return jsonify(ok=True, unconfirmed_trainer=unconfirmed)


@app.route("/api/admin/system-errors-clear", methods=["POST"])
@admin_required
def api_admin_system_errors_clear():
    """Admin: mark all errors seen, or delete them. {action: 'seen'|'clear'}"""
    d = request.get_json(force=True)
    action = (d.get("action") or "seen").strip()
    db = get_db()
    if action == "clear":
        db.execute("DELETE FROM system_errors")
    else:
        db.execute("UPDATE system_errors SET seen=1 WHERE COALESCE(seen,0)=0")
    db.commit()
    return jsonify(ok=True)


@app.route("/api/admin/update-user", methods=["POST"])
@view_admin_required
def api_admin_update_user():
    """Edit an employee's name, phone, designation, role, manager, region.
    Admin: applies live. Instructor: queued as a pending 'user_edit' for an
    admin to approve (nothing changes until approved)."""
    import json as _json
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    if not emp_id:
        return jsonify(ok=False, msg="Missing employee ID."), 400

    db = get_db()
    target = db.execute("SELECT * FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if target is None:
        return jsonify(ok=False, msg="Employee not found."), 404

    name = (d.get("name") or target["name"]).strip()
    phone = (d.get("phone") or target["phone"] or "").strip()
    desg = (d.get("designation") or target["designation"] or "").strip()
    role = (d.get("role") or target["role"]).strip()
    if role not in VALID_ROLES:
        return jsonify(ok=False, msg="Invalid role."), 400

    # Reporting hierarchy fields. These keys are only sent when edited, so fall
    # back to the current value if a key is absent. An explicitly empty string
    # clears the field (set to NULL).
    def _curget(key):
        try:
            return target[key] if key in target.keys() else None
        except Exception:
            return None
    reports_to = d.get("reports_to", _curget("reports_to"))
    region = d.get("region", _curget("region"))
    reports_to = (reports_to or "").strip() or None
    region = (region or "").strip() or None
    if reports_to == emp_id:
        return jsonify(ok=False, msg="A person cannot report to themselves."), 400

    me = current_user()

    # Instructor -> queue for admin approval (nothing applied yet).
    if me and me["role"] == "instructor":
        payload = _json.dumps({
            "emp_id": emp_id, "name": name, "phone": phone,
            "designation": desg, "role": role,
            "reports_to": reports_to, "region": region,
        })
        try:
            db.execute(
                "INSERT INTO pending_actions (action_type, target_type, target_id, target_label, "
                "payload, requested_by, requested_by_name, status, created_at) "
                "VALUES ('user_edit','user',?,?,?,?,?, 'pending', ?)",
                (emp_id, (target["name"] or emp_id), payload, me["emp_id"], me["name"],
                 datetime.utcnow().isoformat())
            )
            db.commit()
        except Exception:
            return jsonify(ok=False, msg="Could not submit for approval."), 500
        log_activity("requested employee edit", "user", target["name"] or emp_id)
        return jsonify(ok=True, msg="Changes sent to admin for approval.", applied=False)

    # Admin -> apply live.
    # Safety: never allow the last admin to be demoted (lockout protection)
    if target["role"] == "admin" and role != "admin":
        admin_count = db.execute("SELECT COUNT(*) c FROM users WHERE role='admin'").fetchone()["c"]
        if admin_count <= 1:
            return jsonify(ok=False, msg="Cannot change role: this is the only admin account."), 400

    db.execute("UPDATE users SET name=?, phone=?, designation=?, role=?, reports_to=?, region=? WHERE emp_id=?",
               (name, phone, desg, role, reports_to, region, emp_id))
    db.commit()
    return jsonify(ok=True, msg="Employee updated.", applied=True)


@app.route("/api/admin/reset-password", methods=["POST"])
@view_admin_required
def api_admin_reset_password():
    """Set a temporary password for an employee. Admins may reset anyone;
    instructors may reset only LEARNERS (staff) — never an admin or another
    instructor. The reset takes effect immediately and is logged."""
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    new_pw = d.get("new_password") or ""
    if not emp_id or not new_pw:
        return jsonify(ok=False, msg="Missing employee ID or new password."), 400
    if len(new_pw) < 6:
        return jsonify(ok=False, msg="Temporary password must be at least 6 characters."), 400

    db = get_db()
    target = db.execute("SELECT name, role FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if target is None:
        return jsonify(ok=False, msg="Employee not found."), 404

    # instructors can only reset learners, not staff with elevated roles
    _u = current_user()
    if _u["role"] == "instructor" and target["role"] in ("admin", "instructor"):
        return jsonify(ok=False, msg="You can only reset a learner's password. Ask an admin for this one."), 403

    db.execute("UPDATE users SET password_hash=?, must_reset=1 WHERE emp_id=?",
               (generate_password_hash(new_pw), emp_id))
    db.commit()
    log_activity("reset password", "user", target["name"])
    return jsonify(ok=True, msg="Password reset. Share the temporary password with the employee.")


@app.route("/api/admin/set-employment-status", methods=["POST"])
@view_admin_required
def api_admin_set_employment_status():
    """Mark an employee as resigned (blocks login, keeps all history and
    certificates) or reactivate them back to approved if they rejoin.
    Instructors can REQUEST a resign — it goes pending until an admin approves."""
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    action = (d.get("action") or "").strip().lower()   # "resign" or "reactivate"
    if not emp_id or action not in ("resign", "reactivate"):
        return jsonify(ok=False, msg="Missing employee ID or action."), 400

    db = get_db()
    target = db.execute("SELECT emp_id, name, role, status FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if target is None:
        return jsonify(ok=False, msg="Employee not found."), 404

    me = current_user()

    # Instructors can't act directly — they raise a request for admin approval.
    # (Reactivate is an admin-only action; instructors only request resignations.)
    if me["role"] == "instructor":
        if action != "resign":
            return jsonify(ok=False, msg="Only an admin can reactivate an employee."), 403
        if target["role"] == "admin":
            return jsonify(ok=False, msg="Admin accounts can't be marked resigned."), 400
        dup = db.execute(
            "SELECT 1 FROM pending_actions WHERE action_type='resign' AND target_type='user' "
            "AND target_id=? AND status='pending'", (emp_id,)
        ).fetchone()
        if not dup:
            db.execute(
                "INSERT INTO pending_actions (action_type,target_type,target_id,target_label,"
                "requested_by,requested_by_name,status,created_at) "
                "VALUES ('resign','user',?,?,?,?,'pending',?)",
                (emp_id, target["name"], me["emp_id"], me["name"], datetime.utcnow().isoformat())
            )
            db.commit()
        log_activity("requested resignation", "user", target["name"])
        return jsonify(ok=True, msg="Resignation request sent for admin approval.")

    if action == "resign":
        # Don't let an admin resign their own account, or the last active admin.
        if target["emp_id"] == me["emp_id"]:
            return jsonify(ok=False, msg="You can't mark your own account as resigned."), 400
        if target["role"] == "admin":
            other_admins = db.execute(
                "SELECT COUNT(*) AS n FROM users WHERE role='admin' AND status='approved' AND emp_id<>?",
                (emp_id,)
            ).fetchone()["n"]
            if other_admins == 0:
                return jsonify(ok=False, msg="This is the last active admin — reassign admin rights first."), 400
        db.execute("UPDATE users SET status='resigned' WHERE emp_id=?", (emp_id,))
        _close_ojt_for_resigned(db, emp_id)
        _reassign_reports_on_exit(db, emp_id)
        db.commit()
        log_activity("marked resigned", "user", target["name"])
        return jsonify(ok=True, msg=f"{target['name']} marked as resigned. Their history and certificates are kept.")
    else:
        db.execute("UPDATE users SET status='approved' WHERE emp_id=?", (emp_id,))
        _reopen_ojt_for_reactivated(db, emp_id)
        db.commit()
        log_activity("reactivated employee", "user", target["name"])
        return jsonify(ok=True, msg=f"{target['name']} reactivated — they can log in again.")


def _queue_delete_request(target_type, target_id, target_label):
    """Instructor requested a delete. Record it as pending for admin approval
    instead of performing it. Returns True if a request was queued."""
    u = current_user()
    db = get_db()
    # avoid duplicate pending requests for the same target
    dup = db.execute(
        "SELECT 1 FROM pending_actions WHERE action_type='delete' AND target_type=? "
        "AND target_id=? AND status='pending'", (target_type, str(target_id))
    ).fetchone()
    if not dup:
        db.execute(
            "INSERT INTO pending_actions (action_type,target_type,target_id,target_label,"
            "requested_by,requested_by_name,status,created_at) "
            "VALUES ('delete',?,?,?,?,?,'pending',?)",
            (target_type, str(target_id), target_label, u["emp_id"], u["name"],
             datetime.utcnow().isoformat())
        )
        db.commit()
    return True


@app.route("/api/admin/delete-user", methods=["POST"])
@view_admin_required
def api_admin_delete_user():
    """Soft-delete an employee: mark status='deleted' so they are hidden but
    fully recoverable (nothing is destroyed; all history is kept). Admin
    accounts are protected. Instructors can request a delete — it goes pending
    until an admin approves."""
    u = current_user()
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    if not emp_id:
        return jsonify(ok=False, msg="Missing employee ID."), 400

    db = get_db()
    target = db.execute("SELECT * FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if target is None:
        return jsonify(ok=False, msg="Employee not found."), 404
    if target["role"] == "admin":
        return jsonify(ok=False, msg="Admin accounts cannot be deleted here."), 400

    # instructor -> queue for approval instead of deleting
    if u["role"] == "instructor":
        _queue_delete_request("user", emp_id, target["name"])
        log_activity("requested delete", "user", target["name"])
        return jsonify(ok=True, msg="Delete request sent for admin approval.")

    # SOFT delete: hide the person, keep everything. Also close any active OJT
    # so they drop out of follow-up & trainer productivity (same as resign).
    db.execute("UPDATE users SET status='deleted' WHERE emp_id = ?", (emp_id,))
    try:
        _close_ojt_for_resigned(db, emp_id)
    except Exception:
        pass
    _reassign_reports_on_exit(db, emp_id)
    db.commit()
    log_activity("removed employee", "user", target["name"])
    return jsonify(ok=True, msg="Employee removed. You can restore them from the Removed list.")


@app.route("/api/admin/restore-user", methods=["POST"])
@view_admin_required
def api_admin_restore_user():
    """Restore a removed/resigned employee back to active (status='approved').
    All their history is still intact because the row was never destroyed."""
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    if not emp_id:
        return jsonify(ok=False, msg="Missing employee ID."), 400
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if target is None:
        return jsonify(ok=False, msg="Employee not found."), 404
    db.execute("UPDATE users SET status='approved' WHERE emp_id = ?", (emp_id,))
    # reopen any OJT that was auto-closed on remove/resign
    try:
        _reopen_ojt_for_reactivated(db, emp_id)
    except Exception:
        pass
    db.commit()
    log_activity("restored employee", "user", target["name"])
    return jsonify(ok=True, msg="Employee restored to active.")


@app.route("/api/admin/activate-user", methods=["POST"])
@view_admin_required
def api_admin_activate_user():
    """Activate an employee (training complete) so their field tabs (OJT,
    Route Audit, Certificates) unlock. Admins activate directly; instructors
    send a request that an admin must approve."""
    u = current_user()
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    want = 1 if d.get("activated", True) else 0  # allow deactivate too
    if not emp_id:
        return jsonify(ok=False, msg="Missing employee ID."), 400
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if target is None:
        return jsonify(ok=False, msg="Employee not found."), 404

    # instructor -> queue for admin approval instead of applying
    if u["role"] == "instructor":
        import json as _json
        label = target["name"] or emp_id
        # avoid duplicate pending activate requests for the same person
        dup = db.execute(
            "SELECT 1 FROM pending_actions WHERE action_type='activate' AND target_id=? AND status='pending'",
            (emp_id,)
        ).fetchone()
        if not dup:
            db.execute(
                "INSERT INTO pending_actions (action_type,target_type,target_id,target_label,payload,requested_by,requested_by_name,status,created_at) "
                "VALUES ('activate','user',?,?,?,?,?,'pending',?)",
                (emp_id, label, _json.dumps({"activated": want}),
                 u["emp_id"], u["name"], datetime.utcnow().isoformat())
            )
            db.commit()
        log_activity("requested activation", "user", label)
        return jsonify(ok=True, applied=False, msg="Activation request sent for admin approval.")

    db.execute("UPDATE users SET activated=? WHERE emp_id=?", (want, emp_id))
    db.commit()
    log_activity("activated employee" if want else "deactivated employee", "user", target["name"])
    return jsonify(ok=True, applied=True,
                   msg="Employee activated." if want else "Employee deactivated.")


@app.route("/api/admin/resign-user", methods=["POST"])
@view_admin_required
def api_admin_resign_user():
    """Mark an employee as resigned (also used to convert a mistaken delete
    into a proper resignation). Closes their OJT."""
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    if not emp_id:
        return jsonify(ok=False, msg="Missing employee ID."), 400
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if target is None:
        return jsonify(ok=False, msg="Employee not found."), 404
    if target["role"] == "admin":
        return jsonify(ok=False, msg="Admin accounts cannot be changed here."), 400
    db.execute("UPDATE users SET status='resigned' WHERE emp_id = ?", (emp_id,))
    try:
        _close_ojt_for_resigned(db, emp_id)
    except Exception:
        pass
    _reassign_reports_on_exit(db, emp_id)
    db.commit()
    log_activity("marked resigned", "user", target["name"])
    return jsonify(ok=True, msg="Employee marked as resigned.")


@app.route("/api/admin/purge-user", methods=["POST"])
@admin_required
def api_admin_purge_user():
    """PERMANENTLY delete an employee and their scores. Admin-only, last resort.
    This cannot be undone — use the soft delete (remove) for normal cases."""
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    confirm = d.get("confirm")
    if not emp_id:
        return jsonify(ok=False, msg="Missing employee ID."), 400
    if confirm != emp_id:
        return jsonify(ok=False, msg="Confirmation did not match."), 400
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
    if target is None:
        return jsonify(ok=False, msg="Employee not found."), 404
    if target["role"] == "admin":
        return jsonify(ok=False, msg="Admin accounts cannot be deleted."), 400
    db.execute("DELETE FROM users WHERE emp_id = ?", (emp_id,))
    db.execute("DELETE FROM scores WHERE emp_id = ?", (emp_id,))
    db.commit()
    log_activity("permanently deleted employee", "user", target["name"])
    return jsonify(ok=True, msg="Employee permanently deleted.")


# ---------- SETTINGS: team overview, admins/instructors, quick add, backup ----------
@app.route("/api/admin/team-overview")
@view_admin_required
def api_admin_team_overview():
    db = get_db()
    def cnt(q, *a): return db.execute(q, a).fetchone()["c"]
    total = cnt("SELECT COUNT(*) c FROM users")
    learners = cnt("SELECT COUNT(*) c FROM users WHERE role='staff'")
    instructors = cnt("SELECT COUNT(*) c FROM users WHERE role='instructor'")
    admins = cnt("SELECT COUNT(*) c FROM users WHERE role='admin'")
    pending = cnt("SELECT COUNT(*) c FROM users WHERE status='pending'")
    admin_rows = db.execute("SELECT emp_id,name,designation,status FROM users WHERE role='admin' ORDER BY name").fetchall()
    inst_rows = db.execute("SELECT emp_id,name,designation,status FROM users WHERE role='instructor' ORDER BY name").fetchall()
    return jsonify(ok=True,
                   counts={"total": total, "learners": learners, "instructors": instructors,
                           "admins": admins, "pending": pending},
                   admins=[dict(r) for r in admin_rows],
                   instructors=[dict(r) for r in inst_rows])


@app.route("/api/admin/quick-add-user", methods=["POST"])
@view_admin_required
def api_admin_quick_add_user():
    """Add a single user directly (name, emp_id, phone, designation, role, password).
    Admins can add directly. Instructors CAN add too, but the new employee is
    always 'pending' until an admin approves them (approval workflow)."""
    u = current_user()
    is_instructor = (u["role"] == "instructor")

    d = request.get_json(force=True)
    name = (d.get("name") or "").strip()
    emp_id = (d.get("emp_id") or "").strip()
    phone = (d.get("phone") or "").strip()
    desg = (d.get("designation") or "").strip()
    role = (d.get("role") or "staff").strip()
    pw = d.get("password") or ""
    auto_approve = d.get("auto_approve", True)
    reports_to = (d.get("reports_to") or "").strip() or None
    region = (d.get("region") or "").strip() or None

    if not name or not emp_id:
        return jsonify(ok=False, msg="Name and Employee ID are required."), 400
    if role not in VALID_ROLES:
        role = "staff"
    # instructors may not create admins or other instructors — only learners
    if is_instructor and role != "staff":
        role = "staff"
    if not pw:
        pw = "Golisoda@123"
    if len(pw) < 6:
        return jsonify(ok=False, msg="Password must be at least 6 characters."), 400

    db = get_db()
    if db.execute("SELECT 1 FROM users WHERE emp_id=?", (emp_id,)).fetchone():
        return jsonify(ok=False, msg="This Employee ID already exists."), 400

    # validate reports_to: must be an existing, non-self employee (else ignore it)
    if reports_to:
        if reports_to == emp_id:
            reports_to = None
        elif not db.execute("SELECT 1 FROM users WHERE emp_id=?", (reports_to,)).fetchone():
            reports_to = None

    # instructor-added users are ALWAYS pending, regardless of the checkbox
    if is_instructor:
        status = "pending"
    else:
        status = "approved" if auto_approve else "pending"
    must_reset = 1 if pw == "Golisoda@123" else 0
    added_by = u["emp_id"] if is_instructor else None
    db.execute(
        "INSERT INTO users (emp_id,name,phone,designation,password_hash,status,role,created_at,must_reset,added_by,reports_to,region) "
        "VALUES (?,?,?,?,?,?,?,?,?,?,?,?)",
        (emp_id, name, phone, desg, generate_password_hash(pw), status, role,
         datetime.utcnow().isoformat(), must_reset, added_by, reports_to, region)
    )
    db.commit()
    if is_instructor:
        log_activity("added employee (pending)", "user", name)
        return jsonify(ok=True, msg=f"{name} added — pending admin approval.")
    log_activity("added employee", "user", f"{name} ({role})")
    return jsonify(ok=True, msg=f"{name} added as {role}.")


@app.route("/api/admin/set-admin", methods=["POST"])
@admin_required
def api_admin_set_admin():
    """Promote a user to admin, or remove admin rights (back to staff)."""
    d = request.get_json(force=True)
    emp_id = (d.get("emp_id") or "").strip()
    make_admin = d.get("make_admin", True)
    db = get_db()
    target = db.execute("SELECT * FROM users WHERE emp_id=?", (emp_id,)).fetchone()
    if not target:
        return jsonify(ok=False, msg="User not found."), 404
    if not make_admin and target["role"] == "admin":
        admin_count = db.execute("SELECT COUNT(*) c FROM users WHERE role='admin'").fetchone()["c"]
        if admin_count <= 1:
            return jsonify(ok=False, msg="Cannot remove the only admin."), 400
    new_role = "admin" if make_admin else "staff"
    db.execute("UPDATE users SET role=?, status='approved' WHERE emp_id=?", (new_role, emp_id))
    db.commit()
    return jsonify(ok=True, msg=("Now an admin." if make_admin else "Admin rights removed."))


@app.route("/api/admin/export-data")
@view_admin_required
def api_admin_export_data():
    """Export all users + scores + assessment results as a single CSV (backup)."""
    db = get_db()
    out = io.StringIO()
    w = csv.writer(out)

    w.writerow(["=== EMPLOYEES ==="])
    w.writerow(["emp_id", "name", "phone", "designation", "role", "status", "created_at", "last_login"])
    for u in db.execute("SELECT emp_id,name,phone,designation,role,status,created_at,last_login FROM users ORDER BY name").fetchall():
        w.writerow([u["emp_id"], u["name"], u["phone"], u["designation"], u["role"], u["status"], u["created_at"], u["last_login"]])

    w.writerow([])
    w.writerow(["=== MODULE QUIZ SCORES ==="])
    w.writerow(["emp_id", "module_id", "percent", "passed", "taken_at"])
    for s in db.execute("SELECT emp_id,module_id,percent,passed,taken_at FROM scores ORDER BY taken_at").fetchall():
        w.writerow([s["emp_id"], s["module_id"], s["percent"], s["passed"], s["taken_at"]])

    w.writerow([])
    w.writerow(["=== ASSESSMENT RESULTS ==="])
    w.writerow(["emp_id", "assessment_id", "percent", "passed", "taken_at"])
    for r in db.execute("SELECT emp_id,assessment_id,percent,passed,taken_at FROM assessment_results ORDER BY taken_at").fetchall():
        w.writerow([r["emp_id"], r["assessment_id"], r["percent"], r["passed"], r["taken_at"]])

    from flask import Response
    csv_data = out.getvalue()
    fname = "golisoda_backup_" + datetime.utcnow().strftime("%Y%m%d_%H%M") + ".csv"
    return Response(csv_data, mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename={fname}"})


@app.route("/api/admin/enrolment-report.xlsx")
@view_admin_required
def api_admin_enrolment_report_xlsx():
    """Simple one-sheet report: every person and the date they were enrolled
    (account created), with designation, status, role and last login."""
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
    except Exception:
        return jsonify(ok=False, msg="Excel export not available."), 500

    db = get_db()
    rows = db.execute(
        "SELECT emp_id, name, designation, role, status, created_at, last_login "
        "FROM users ORDER BY created_at, name"
    ).fetchall()

    def _fmt_date(iso):
        if not iso:
            return ""
        try:
            return datetime.fromisoformat(iso.replace("Z", "")).strftime("%d %b %Y")
        except Exception:
            return iso
    def _fmt_dt(iso):
        if not iso:
            return "Never"
        try:
            return datetime.fromisoformat(iso.replace("Z", "")).strftime("%d %b %Y, %I:%M %p")
        except Exception:
            return iso

    wb = Workbook()
    ws = wb.active
    ws.title = "Enrolment"
    ws.append(["Mr. Golisoda Training — Enrolment Report"])
    ws["A1"].font = Font(bold=True, size=14)
    ws.append([f"Generated {datetime.utcnow().strftime('%d %b %Y')}   ·   {len(rows)} people"])
    ws.append([])

    header = ["Name", "Emp ID", "Designation", "Role", "Status", "Enrolled Date", "Last Login"]
    ws.append(header)
    blue = PatternFill("solid", fgColor="00AEEF")
    boldw = Font(bold=True, color="FFFFFF")
    for c in ws[4]:
        c.font = boldw
        c.fill = blue

    for u in rows:
        ws.append([
            u["name"] or "",
            u["emp_id"] or "",
            u["designation"] or "",
            (u["role"] or "").title(),
            (u["status"] or "").title(),
            _fmt_date(u["created_at"]),
            _fmt_dt(u["last_login"]),
        ])

    for i, wdt in enumerate([24, 12, 18, 12, 12, 16, 22], start=1):
        ws.column_dimensions[chr(64 + i)].width = wdt

    from flask import Response
    bio = io.BytesIO(); wb.save(bio); bio.seek(0)
    fname = f"MRGOLISODA_Enrolment_Report_{datetime.utcnow().strftime('%Y%m%d')}.xlsx"
    return Response(bio.getvalue(),
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": f'attachment; filename="{fname}"'})


@app.route("/api/admin/bulk-add", methods=["POST"])
@view_admin_required
def api_admin_bulk_add():
    """Bulk add employees from CSV text.
    Expected columns: name, emp_id, phone, designation, password (optional).
    If password missing, a default is set and must_reset flagged.
    Admins may auto-approve; instructor uploads always land as PENDING for
    admin approval (same as a single instructor-added employee)."""
    d = request.get_json(force=True)
    csv_text = d.get("csv") or ""
    _u = current_user()
    me = _u["emp_id"]
    # instructors never auto-approve — every row waits for admin approval
    if _u["role"] == "instructor":
        default_status = "pending"
    else:
        default_status = "approved" if d.get("auto_approve") else "pending"
    if not csv_text.strip():
        return jsonify(ok=False, msg="No CSV content received."), 400

    db = get_db()
    reader = csv.DictReader(io.StringIO(csv_text))
    added, skipped, errors = 0, 0, []

    def _cellu(v):
        if v is None:
            return ""
        if isinstance(v, (list, tuple)):
            v = " ".join(str(x) for x in v if x is not None)
        return str(v).strip()

    for i, raw in enumerate(reader, start=2):
        row = { (_cellu(k)).lower(): _cellu(v) for k, v in raw.items() if k is not None }
        name = row.get("name", "")
        emp_id = row.get("emp_id") or row.get("employee_id") or row.get("emp id", "")
        phone = row.get("phone", "")
        desg = row.get("designation") or row.get("role_title", "")
        pw = row.get("password", "") or "Golisoda@123"

        if not name or not emp_id:
            errors.append(f"Row {i}: missing name or emp_id")
            continue
        exists = db.execute("SELECT 1 FROM users WHERE emp_id = ?", (emp_id,)).fetchone()
        if exists:
            skipped += 1
            continue
        db.execute(
            "INSERT INTO users (emp_id,name,phone,designation,password_hash,status,role,created_at,must_reset,added_by) "
            "VALUES (?,?,?,?,?,?,?,?,?,?)",
            (emp_id, name, phone, desg, generate_password_hash(pw),
             default_status, "staff", datetime.utcnow().isoformat(), 1, me)
        )
        added += 1

    db.commit()
    if _u["role"] == "instructor":
        tail = f"Added {added} for admin approval, skipped {skipped} (already existed)."
    else:
        tail = f"Added {added}, skipped {skipped} (already existed)."
    return jsonify(ok=True, added=added, skipped=skipped, errors=errors, msg=tail)


# ===============================================================
#  NEW — DELIVERY 3: Assessment Engine
# ===============================================================
import random as _random

FALLBACK_ROLES = ["BDE", "BDM", "State Head", "RSM", "NSM", "Corporate", "Back Office"]


def get_role_choices():
    """Designations, read live from the database so admins can add their own."""
    try:
        rows = get_db().execute(
            "SELECT name FROM designations ORDER BY sort_order, name"
        ).fetchall()
        return [r["name"] for r in rows] or FALLBACK_ROLES
    except Exception:
        return FALLBACK_ROLES


def _user_role_label(u):
    """Map a user to the assessment role label using their designation."""
    return (u["designation"] or "").strip()


def _assessment_allowed_for(assessment, u):
    """Check if this user may take this assessment based on roles field."""
    # Instructors and admins are learning the whole system — show them everything.
    try:
        if u and u["role"] in ("admin", "instructor"):
            return True
    except Exception:
        pass
    roles = (assessment["roles"] or "all").strip().lower()
    if roles in ("", "all"):
        return True
    desg = (_user_role_label(u) or "").lower()
    allowed = [r.strip().lower() for r in roles.split(",")]
    return any(a and a in desg for a in allowed)


def _roles_match_designation(roles_field, designation):
    """True if a user's designation matches a roles field (comma list or 'all')."""
    roles = (roles_field or "all").strip().lower()
    if roles in ("", "all"):
        return True
    desg = (designation or "").strip().lower()
    allowed = [r.strip().lower() for r in roles.split(",")]
    return any(a and a in desg for a in allowed)


def _training_complete(db, user):
    """True when this learner has finished ALL training assigned to their role:
    every live induction + training module completed AND every active
    assessment for their role passed. This is what auto-unlocks the field tabs
    (Certificates / My OJT / Route Audit) — no manual activation needed.

    Admins/instructors are never gated, so they always count as complete.
    If there is simply no content assigned to the role yet, we do NOT unlock
    (nothing to complete means training hasn't happened)."""
    try:
        if user is None:
            return False
        if user["role"] in ("admin", "instructor"):
            return True
        emp = user["emp_id"]
        desg = user["designation"]

        mods = db.execute(
            "SELECT id, kind, roles FROM content_modules "
            "WHERE kind IN ('induction','training') AND status='live'"
        ).fetchall()
        assess = db.execute(
            "SELECT id, roles FROM assessments WHERE active=1"
        ).fetchall()

        req_modules = [m["id"] for m in mods
                       if _roles_match_designation(m["roles"], desg)]
        req_assess = [a["id"] for a in assess
                      if _roles_match_designation(a["roles"], desg)]

        # nothing assigned yet → not complete (stay locked)
        if not req_modules and not req_assess:
            return False

        done = {r["module_id"] for r in db.execute(
            "SELECT module_id FROM module_completions WHERE emp_id=?", (emp,)
        ).fetchall()}
        passed = {r["assessment_id"] for r in db.execute(
            "SELECT assessment_id FROM assessment_results WHERE emp_id=? AND passed=1",
            (emp,)
        ).fetchall()}

        modules_ok = all(mid in done for mid in req_modules)
        assess_ok = all(aid in passed for aid in req_assess)
        return modules_ok and assess_ok
    except Exception:
        # on any error, do not silently unlock — fall back to locked
        return False


@app.route("/api/admin/cert-expiry")
@view_admin_required
def api_admin_cert_expiry():
    """Every issued track certificate with its expiry status, so the training
    team can see who is due for re-certification. Grouped: expired first,
    then expiring soon, then valid. Only tracks with a validity period appear."""
    db = get_db()
    try:
        rows = db.execute(
            "SELECT ic.emp_id, ic.cert_name, ic.issued_at, ct.valid_months, "
            "       u.name AS emp_name, u.designation "
            "FROM issued_certificates ic "
            "LEFT JOIN certificate_tracks ct ON ct.id = ic.track_id "
            "LEFT JOIN users u ON u.emp_id = ic.emp_id "
            "ORDER BY ic.issued_at DESC"
        ).fetchall()
    except Exception:
        rows = []

    expired, expiring, valid = [], [], []
    for r in rows:
        vm = None
        try:
            vm = r["valid_months"]
        except Exception:
            vm = None
        if not vm:
            continue  # no validity set → doesn't expire → skip
        state, expiry_date, days_left = _expiry_state(r["issued_at"], vm)
        if state is None:
            continue
        item = {
            "emp_id": r["emp_id"], "name": r["emp_name"] or r["emp_id"],
            "designation": r["designation"] or "",
            "cert_name": r["cert_name"], "expiry_date": expiry_date,
            "days_left": days_left, "state": state
        }
        if state == "expired":
            expired.append(item)
        elif state == "expiring":
            expiring.append(item)
        else:
            valid.append(item)

    expired.sort(key=lambda x: x["days_left"])          # most overdue first
    expiring.sort(key=lambda x: x["days_left"])          # soonest first
    return jsonify(ok=True, expired=expired, expiring=expiring, valid=valid,
                   counts={"expired": len(expired), "expiring": len(expiring), "valid": len(valid)})


@app.route("/api/admin/completion-by-person")
@view_admin_required
def api_admin_completion_by_person():
    """Per-employee pending counts, grouped by designation (for the folders view).
    For each approved learner: how many induction/training modules and
    assessments they still have pending, matched to their designation."""
    db = get_db()
    learners = db.execute(
        "SELECT emp_id, name, designation FROM users "
        "WHERE status='approved' AND role='staff' ORDER BY designation, name"
    ).fetchall()

    ind = db.execute("SELECT id, roles FROM content_modules WHERE kind='induction' AND status='live'").fetchall()
    trn = db.execute("SELECT id, roles FROM content_modules WHERE kind='training' AND status='live'").fetchall()
    ass = db.execute("SELECT id, roles FROM assessments WHERE active=1").fetchall()
    vids = db.execute("SELECT id, roles FROM videos WHERE status='live'").fetchall()

    comp = {}
    for c in db.execute("SELECT module_id, emp_id FROM module_completions").fetchall():
        comp.setdefault(c["emp_id"], set()).add(c["module_id"])
    passed = {}
    for pr in db.execute("SELECT assessment_id, emp_id FROM assessment_results WHERE passed=1").fetchall():
        passed.setdefault(pr["emp_id"], set()).add(pr["assessment_id"])
    vwatch = {}
    for w in db.execute("SELECT video_id, emp_id FROM video_completions").fetchall():
        vwatch.setdefault(w["emp_id"], set()).add(w["video_id"])

    # start every known designation as an empty folder, so all of them show
    groups = {}
    try:
        for dr in db.execute("SELECT name FROM designations ORDER BY sort_order, name").fetchall():
            groups[dr["name"]] = []
    except Exception:
        pass

    for u in learners:
        desg = (u["designation"] or "").strip() or "No designation"
        mine_i = [m for m in ind if _roles_match_designation(m["roles"], u["designation"])]
        mine_t = [m for m in trn if _roles_match_designation(m["roles"], u["designation"])]
        mine_a = [a for a in ass if _roles_match_designation(a["roles"], u["designation"])]
        mine_v = [v for v in vids if _roles_match_designation(v["roles"], u["designation"])]
        done = comp.get(u["emp_id"], set())
        pa = passed.get(u["emp_id"], set())
        vw = vwatch.get(u["emp_id"], set())
        pi = sum(1 for m in mine_i if m["id"] not in done)
        pt = sum(1 for m in mine_t if m["id"] not in done)
        pas = sum(1 for a in mine_a if a["id"] not in pa)
        pv = sum(1 for v in mine_v if v["id"] not in vw)
        total_pending = pi + pt + pas + pv
        total_items = len(mine_i) + len(mine_t) + len(mine_a) + len(mine_v)
        groups.setdefault(desg, []).append({
            "name": u["name"], "emp_id": u["emp_id"],
            "induction_pending": pi, "training_pending": pt,
            "assess_pending": pas, "video_pending": pv,
            "total_pending": total_pending, "total_items": total_items
        })

    out = []
    for desg, people in groups.items():
        pending_people = sum(1 for p in people if p["total_pending"] > 0)
        out.append({"designation": desg, "count": len(people),
                    "pending_people": pending_people, "people": people})
    return jsonify(ok=True, groups=out, total_learners=len(learners))


@app.route("/api/admin/completion-report")
@view_admin_required
def api_admin_completion_report():
    """For every assessment and training/induction module, show enrolled /
    completed / pending counts + the list of people who haven't done it.
    Enrolled = approved learners whose designation matches the item's roles.
    Assessment completed = passed (score >= pass mark).
    Module completed = has a module_completions record."""
    db = get_db()

    # all approved learners (staff role)
    learners = db.execute(
        "SELECT emp_id, name, designation FROM users "
        "WHERE status='approved' AND role='staff'"
    ).fetchall()

    # ---- ASSESSMENTS ----
    assessments = db.execute("SELECT * FROM assessments ORDER BY roles, title").fetchall()
    # who passed which assessment
    passed_rows = db.execute(
        "SELECT DISTINCT assessment_id, emp_id FROM assessment_results WHERE passed=1"
    ).fetchall()
    passed_set = {(r["assessment_id"], r["emp_id"]) for r in passed_rows}

    assess_report = []
    for a in assessments:
        enrolled = [u for u in learners if _roles_match_designation(a["roles"], u["designation"])]
        done, pending = [], []
        for u in enrolled:
            if (a["id"], u["emp_id"]) in passed_set:
                done.append(u)
            else:
                pending.append(u)
        assess_report.append({
            "id": a["id"], "title": a["title"], "roles": a["roles"],
            "enrolled": len(enrolled), "completed": len(done), "pending": len(pending),
            "pending_people": [{"name": p["name"], "emp_id": p["emp_id"],
                                "designation": p["designation"]} for p in pending]
        })

    # ---- MODULES (induction + training) ----
    modules = db.execute(
        "SELECT * FROM content_modules WHERE status='live' ORDER BY kind, sort_order, id"
    ).fetchall()
    comp_rows = db.execute("SELECT DISTINCT module_id, emp_id FROM module_completions").fetchall()
    comp_set = {(r["module_id"], r["emp_id"]) for r in comp_rows}

    module_report = []
    for m in modules:
        enrolled = [u for u in learners if _roles_match_designation(m["roles"], u["designation"])]
        done, pending = [], []
        for u in enrolled:
            if (m["id"], u["emp_id"]) in comp_set:
                done.append(u)
            else:
                pending.append(u)
        module_report.append({
            "id": m["id"], "title": m["title"], "kind": m["kind"], "roles": m["roles"],
            "enrolled": len(enrolled), "completed": len(done), "pending": len(pending),
            "pending_people": [{"name": p["name"], "emp_id": p["emp_id"],
                                "designation": p["designation"]} for p in pending]
        })

    return jsonify(ok=True, assessments=assess_report, modules=module_report,
                   total_learners=len(learners))


@app.route("/api/admin/completion-report.csv")
@view_admin_required
def api_admin_completion_report_csv():
    """Download the completion report as CSV."""
    # rebuild the same data
    import json as _json
    from flask import Response
    with app.test_request_context():
        pass
    db = get_db()
    learners = db.execute(
        "SELECT emp_id, name, designation FROM users WHERE status='approved' AND role='staff'"
    ).fetchall()
    passed_set = {(r["assessment_id"], r["emp_id"]) for r in db.execute(
        "SELECT DISTINCT assessment_id, emp_id FROM assessment_results WHERE passed=1").fetchall()}
    comp_set = {(r["module_id"], r["emp_id"]) for r in db.execute(
        "SELECT DISTINCT module_id, emp_id FROM module_completions").fetchall()}

    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["Type", "Title", "Roles", "Enrolled", "Completed", "Pending", "Pending People (name - id)"])

    for a in db.execute("SELECT * FROM assessments ORDER BY roles, title").fetchall():
        enrolled = [u for u in learners if _roles_match_designation(a["roles"], u["designation"])]
        pending = [u for u in enrolled if (a["id"], u["emp_id"]) not in passed_set]
        names = "; ".join(f"{p['name']} - {p['emp_id']}" for p in pending)
        w.writerow(["Assessment", a["title"], a["roles"], len(enrolled),
                    len(enrolled) - len(pending), len(pending), names])

    for m in db.execute("SELECT * FROM content_modules WHERE status='live' ORDER BY kind, sort_order, id").fetchall():
        enrolled = [u for u in learners if _roles_match_designation(m["roles"], u["designation"])]
        pending = [u for u in enrolled if (m["id"], u["emp_id"]) not in comp_set]
        names = "; ".join(f"{p['name']} - {p['emp_id']}" for p in pending)
        w.writerow([f"Module ({m['kind']})", m["title"], m["roles"], len(enrolled),
                    len(enrolled) - len(pending), len(pending), names])

    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="completion_report.csv"'})


@app.route("/api/admin/completion-report.xlsx")
@view_admin_required
def api_admin_completion_report_xlsx():
    """Download the completion report as Excel."""
    from flask import Response
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill
    except Exception:
        return jsonify(ok=False, msg="Excel export not available."), 500

    db = get_db()
    learners = db.execute(
        "SELECT emp_id, name, designation FROM users WHERE status='approved' AND role='staff'"
    ).fetchall()
    passed_set = {(r["assessment_id"], r["emp_id"]) for r in db.execute(
        "SELECT DISTINCT assessment_id, emp_id FROM assessment_results WHERE passed=1").fetchall()}
    comp_set = {(r["module_id"], r["emp_id"]) for r in db.execute(
        "SELECT DISTINCT module_id, emp_id FROM module_completions").fetchall()}

    wb = Workbook()
    hdr_fill = PatternFill("solid", fgColor="00AEEF")

    def _fill_sheet(ws, rows_source, is_assessment):
        ws.append(["Title", "Roles", "Enrolled", "Completed", "Pending", "Pending People"])
        for c in ws[1]:
            c.font = Font(bold=True, color="FFFFFF"); c.fill = hdr_fill
        for it in rows_source:
            enrolled = [u for u in learners if _roles_match_designation(it["roles"], u["designation"])]
            key_set = passed_set if is_assessment else comp_set
            pending = [u for u in enrolled if (it["id"], u["emp_id"]) not in key_set]
            names = "; ".join(f"{p['name']} ({p['emp_id']})" for p in pending)
            ws.append([it["title"], it["roles"], len(enrolled),
                       len(enrolled) - len(pending), len(pending), names])
        for i, wdt in enumerate([34, 20, 10, 11, 9, 60], start=1):
            ws.column_dimensions[chr(64 + i)].width = wdt

    ws1 = wb.active; ws1.title = "Assessments"
    _fill_sheet(ws1, db.execute("SELECT * FROM assessments ORDER BY roles, title").fetchall(), True)

    ws2 = wb.create_sheet("Modules")
    _fill_sheet(ws2, db.execute("SELECT * FROM content_modules WHERE status='live' ORDER BY kind, sort_order, id").fetchall(), False)

    bio = io.BytesIO(); wb.save(bio); bio.seek(0)
    return Response(bio.getvalue(),
                    mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                    headers={"Content-Disposition": 'attachment; filename="completion_report.xlsx"'})


def _designation_usage(name):
    """How many employees and items currently use this designation."""
    db = get_db()
    low = (name or "").strip().lower()
    emp = db.execute(
        "SELECT COUNT(*) c FROM users WHERE LOWER(TRIM(designation)) = ?", (low,)
    ).fetchone()["c"]

    def _count(table):
        n = 0
        for r in db.execute(f"SELECT roles FROM {table}").fetchall():
            parts = [p.strip().lower() for p in (r["roles"] or "").split(",")]
            if low in parts:
                n += 1
        return n

    return {"employees": emp,
            "assessments": _count("assessments"),
            "modules": _count("content_modules")}


@app.route("/api/admin/designations")
@view_admin_required
def api_admin_designations():
    """List designations with how many employees/items use each."""
    db = get_db()
    rows = db.execute("SELECT * FROM designations ORDER BY sort_order, name").fetchall()
    out = []
    for r in rows:
        u = _designation_usage(r["name"])
        out.append({"id": r["id"], "name": r["name"], **u})
    return jsonify(ok=True, designations=out)


@app.route("/api/admin/save-designation", methods=["POST"])
@view_admin_required
def api_admin_save_designation():
    """Add a new designation, or rename an existing one.
    A rename cascades: every employee on the old name is updated, and the
    old name is swapped inside assessment/module role lists.
    Instructor changes are queued for admin approval (nothing changes until
    approved)."""
    d = request.get_json(force=True)
    did = d.get("id")
    name = (d.get("name") or "").strip()
    if not name:
        return jsonify(ok=False, msg="Please enter a designation name.")

    db = get_db()
    clash = db.execute(
        "SELECT id FROM designations WHERE LOWER(name) = ? AND id != ?",
        (name.lower(), did or -1)
    ).fetchone()
    if clash:
        return jsonify(ok=False, msg=f'"{name}" already exists.')

    # instructor -> queue for admin approval instead of applying
    _u = current_user()
    if _u["role"] == "instructor":
        import json as _json
        old_name = ""
        if did:
            o = db.execute("SELECT name FROM designations WHERE id=?", (did,)).fetchone()
            old_name = (o["name"] if o else "")
        op = "rename" if did else "add"
        payload = _json.dumps({"op": op, "id": did, "name": name, "old_name": old_name})
        label = (f'Rename "{old_name}" → "{name}"' if did else f'Add "{name}"')
        db.execute(
            "INSERT INTO pending_actions (action_type, target_type, target_id, target_label, "
            "payload, requested_by, requested_by_name, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            ("designation_change", "designation", str(did or ""), label,
             payload, _u["emp_id"], _u["name"], "pending", datetime.utcnow().isoformat()))
        db.commit()
        return jsonify(ok=True, queued=True, msg="Sent for admin approval.")

    if did:
        old = db.execute("SELECT name FROM designations WHERE id=?", (did,)).fetchone()
        if not old:
            return jsonify(ok=False, msg="Designation not found.")
        old_name = old["name"]
        db.execute("UPDATE designations SET name=? WHERE id=?", (name, did))

        moved = 0
        if old_name.strip().lower() != name.strip().lower():
            # 1) every employee carrying the old designation
            cur = db.execute(
                "UPDATE users SET designation=? WHERE LOWER(TRIM(designation))=?",
                (name, old_name.strip().lower())
            )
            moved = cur.rowcount if hasattr(cur, "rowcount") else 0

            # 2) the old name inside comma-separated role lists
            for table in ("assessments", "content_modules", "certificate_tracks"):
                try:
                    for r in db.execute(f"SELECT id, roles FROM {table}").fetchall():
                        parts = [p.strip() for p in (r["roles"] or "").split(",")]
                        if any(p.lower() == old_name.strip().lower() for p in parts):
                            new_parts = [name if p.lower() == old_name.strip().lower() else p
                                         for p in parts if p]
                            db.execute(f"UPDATE {table} SET roles=? WHERE id=?",
                                       (",".join(new_parts), r["id"]))
                except Exception:
                    pass  # table may not have a roles column

        db.commit()
        msg = f'Renamed to "{name}".'
        if moved:
            msg += f" {moved} employee(s) updated."
        return jsonify(ok=True, msg=msg)

    nxt = db.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM designations").fetchone()["n"]
    db.execute("INSERT INTO designations (name, sort_order, created_at) VALUES (?,?,?)",
               (name, nxt, datetime.utcnow().isoformat()))
    db.commit()
    return jsonify(ok=True, msg=f'"{name}" added.')


@app.route("/api/admin/delete-designation", methods=["POST"])
@view_admin_required
def api_admin_delete_designation():
    """Delete a designation. Reports usage first unless force=true.
    Instructor deletes are queued for admin approval."""
    d = request.get_json(force=True)
    did = d.get("id")
    force = bool(d.get("force"))

    db = get_db()
    row = db.execute("SELECT name FROM designations WHERE id=?", (did,)).fetchone()
    if not row:
        return jsonify(ok=False, msg="Designation not found.")

    use = _designation_usage(row["name"])
    total = use["employees"] + use["assessments"] + use["modules"]
    if total and not force:
        bits = []
        if use["employees"]:
            bits.append(f"{use['employees']} employee(s)")
        if use["assessments"]:
            bits.append(f"{use['assessments']} assessment(s)")
        if use["modules"]:
            bits.append(f"{use['modules']} module(s)")
        return jsonify(ok=False, in_use=True, usage=use,
                       msg=f'"{row["name"]}" is being used by ' + ", ".join(bits) +
                           ". Rename it instead, or confirm to delete it anyway.")

    # instructor -> queue for admin approval instead of deleting
    _u = current_user()
    if _u["role"] == "instructor":
        import json as _json
        payload = _json.dumps({"op": "delete", "id": did, "name": row["name"]})
        db.execute(
            "INSERT INTO pending_actions (action_type, target_type, target_id, target_label, "
            "payload, requested_by, requested_by_name, status, created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?)",
            ("designation_change", "designation", str(did or ""), f'Delete "{row["name"]}"',
             payload, _u["emp_id"], _u["name"], "pending", datetime.utcnow().isoformat()))
        db.commit()
        return jsonify(ok=True, queued=True, msg="Delete sent for admin approval.")

    db.execute("DELETE FROM designations WHERE id=?", (did,))
    db.commit()
    return jsonify(ok=True, msg=f'"{row["name"]}" deleted.')


@app.route("/api/admin/assessments")
@view_admin_required
def api_admin_assessments():
    """List all assessments with question counts and attempt counts."""
    db = get_db()
    rows = db.execute("SELECT * FROM assessments ORDER BY created_at DESC").fetchall()
    out = []
    for a in rows:
        qn = db.execute("SELECT COUNT(*) c FROM questions WHERE assessment_id=?", (a["id"],)).fetchone()["c"]
        at = db.execute("SELECT COUNT(*) c FROM assessment_results WHERE assessment_id=?", (a["id"],)).fetchone()["c"]
        d = dict(a); d["question_count"] = qn; d["attempt_count"] = at
        out.append(d)
    return jsonify(ok=True, assessments=out, role_choices=get_role_choices())


@app.route("/api/admin/create-assessment", methods=["POST"])
@view_admin_required
def api_admin_create_assessment():
    """Create an assessment and load its question pool from CSV."""
    d = request.get_json(force=True)
    title = (d.get("title") or "").strip()
    desc = (d.get("description") or "").strip()
    roles = (d.get("roles") or "all").strip() or "all"
    csv_text = d.get("csv") or ""
    try:
        num_q = int(d.get("num_questions") or 10)
    except (ValueError, TypeError):
        num_q = 10
    try:
        pass_pct = int(d.get("pass_percent") or 90)
    except (ValueError, TypeError):
        pass_pct = 90
    if pass_pct < 90:
        pass_pct = 90  # enforce the "serious" minimum
    if pass_pct > 100:
        pass_pct = 100
    try:
        time_limit = int(d.get("time_limit") or 0)
    except (ValueError, TypeError):
        time_limit = 0

    if not title:
        return jsonify(ok=False, msg="Please give the assessment a title."), 400
    if not csv_text.strip():
        return jsonify(ok=False, msg="Please paste the question CSV."), 400

    # Parse questions
    reader = csv.DictReader(io.StringIO(csv_text))
    parsed, errors = [], []

    def _cell(v):
        # DictReader hands back a LIST for surplus columns (extra commas in a row)
        # and None for missing ones — coerce both to a clean string so a slightly
        # malformed CSV never crashes the whole upload.
        if v is None:
            return ""
        if isinstance(v, (list, tuple)):
            v = " ".join(str(x) for x in v if x is not None)
        return str(v).strip()

    for i, raw in enumerate(reader, start=2):
        row = {(_cell(k)).lower(): _cell(v) for k, v in raw.items() if k is not None}
        q = row.get("question", "")
        a = row.get("option_a") or row.get("opt_a") or row.get("a", "")
        b = row.get("option_b") or row.get("opt_b") or row.get("b", "")
        cc = row.get("option_c") or row.get("opt_c") or row.get("c", "")
        dd = row.get("option_d") or row.get("opt_d") or row.get("d", "")
        correct = (row.get("correct") or row.get("answer") or "").strip().upper()
        cat = row.get("category", "")
        if not q or not a or not b:
            errors.append(f"Row {i}: missing question or options A/B")
            continue
        if correct not in ("A", "B", "C", "D"):
            errors.append(f"Row {i}: 'correct' must be A, B, C, or D (got '{correct}')")
            continue
        if correct == "C" and not cc:
            errors.append(f"Row {i}: correct is C but option C is empty")
            continue
        if correct == "D" and not dd:
            errors.append(f"Row {i}: correct is D but option D is empty")
            continue
        parsed.append((q, a, b, cc, dd, correct, cat))

    if not parsed:
        return jsonify(ok=False, msg="No valid questions found.", errors=errors), 400

    if num_q > len(parsed):
        num_q = len(parsed)

    db = get_db()
    u = current_user()
    # instructor-created assessments are pending until an admin approves
    a_status = "pending" if u["role"] == "instructor" else "live"
    cur = db.execute(
        "INSERT INTO assessments (title,description,roles,num_questions,pass_percent,time_limit,active,status,created_by,created_at) "
        "VALUES (?,?,?,?,?,?,?,?,?,?) RETURNING id",
        (title, desc, roles, num_q, pass_pct, time_limit, 1, a_status, u["emp_id"], datetime.utcnow().isoformat())
    )
    aid = cur.fetchone()["id"]
    for (q, a, b, cc, dd, correct, cat) in parsed:
        db.execute(
            "INSERT INTO questions (assessment_id,question,opt_a,opt_b,opt_c,opt_d,correct,category) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (aid, q, a, b, cc, dd, correct, cat)
        )
    db.commit()
    log_activity(("created assessment (pending)" if u["role"]=="instructor" else "created assessment"),
                 "assessment", title)
    if u["role"] == "instructor":
        return jsonify(ok=True, id=aid, loaded=len(parsed), errors=errors,
                       msg=f"Assessment created with {len(parsed)} questions — pending admin approval.")
    return jsonify(ok=True, id=aid, loaded=len(parsed), errors=errors,
                   msg=f"Assessment created with {len(parsed)} questions.")


@app.route("/api/admin/training-modules-list")
@view_admin_required
def api_admin_training_modules_list():
    """Live training modules — for the assessment 'Linked module' dropdown."""
    db = get_db()
    rows = db.execute(
        "SELECT id, title FROM content_modules WHERE kind='training' AND status='live' ORDER BY sort_order, title"
    ).fetchall()
    return jsonify(ok=True, modules=[{"id": r["id"], "title": r["title"]} for r in rows])


@app.route("/api/admin/toggle-assessment", methods=["POST"])
@admin_required
def api_admin_toggle_assessment():
    d = request.get_json(force=True)
    aid = d.get("id")
    db = get_db()
    a = db.execute("SELECT active FROM assessments WHERE id=?", (aid,)).fetchone()
    if not a:
        return jsonify(ok=False, msg="Not found."), 404
    newv = 0 if a["active"] else 1
    db.execute("UPDATE assessments SET active=? WHERE id=?", (newv, aid))
    db.commit()
    return jsonify(ok=True, active=bool(newv))


@app.route("/api/admin/delete-assessment", methods=["POST"])
@view_admin_required
def api_admin_delete_assessment():
    u = current_user()
    d = request.get_json(force=True)
    aid = d.get("id")
    db = get_db()
    a = db.execute("SELECT title FROM assessments WHERE id=?", (aid,)).fetchone()
    if not a:
        return jsonify(ok=False, msg="Assessment not found."), 404
    if u["role"] == "instructor":
        _queue_delete_request("assessment", aid, a["title"])
        return jsonify(ok=True, msg="Delete request sent for admin approval.")
    db.execute("DELETE FROM questions WHERE assessment_id=?", (aid,))
    db.execute("DELETE FROM assessment_results WHERE assessment_id=?", (aid,))
    db.execute("DELETE FROM assessments WHERE id=?", (aid,))
    db.commit()
    return jsonify(ok=True, msg="Assessment deleted.")


# ---------- EDIT an assessment: settings + questions ----------
@app.route("/api/admin/assessment-detail")
@view_admin_required
def api_admin_assessment_detail():
    """Full assessment + all its questions (for the edit screen)."""
    aid = request.args.get("id")
    db = get_db()
    a = db.execute("SELECT * FROM assessments WHERE id=?", (aid,)).fetchone()
    if not a:
        return jsonify(ok=False, msg="Not found."), 404
    qs = db.execute("SELECT * FROM questions WHERE assessment_id=? ORDER BY id", (aid,)).fetchall()
    return jsonify(ok=True, assessment=dict(a), questions=[dict(q) for q in qs],
                   role_choices=get_role_choices())


@app.route("/api/admin/update-assessment", methods=["POST"])
@view_admin_required
def api_admin_update_assessment():
    """Update assessment settings (title, roles, pass mark, num questions, time)."""
    u = current_user()
    d = request.get_json(force=True)
    aid = d.get("id")
    db = get_db()
    a = db.execute("SELECT * FROM assessments WHERE id=?", (aid,)).fetchone()
    if not a:
        return jsonify(ok=False, msg="Not found."), 404
    title = (d.get("title") or a["title"]).strip()
    roles = (d.get("roles") or "all").strip() or "all"
    try: num_q = int(d.get("num_questions") or a["num_questions"])
    except (ValueError, TypeError): num_q = a["num_questions"]
    try: pass_pct = int(d.get("pass_percent") or a["pass_percent"])
    except (ValueError, TypeError): pass_pct = a["pass_percent"]
    if pass_pct < 90: pass_pct = 90
    if pass_pct > 100: pass_pct = 100
    try: time_limit = int(d.get("time_limit") or 0)
    except (ValueError, TypeError): time_limit = 0

    # linked training module (for trainer attribution). "" / 0 clears it.
    linked_module_id = a["linked_module_id"] if ("linked_module_id" in a.keys()) else None
    if "linked_module_id" in d:
        _lm = d.get("linked_module_id")
        if _lm in (None, "", 0, "0"):
            linked_module_id = None
        else:
            try:
                linked_module_id = int(_lm)
            except (ValueError, TypeError):
                linked_module_id = None

    # don't allow num_q bigger than the pool
    pool = db.execute("SELECT COUNT(*) c FROM questions WHERE assessment_id=?", (aid,)).fetchone()["c"]
    if num_q > pool and pool > 0:
        num_q = pool

    # ADMIN: apply immediately
    if u["role"] == "admin":
        db.execute("UPDATE assessments SET title=?,roles=?,num_questions=?,pass_percent=?,time_limit=?,linked_module_id=? WHERE id=?",
                   (title, roles, num_q, pass_pct, time_limit, linked_module_id, aid))
        db.commit()
        return jsonify(ok=True, msg="Settings saved.")

    # INSTRUCTOR editing: stage the change; old stays live
    import json as _json
    proposed = {"title": title, "roles": roles, "num_questions": num_q,
                "pass_percent": pass_pct, "time_limit": time_limit,
                "linked_module_id": linked_module_id}
    try:
        a_status = a["status"]
    except Exception:
        a_status = "live"
    if a_status in ("pending", "needs_changes"):
        db.execute("UPDATE assessments SET title=?,roles=?,num_questions=?,pass_percent=?,time_limit=?,linked_module_id=?,status='pending' WHERE id=?",
                   (title, roles, num_q, pass_pct, time_limit, linked_module_id, aid))
        db.commit()
        resubmit = a_status == "needs_changes"
        return jsonify(ok=True, msg=("Resubmitted for admin approval." if resubmit else "Changes saved — still pending admin approval."))
    db.execute("UPDATE pending_actions SET status='rejected' WHERE action_type='edit' AND target_type='assessment' AND target_id=? AND status='pending'", (str(aid),))
    db.execute("INSERT INTO pending_actions (action_type,target_type,target_id,target_label,payload,requested_by,requested_by_name,status,created_at) "
               "VALUES ('edit','assessment',?,?,?,?,?,'pending',?)",
               (str(aid), title, _json.dumps(proposed), u["emp_id"], u["name"], datetime.utcnow().isoformat()))
    db.commit()
    return jsonify(ok=True, msg="Edit submitted for admin approval. The current version stays live until approved.")


@app.route("/api/admin/save-question", methods=["POST"])
@view_admin_required
def api_admin_save_question():
    """Add a new question or update an existing one."""
    d = request.get_json(force=True)
    aid = d.get("assessment_id")
    qid = d.get("id")  # None = new question
    q = (d.get("question") or "").strip()
    a = (d.get("opt_a") or "").strip()
    b = (d.get("opt_b") or "").strip()
    cc = (d.get("opt_c") or "").strip()
    dd = (d.get("opt_d") or "").strip()
    correct = (d.get("correct") or "").strip().upper()
    cat = (d.get("category") or "").strip()

    # Validate first (same rules whether it applies now or is queued).
    if not q or not a or not b:
        return jsonify(ok=False, msg="Question and options A and B are required."), 400
    if correct not in ("A", "B", "C", "D"):
        return jsonify(ok=False, msg="Correct answer must be A, B, C, or D."), 400
    if correct == "C" and not cc:
        return jsonify(ok=False, msg="Correct is C but option C is empty."), 400
    if correct == "D" and not dd:
        return jsonify(ok=False, msg="Correct is D but option D is empty."), 400

    db = get_db()

    # Instructors editing a LIVE assessment don't change it directly — the
    # change is queued for admin approval (the live questions stay unchanged
    # until approved). Pending assessments (nothing live yet) still apply now.
    _u = current_user()
    if _u["role"] == "instructor":
        _a = db.execute("SELECT status, title FROM assessments WHERE id=?", (aid,)).fetchone()
        if _a and _a["status"] == "live":
            import json as _json
            payload = _json.dumps({
                "op": ("update" if qid else "add"),
                "assessment_id": aid, "id": qid,
                "question": q, "opt_a": a, "opt_b": b, "opt_c": cc, "opt_d": dd,
                "correct": correct, "category": cat,
            })
            db.execute(
                "INSERT INTO pending_actions (action_type, target_type, target_id, target_label, "
                "payload, requested_by, requested_by_name, status, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                ("question_edit", "assessment", str(aid), (_a["title"] if _a else str(aid)),
                 payload, _u["emp_id"], _u["name"],
                 "pending", datetime.utcnow().isoformat()))
            db.commit()
            return jsonify(ok=True, queued=True,
                           msg=("Edit sent for admin approval." if qid else "New question sent for admin approval."))

    if qid:
        db.execute("UPDATE questions SET question=?,opt_a=?,opt_b=?,opt_c=?,opt_d=?,correct=?,category=? WHERE id=? AND assessment_id=?",
                   (q, a, b, cc, dd, correct, cat, qid, aid))
        msg = "Question updated."
    else:
        db.execute("INSERT INTO questions (assessment_id,question,opt_a,opt_b,opt_c,opt_d,correct,category) VALUES (?,?,?,?,?,?,?,?)",
                   (aid, q, a, b, cc, dd, correct, cat))
        msg = "Question added."
    db.commit()
    return jsonify(ok=True, msg=msg)


# ======================================================================
#  MULTI-LANGUAGE ASSESSMENTS
#  Each question stores Tamil/Telugu/Hindi/Kannada versions of the
#  question text and every option, next to the English original.
#  The correct answer is the option POSITION, which is the same in every
#  language, so none of the scoring logic changes.
# ======================================================================

# language code -> (display label, Google translate target code)
ASSESS_LANGS = {
    "ta": ("தமிழ் (Tamil)", "ta"),
    "te": ("తెలుగు (Telugu)", "te"),
    "hi": ("हिन्दी (Hindi)", "hi"),
    "kn": ("ಕನ್ನಡ (Kannada)", "kn"),
}
ASSESS_LANG_ORDER = ["ta", "te", "hi", "kn"]


# Holds the last reason a Gemini translation failed, so the self-test endpoint
# can show the admin the real cause (bad key, API not enabled, quota, etc.).
_MT_LAST_ERROR = ""


def _mt_translate(text, target):
    """Translate one short string from English into `target` language code.
    Tries, in order:
      1. Gemini (if GEMINI_API_KEY env var is set) — best quality, reliable.
      2. Google Cloud Translate v2 (if GOOGLE_TRANSLATE_API_KEY is set).
      3. Google's free translate endpoint (no key) — works, but may throttle.
    Returns the translated string, or "" on failure (caller keeps English).
    Product/English terms that machine translation shouldn't change
    (BDE, BDM, GP, SKU...) usually survive because the models keep acronyms.
    """
    global _MT_LAST_ERROR
    text = (text or "").strip()
    if not text:
        return ""
    import requests as _rq

    # 1) Gemini (preferred if a key is configured).
    #    We ask for CODE-MIXED, ROMAN-SCRIPT output (Tanglish / Hinglish /
    #    Tenglish / Kanglish) — the regional language written in English
    #    letters, mixing in common English words — because that is how SAFC's
    #    field staff actually read and speak. NOT pure native script.
    gkey = os.environ.get("GEMINI_API_KEY", "").strip()
    if gkey:
        try:
            lang_name = {"ta": "Tamil", "te": "Telugu", "hi": "Hindi",
                         "kn": "Kannada"}.get(target, target)
            example = {
                "ta": "EN: What is the weekly review period? -> Weekly review period enna?",
                "te": "EN: What is the weekly review period? -> Weekly review period enti?",
                "hi": "EN: What is the weekly review period? -> Weekly review period kya hai?",
                "kn": "EN: What is the weekly review period? -> Weekly review period yenu?",
            }.get(target, "")
            url = ("https://generativelanguage.googleapis.com/v1beta/models/"
                   "gemini-1.5-flash:generateContent?key=" + gkey)
            prompt = (
                f"Rewrite the following business-training text in casual spoken "
                f"{lang_name} written in ENGLISH LETTERS (Roman script), the way "
                f"field sales staff actually talk — a natural mix of {lang_name} and "
                f"English words (like Tanglish / Hinglish). Do NOT use the native "
                f"{lang_name} script. Keep common business and English words "
                f"(weekly, review, route, outlet, target, BDE, BDM, GP, SKU, FM, "
                f"invoice, sale) in English. Keep it simple and easy to understand. "
                f"Return ONLY the rewritten line, no quotes, no notes.\n"
                f"{example}\n\nText: " + text)
            r = _rq.post(url, json={"contents": [{"parts": [{"text": prompt}]}],
                                    "generationConfig": {"temperature": 0.3}},
                         timeout=25)
            if r.status_code == 200:
                data = r.json()
                try:
                    out = data["candidates"][0]["content"]["parts"][0]["text"].strip()
                except (KeyError, IndexError):
                    out = ""
                    _MT_LAST_ERROR = "Gemini returned 200 but no text: " + str(data)[:300]
                if out:
                    _MT_LAST_ERROR = ""
                    return out
            else:
                # capture Google's actual rejection message (bad key, API off, quota)
                _MT_LAST_ERROR = "Gemini HTTP %s: %s" % (r.status_code, r.text[:400])
        except Exception as e:
            _MT_LAST_ERROR = "Gemini request error: %s: %s" % (type(e).__name__, str(e)[:300])
        # A Gemini key IS set but the call failed or returned nothing. Do NOT
        # fall through to the Google endpoints below — those return PURE native
        # script, which is not the Tanglish/Hinglish style we want. Returning
        # empty makes it clear the key needs checking (admin can paste instead).
        return ""
    else:
        _MT_LAST_ERROR = "No GEMINI_API_KEY is set on the server."

    # 2) Google Cloud Translate v2 (if a key is configured)
    ckey = os.environ.get("GOOGLE_TRANSLATE_API_KEY", "").strip()
    if ckey:
        try:
            r = _rq.post(
                "https://translation.googleapis.com/language/translate/v2",
                params={"key": ckey},
                data={"q": text, "source": "en", "target": target, "format": "text"},
                timeout=20)
            if r.status_code == 200:
                return r.json()["data"]["translations"][0]["translatedText"].strip()
        except Exception:
            pass

    # 3) Free Google endpoint (no key) — fallback, may rate-limit
    try:
        r = _rq.get("https://translate.googleapis.com/translate_a/single",
                    params={"client": "gtx", "sl": "en", "tl": target,
                            "dt": "t", "q": text}, timeout=20)
        if r.status_code == 200:
            data = r.json()
            return "".join(seg[0] for seg in data[0] if seg and seg[0]).strip()
    except Exception:
        pass
    return ""


@app.route("/api/admin/translate-selftest", methods=["POST", "GET"])
@view_admin_required
def api_admin_translate_selftest():
    """Run ONE sample translation and report exactly what happened — so an admin
    can tell whether the GEMINI_API_KEY works, and see Google's real error if
    it doesn't. Touches no data."""
    global _MT_LAST_ERROR
    _MT_LAST_ERROR = ""
    sample = "What is the weekly review period specified in the training?"
    out = _mt_translate(sample, "ta")
    key_set = bool(os.environ.get("GEMINI_API_KEY", "").strip())
    if out:
        return jsonify(ok=True, working=True,
                       msg="✓ Translation is working! Sample result:",
                       sample_en=sample, sample_out=out, key_set=key_set)
    return jsonify(ok=True, working=False,
                   msg="✗ Translation did NOT work. Reason from Google:",
                   sample_en=sample, reason=(_MT_LAST_ERROR or "Unknown (empty result)."),
                   key_set=key_set)


@app.route("/api/admin/translate-assessment", methods=["POST"])
@view_admin_required
def api_admin_translate_assessment():
    """Auto-draft translations for EVERY question in an assessment into all four
    languages (Tamil/Telugu/Hindi/Kannada). Fills only the EMPTY language slots
    by default so a trainer's hand-edited text is never overwritten; pass
    overwrite=true to redo everything. Saves as status 'draft' — a human still
    reviews and approves before learners see it."""
    d = request.get_json(force=True)
    aid = d.get("assessment_id") or d.get("id")
    overwrite = bool(d.get("overwrite"))
    only_qid = d.get("question_id")  # optional: translate just one question
    if not aid:
        return jsonify(ok=False, msg="assessment_id required."), 400
    db = get_db()

    if only_qid:
        qs = db.execute("SELECT * FROM questions WHERE id=? AND assessment_id=?",
                        (only_qid, aid)).fetchall()
    else:
        qs = db.execute("SELECT * FROM questions WHERE assessment_id=? ORDER BY id",
                        (aid,)).fetchall()
    if not qs:
        return jsonify(ok=False, msg="No questions to translate."), 400

    done = 0
    failed = 0
    for q in qs:
        qk = q.keys()
        for lang in ASSESS_LANG_ORDER:
            tgt = ASSESS_LANGS[lang][1]
            updates = {}
            # question text
            qcol = f"q_{lang}"
            if (qcol in qk) and (overwrite or not (q[qcol] or "").strip()):
                val = _mt_translate(q["question"], tgt)
                if val:
                    updates[qcol] = val
                else:
                    failed += 1
            # each option that exists
            for o in ("a", "b", "c", "d"):
                src = q[f"opt_{o}"]
                if not (src or "").strip():
                    continue
                ocol = f"opt_{o}_{lang}"
                if (ocol in qk) and (overwrite or not (q[ocol] or "").strip()):
                    val = _mt_translate(src, tgt)
                    if val:
                        updates[ocol] = val
                    else:
                        failed += 1
            if updates:
                sets = ", ".join(f"{c}=?" for c in updates)
                db.execute(f"UPDATE questions SET {sets} WHERE id=?",
                           list(updates.values()) + [q["id"]])
                done += 1
        # mark this question as having drafts (unless already approved)
        cur_st = (q["tr_status"] if "tr_status" in qk else None) or "none"
        if cur_st != "approved":
            db.execute("UPDATE questions SET tr_status='draft' WHERE id=?", (q["id"],))
    db.commit()
    msg = f"Auto-draft complete for {len(qs)} question(s)."
    if failed:
        msg += (f" {failed} field(s) couldn't be auto-translated — open them and "
                f"type/paste the text, then save. (Tip: add a GEMINI_API_KEY for "
                f"reliable translation.)")
    return jsonify(ok=True, msg=msg, questions=len(qs), filled=done, failed=failed)


@app.route("/api/admin/save-question-translation", methods=["POST"])
@view_admin_required
def api_admin_save_question_translation():
    """Save (or edit) the translated text of ONE question for ONE language.
    Body: {question_id, lang, q, opt_a, opt_b, opt_c, opt_d}. Only the
    translation columns are touched — the English original and the correct
    answer are never changed here."""
    d = request.get_json(force=True)
    qid = d.get("question_id")
    lang = (d.get("lang") or "").strip().lower()
    if lang not in ASSESS_LANGS:
        return jsonify(ok=False, msg="Unknown language."), 400
    if not qid:
        return jsonify(ok=False, msg="question_id required."), 400
    db = get_db()
    row = db.execute("SELECT id, tr_status FROM questions WHERE id=?", (qid,)).fetchone()
    if not row:
        return jsonify(ok=False, msg="Question not found."), 404

    cols = {f"q_{lang}": (d.get("q") or "").strip()}
    for o in ("a", "b", "c", "d"):
        cols[f"opt_{o}_{lang}"] = (d.get(f"opt_{o}") or "").strip()
    sets = ", ".join(f"{c}=?" for c in cols)
    db.execute(f"UPDATE questions SET {sets} WHERE id=?",
               list(cols.values()) + [qid])
    # editing a translation puts the question back to 'draft' unless it was
    # already approved (admin can re-approve from the UI).
    st = (row["tr_status"] if "tr_status" in row.keys() else None) or "none"
    if st == "none":
        db.execute("UPDATE questions SET tr_status='draft' WHERE id=?", (qid,))
    db.commit()
    return jsonify(ok=True, msg="Translation saved.")


@app.route("/api/admin/approve-translation", methods=["POST"])
@view_admin_required
def api_admin_approve_translation():
    """Mark a question's translations as approved (so learners see them), or the
    whole assessment at once. Body: {question_id} OR {assessment_id, all:true}.
    Set unapprove=true to pull translations back to draft (hidden from learners)."""
    d = request.get_json(force=True)
    new_status = "draft" if d.get("unapprove") else "approved"
    db = get_db()
    if d.get("question_id"):
        db.execute("UPDATE questions SET tr_status=? WHERE id=?",
                   (new_status, d.get("question_id")))
        db.commit()
        return jsonify(ok=True, msg=("Translation approved." if new_status == "approved"
                                     else "Approval removed."))
    aid = d.get("assessment_id")
    if not aid:
        return jsonify(ok=False, msg="question_id or assessment_id required."), 400
    # only touch questions that actually have some translation
    db.execute(
        "UPDATE questions SET tr_status=? WHERE assessment_id=? AND tr_status<>'none'",
        (new_status, aid))
    db.commit()
    return jsonify(ok=True, msg=("All translations approved." if new_status == "approved"
                                 else "Approvals removed."))


@app.route("/api/admin/delete-question", methods=["POST"])
@view_admin_required
def api_admin_delete_question():
    """Remove a single question from an assessment."""
    d = request.get_json(force=True)
    qid = d.get("id")
    aid = d.get("assessment_id")
    db = get_db()
    # Instructor deleting a question on a LIVE assessment -> queue for admin
    # approval (the question is NOT removed until approved).
    _u = current_user()
    if _u["role"] == "instructor":
        _a = db.execute("SELECT status, title FROM assessments WHERE id=?", (aid,)).fetchone()
        if _a and _a["status"] == "live":
            import json as _json
            qrow = db.execute("SELECT question FROM questions WHERE id=? AND assessment_id=?", (qid, aid)).fetchone()
            payload = _json.dumps({
                "op": "delete", "assessment_id": aid, "id": qid,
                "question": (qrow["question"] if qrow else ""),
            })
            db.execute(
                "INSERT INTO pending_actions (action_type, target_type, target_id, target_label, "
                "payload, requested_by, requested_by_name, status, created_at) "
                "VALUES (?,?,?,?,?,?,?,?,?)",
                ("question_edit", "assessment", str(aid), (_a["title"] if _a else str(aid)),
                 payload, _u["emp_id"], _u["name"], "pending", datetime.utcnow().isoformat()))
            db.commit()
            return jsonify(ok=True, queued=True, msg="Delete sent for admin approval.")
    db.execute("DELETE FROM questions WHERE id=? AND assessment_id=?", (qid, aid))
    # if num_questions now exceeds pool, shrink it
    pool = db.execute("SELECT COUNT(*) c FROM questions WHERE assessment_id=?", (aid,)).fetchone()["c"]
    a = db.execute("SELECT num_questions FROM assessments WHERE id=?", (aid,)).fetchone()
    if a and pool > 0 and a["num_questions"] > pool:
        db.execute("UPDATE assessments SET num_questions=? WHERE id=?", (pool, aid))
    db.commit()
    return jsonify(ok=True, msg="Question removed.", pool=pool)


@app.route("/api/admin/add-questions-csv", methods=["POST"])
@view_admin_required
def api_admin_add_questions_csv():
    """Append more questions to an existing assessment from CSV."""
    d = request.get_json(force=True)
    aid = d.get("id")
    csv_text = d.get("csv") or ""
    db = get_db()
    a = db.execute("SELECT * FROM assessments WHERE id=?", (aid,)).fetchone()
    if not a:
        return jsonify(ok=False, msg="Not found."), 404
    _u = current_user()
    reader = csv.DictReader(io.StringIO(csv_text))
    parsed, errors = [], []

    def _cell(v):
        # DictReader hands back a LIST for surplus columns (extra commas in a row)
        # and None for missing ones — coerce both to a clean string so a slightly
        # malformed CSV never crashes the whole upload.
        if v is None:
            return ""
        if isinstance(v, (list, tuple)):
            v = " ".join(str(x) for x in v if x is not None)
        return str(v).strip()

    for i, raw in enumerate(reader, start=2):
        row = {(_cell(k)).lower(): _cell(v) for k, v in raw.items() if k is not None}
        q = row.get("question", "")
        aa = row.get("option_a") or row.get("opt_a") or row.get("a", "")
        bb = row.get("option_b") or row.get("opt_b") or row.get("b", "")
        cc = row.get("option_c") or row.get("opt_c") or row.get("c", "")
        dd = row.get("option_d") or row.get("opt_d") or row.get("d", "")
        correct = (row.get("correct") or row.get("answer") or "").strip().upper()
        cat = row.get("category", "")
        if not q or not aa or not bb:
            errors.append(f"Row {i}: missing question or options A/B"); continue
        if correct not in ("A", "B", "C", "D"):
            errors.append(f"Row {i}: correct must be A/B/C/D"); continue
        parsed.append((q, aa, bb, cc, dd, correct, cat))
    if not parsed:
        return jsonify(ok=False, msg="No valid questions found.", errors=errors), 400

    import json as _json
    want_replace = bool(d.get("replace"))

    # Instructor editing a LIVE assessment -> queue for admin approval instead
    # of applying. The whole change (CSV + mode) is stored in the pending action
    # and applied only when an admin approves.
    if _u["role"] == "instructor" and a["status"] == "live":
        payload = _json.dumps({"mode": ("replace" if want_replace else "add"),
                               "csv": csv_text, "count": len(parsed)})
        label = a["title"]
        db.execute(
            "INSERT INTO pending_actions (action_type,target_type,target_id,target_label,"
            "payload,requested_by,requested_by_name,status,created_at) "
            "VALUES ('question_replace','assessment',?,?,?,?,?,'pending',?)",
            (str(aid), label, payload, _u["emp_id"], _u["name"], datetime.utcnow().isoformat())
        )
        db.commit()
        log_activity("requested question change", "assessment", label,
                     details=f"{'replace all' if want_replace else 'add'} {len(parsed)} questions")
        verb = "replace all questions with" if want_replace else "add"
        return jsonify(ok=True, applied=False,
                       msg=f"Request sent for admin approval ({verb} {len(parsed)} questions).")

    # Admin -> apply now.
    # If "replace all" was requested, clear the existing question pool FIRST —
    # but only now that we have valid new questions to put in its place, so we
    # never leave the assessment empty. We delete ONLY questions; the
    # assessment row and all assessment_results (who passed) are untouched.
    replaced = False
    if want_replace:
        db.execute("DELETE FROM questions WHERE assessment_id=?", (aid,))
        replaced = True
    for (q, aa, bb, cc, dd, correct, cat) in parsed:
        db.execute("INSERT INTO questions (assessment_id,question,opt_a,opt_b,opt_c,opt_d,correct,category) VALUES (?,?,?,?,?,?,?,?)",
                   (aid, q, aa, bb, cc, dd, correct, cat))
    db.commit()
    if replaced:
        msg = f"Replaced all questions — the assessment now has {len(parsed)} questions."
    else:
        msg = f"Added {len(parsed)} more questions."
    return jsonify(ok=True, applied=True, msg=msg, added=len(parsed), replaced=replaced, errors=errors)


@app.route("/api/admin/pending-questions-preview")
@view_admin_required
def api_admin_pending_questions_preview():
    """Preview the questions in a pending 'question_replace' request so the
    admin can review before approving."""
    import json as _json
    rid = request.args.get("id")
    db = get_db()
    act = db.execute(
        "SELECT * FROM pending_actions WHERE id=? AND action_type IN ('question_replace','question_edit') AND status='pending'",
        (rid,)
    ).fetchone()
    if not act:
        return jsonify(ok=False, msg="Request not found."), 404
    try:
        pay = _json.loads(act["payload"] or "{}")
    except Exception:
        pay = {}

    # single add/edit/delete of one question on a live assessment
    if act["action_type"] == "question_edit":
        op = pay.get("op") or "change"
        one = {"question": pay.get("question", ""),
               "a": pay.get("opt_a", ""), "b": pay.get("opt_b", ""),
               "c": pay.get("opt_c", ""), "d": pay.get("opt_d", ""),
               "correct": pay.get("correct", "")}
        return jsonify(ok=True, mode=("edit_" + op), op=op, count=1,
                       assessment=act["target_label"],
                       items=([] if op == "delete" else [one]),
                       delete_question=(pay.get("question", "") if op == "delete" else ""))

    mode = pay.get("mode", "add")
    items = []

    def _cellq(v):
        if v is None:
            return ""
        if isinstance(v, (list, tuple)):
            v = " ".join(str(x) for x in v if x is not None)
        return str(v).strip()

    if mode in ("add", "replace"):
        reader = csv.DictReader(io.StringIO(pay.get("csv") or ""))
        for raw in reader:
            row = {(_cellq(k)).lower(): _cellq(v) for k, v in raw.items() if k is not None}
            q = row.get("question", "")
            aa = row.get("option_a") or row.get("opt_a") or row.get("a", "")
            bb = row.get("option_b") or row.get("opt_b") or row.get("b", "")
            cc = row.get("option_c") or row.get("opt_c") or row.get("c", "")
            dd = row.get("option_d") or row.get("opt_d") or row.get("d", "")
            correct = (row.get("correct") or row.get("answer") or "").strip().upper()
            if not q or not aa or not bb or correct not in ("A", "B", "C", "D"):
                continue
            items.append({"question": q, "a": aa, "b": bb, "c": cc, "d": dd, "correct": correct})
    return jsonify(ok=True, mode=mode, count=len(items),
                   assessment=act["target_label"], items=items[:200])


@app.route("/api/admin/clear-questions", methods=["POST"])
@view_admin_required
def api_admin_clear_questions():
    """Delete ALL questions for an assessment, keeping the assessment row and
    all pass records (assessment_results). Used to start fresh before a
    re-upload. Requires an explicit confirm token."""
    d = request.get_json(force=True)
    aid = d.get("id")
    if (d.get("confirm") or "").strip().upper() != "CLEAR":
        return jsonify(ok=False, msg="Confirmation missing."), 400
    db = get_db()
    a = db.execute("SELECT * FROM assessments WHERE id=?", (aid,)).fetchone()
    if not a:
        return jsonify(ok=False, msg="Assessment not found."), 404
    _u = current_user()
    n = db.execute("SELECT COUNT(*) c FROM questions WHERE assessment_id=?", (aid,)).fetchone()["c"]

    # Instructor clearing a LIVE assessment -> queue for admin approval.
    if _u["role"] == "instructor" and a["status"] == "live":
        import json as _json
        payload = _json.dumps({"mode": "clear", "count": n})
        db.execute(
            "INSERT INTO pending_actions (action_type,target_type,target_id,target_label,"
            "payload,requested_by,requested_by_name,status,created_at) "
            "VALUES ('question_replace','assessment',?,?,?,?,?,'pending',?)",
            (str(aid), a["title"], payload, _u["emp_id"], _u["name"], datetime.utcnow().isoformat())
        )
        db.commit()
        log_activity("requested question clear", "assessment", a["title"],
                     details=f"clear all {n} questions")
        return jsonify(ok=True, applied=False,
                       msg=f"Request sent for admin approval (clear all {n} questions).")

    db.execute("DELETE FROM questions WHERE assessment_id=?", (aid,))
    db.commit()
    log_activity("cleared assessment questions", "assessment", a["title"],
                 details=f"{n} questions removed; assessment & results kept")
    return jsonify(ok=True, applied=True, msg=f"Cleared {n} questions. The assessment and all pass records are kept.")


@app.route("/api/admin/assessment-results")
@view_admin_required
def api_admin_assessment_results():
    """All results for one assessment (for the admin table + CSV export)."""
    aid = request.args.get("id")
    db = get_db()
    rows = db.execute(
        "SELECT r.*, u.name, u.designation FROM assessment_results r "
        "LEFT JOIN users u ON u.emp_id = r.emp_id "
        "WHERE r.assessment_id=? ORDER BY r.taken_at DESC", (aid,)
    ).fetchall()
    return jsonify(ok=True, results=[dict(r) for r in rows])


@app.route("/api/admin/delete-result", methods=["POST"])
@login_required
def api_admin_delete_result():
    """Admin-only: delete ONE assessment attempt by its id. Used to clear a bad
    result (e.g. a bogus 1-question 100% pass) straight from the portal, so the
    learner shows fresh / not-attempted for that assessment again. Also removes
    that attempt's per-question answer_details rows if present."""
    u = current_user()
    if u is None or u["role"] != "admin":
        return jsonify(ok=False, msg="Only an admin can delete results."), 403
    data = request.get_json(silent=True) or {}
    rid = data.get("result_id")
    if rid in (None, "", "undefined"):
        return jsonify(ok=False, msg="No result id."), 400
    db = get_db()
    row = db.execute(
        "SELECT r.*, u.name FROM assessment_results r "
        "LEFT JOIN users u ON u.emp_id=r.emp_id WHERE r.id=?", (rid,)
    ).fetchone()
    if not row:
        return jsonify(ok=False, msg="Result not found."), 404
    # drop the per-question detail rows for this attempt (table may not exist on
    # older DBs — ignore if so), then the result itself.
    try:
        db.execute("DELETE FROM answer_details WHERE result_id=?", (rid,))
    except Exception:
        pass
    db.execute("DELETE FROM assessment_results WHERE id=?", (rid,))
    db.commit()
    log_activity("deleted assessment result", "assessment",
                 str(row["assessment_id"]),
                 details=f"{row['name'] or row['emp_id']} · {row['percent']}% ({row['score']}/{row['total']})")
    return jsonify(ok=True, msg="Result deleted.")


@app.route("/api/admin/reset-learner-assessment", methods=["POST"])
@login_required
def api_admin_reset_learner_assessment():
    """Admin-only: delete ALL of one learner's attempts for ONE assessment, so
    they start completely fresh. Certificates are left untouched."""
    u = current_user()
    if u is None or u["role"] != "admin":
        return jsonify(ok=False, msg="Only an admin can reset a learner."), 403
    data = request.get_json(silent=True) or {}
    aid = data.get("assessment_id")
    emp = (data.get("emp_id") or "").strip()
    if aid in (None, "", "undefined") or not emp:
        return jsonify(ok=False, msg="Missing assessment or employee."), 400
    db = get_db()
    ids = [r["id"] for r in db.execute(
        "SELECT id FROM assessment_results WHERE assessment_id=? AND emp_id=?",
        (aid, emp)).fetchall()]
    if not ids:
        return jsonify(ok=False, msg="No attempts to reset."), 404
    for rid in ids:
        try:
            db.execute("DELETE FROM answer_details WHERE result_id=?", (rid,))
        except Exception:
            pass
    db.execute("DELETE FROM assessment_results WHERE assessment_id=? AND emp_id=?", (aid, emp))
    db.commit()
    log_activity("reset learner assessment", "assessment", str(aid),
                 details=f"{emp} · cleared {len(ids)} attempt(s)")
    return jsonify(ok=True, msg=f"Cleared {len(ids)} attempt(s). Learner is fresh.")


def _fmt_dt(iso):
    """Human-friendly date+time from an ISO string."""
    try:
        dt = datetime.fromisoformat((iso or "").replace("Z", ""))
        return dt.strftime("%d %b %Y, %I:%M %p")
    except Exception:
        return iso or ""


def _fmt_mins(seconds):
    try:
        s = int(seconds or 0)
    except (ValueError, TypeError):
        s = 0
    if s <= 0:
        return ""
    m, sec = divmod(s, 60)
    return f"{m}m {sec}s" if m else f"{sec}s"


@app.route("/api/admin/attempt-details")
@view_admin_required
def api_admin_attempt_details():
    """Full question-by-question breakdown for ONE attempt (on-screen view)."""
    result_id = request.args.get("result_id")
    db = get_db()
    r = db.execute(
        "SELECT r.*, u.name, u.designation, a.title FROM assessment_results r "
        "LEFT JOIN users u ON u.emp_id = r.emp_id "
        "LEFT JOIN assessments a ON a.id = r.assessment_id "
        "WHERE r.id=?", (result_id,)
    ).fetchone()
    if not r:
        return jsonify(ok=False, msg="Attempt not found."), 404
    details = db.execute(
        "SELECT * FROM answer_details WHERE result_id=? ORDER BY id", (result_id,)
    ).fetchall()
    return jsonify(ok=True,
                   header={
                       "name": r["name"], "emp_id": r["emp_id"], "designation": r["designation"],
                       "assessment": r["title"], "score": r["score"], "total": r["total"],
                       "percent": r["percent"], "passed": bool(r["passed"]),
                       "taken_at": _fmt_dt(r["taken_at"]), "time_taken": _fmt_mins(r["time_taken"])
                   },
                   details=[dict(d) for d in details])


def _gather_report_rows(aid):
    """Return (assessment, attempts, all_details) for building a report."""
    db = get_db()
    a = db.execute("SELECT * FROM assessments WHERE id=?", (aid,)).fetchone()
    attempts = db.execute(
        "SELECT r.*, u.name, u.designation FROM assessment_results r "
        "LEFT JOIN users u ON u.emp_id = r.emp_id "
        "WHERE r.assessment_id=? ORDER BY r.taken_at DESC", (aid,)
    ).fetchall()
    details = db.execute(
        "SELECT d.*, u.name, u.designation FROM answer_details d "
        "LEFT JOIN users u ON u.emp_id = d.emp_id "
        "WHERE d.assessment_id=? ORDER BY d.result_id, d.id", (aid,)
    ).fetchall()
    return a, attempts, details


@app.route("/api/admin/results-report.csv")
@view_admin_required
def api_admin_results_report_csv():
    """Download the full detailed report as CSV (per-question rows)."""
    aid = request.args.get("id")
    a, attempts, details = _gather_report_rows(aid)
    title = a["title"] if a else "assessment"

    # map result_id -> attempt summary
    amap = {r["id"]: r for r in attempts}

    out = io.StringIO()
    w = csv.writer(out)
    # Header row with items 1-15
    w.writerow([
        "Name", "Emp ID", "Designation", "Assessment", "Date & Time", "Time Taken",
        "Score", "Total", "Percent", "Result",
        "Q#", "Question", "Their Answer", "Correct Answer", "Right/Wrong", "Category"
    ])
    # group details by attempt, number questions within each attempt
    from itertools import groupby
    for rid, group in groupby(details, key=lambda x: x["result_id"]):
        att = amap.get(rid)
        qn = 0
        for drow in group:
            qn += 1
            if att:
                nm, eid, desg = att["name"], att["emp_id"], att["designation"]
                dt = _fmt_dt(att["taken_at"]); tt = _fmt_mins(att["time_taken"])
                sc, tot, pct = att["score"], att["total"], att["percent"]
                res = "PASS" if att["passed"] else "FAIL"
            else:
                nm = eid = desg = dt = tt = ""; sc = tot = pct = ""; res = ""
            w.writerow([
                nm, eid, desg, title, dt, tt, sc, tot, pct, res,
                qn, drow["question_text"], drow["chosen"], drow["correct"],
                "Right" if drow["is_correct"] else "Wrong", drow["category"]
            ])

    from flask import Response
    safe = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")
    return Response(
        out.getvalue(), mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="report_{safe}.csv"'}
    )


@app.route("/api/admin/results-report.xlsx")
@view_admin_required
def api_admin_results_report_xlsx():
    """Download the full detailed report as an Excel file with summary sheets."""
    aid = request.args.get("id")
    a, attempts, details = _gather_report_rows(aid)
    title = a["title"] if a else "assessment"
    amap = {r["id"]: r for r in attempts}

    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
    except Exception:
        return jsonify(ok=False, msg="Excel export not available on server."), 500

    wb = Workbook()

    # ---- Sheet 1: Detailed (per-question) ----
    ws = wb.active
    ws.title = "Detailed Results"
    headers = ["Name", "Emp ID", "Designation", "Assessment", "Date & Time", "Time Taken",
               "Score", "Total", "Percent", "Result",
               "Q#", "Question", "Their Answer", "Correct Answer", "Right/Wrong", "Category"]
    ws.append(headers)
    hdr_fill = PatternFill("solid", fgColor="00AEEF")
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = hdr_fill
        c.alignment = Alignment(vertical="center")

    from itertools import groupby
    for rid, group in groupby(details, key=lambda x: x["result_id"]):
        att = amap.get(rid)
        qn = 0
        for drow in group:
            qn += 1
            if att:
                row = [att["name"], att["emp_id"], att["designation"], title,
                       _fmt_dt(att["taken_at"]), _fmt_mins(att["time_taken"]),
                       att["score"], att["total"], att["percent"],
                       "PASS" if att["passed"] else "FAIL"]
            else:
                row = ["", "", "", title, "", "", "", "", "", ""]
            row += [qn, drow["question_text"], drow["chosen"], drow["correct"],
                    "Right" if drow["is_correct"] else "Wrong", drow["category"]]
            ws.append(row)
            # colour the Right/Wrong cell
            rw_cell = ws.cell(row=ws.max_row, column=15)
            if drow["is_correct"]:
                rw_cell.fill = PatternFill("solid", fgColor="D6F3E4")
            else:
                rw_cell.fill = PatternFill("solid", fgColor="FBD9D9")

    widths = [18, 10, 14, 22, 20, 11, 7, 7, 8, 8, 5, 55, 26, 26, 11, 14]
    for i, wdt in enumerate(widths, start=1):
        ws.column_dimensions[chr(64 + i) if i <= 26 else "A"].width = wdt

    # ---- Sheet 2: Attempts summary (one row per attempt) ----
    ws2 = wb.create_sheet("Attempts Summary")
    ws2.append(["Name", "Emp ID", "Designation", "Date & Time", "Time Taken",
                "Score", "Total", "Percent", "Result"])
    for c in ws2[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = hdr_fill
    for att in attempts:
        ws2.append([att["name"], att["emp_id"], att["designation"],
                    _fmt_dt(att["taken_at"]), _fmt_mins(att["time_taken"]),
                    att["score"], att["total"], att["percent"],
                    "PASS" if att["passed"] else "FAIL"])
    for i, wdt in enumerate([18, 10, 14, 20, 11, 7, 7, 8, 8], start=1):
        ws2.column_dimensions[chr(64 + i)].width = wdt

    # ---- Sheet 3: Hard Questions (#16 — which questions most got wrong) ----
    ws3 = wb.create_sheet("Hard Questions")
    ws3.append(["Question", "Times Answered", "Times Wrong", "Wrong %"])
    for c in ws3[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = hdr_fill
    qstats = {}
    for d in details:
        key = d["question_text"] or f"Q{d['question_id']}"
        st = qstats.setdefault(key, {"n": 0, "wrong": 0})
        st["n"] += 1
        if not d["is_correct"]:
            st["wrong"] += 1
    hard = sorted(qstats.items(), key=lambda kv: (kv[1]["wrong"] / kv[1]["n"]) if kv[1]["n"] else 0, reverse=True)
    for q, st in hard:
        pct = round((st["wrong"] / st["n"]) * 100) if st["n"] else 0
        ws3.append([q, st["n"], st["wrong"], f"{pct}%"])
    for i, wdt in enumerate([60, 15, 12, 10], start=1):
        ws3.column_dimensions[chr(64 + i)].width = wdt

    # ---- Sheet 4: Weak Areas by person (#17 — weak categories per person) ----
    ws4 = wb.create_sheet("Weak Areas")
    ws4.append(["Name", "Emp ID", "Category", "Answered", "Wrong", "Wrong %"])
    for c in ws4[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = hdr_fill
    cat_stats = {}
    for d in details:
        cat = d["category"] or "(uncategorised)"
        key = (d["name"] or d["emp_id"], d["emp_id"], cat)
        st = cat_stats.setdefault(key, {"n": 0, "wrong": 0})
        st["n"] += 1
        if not d["is_correct"]:
            st["wrong"] += 1
    for (nm, eid, cat), st in sorted(cat_stats.items()):
        if st["wrong"] == 0:
            continue  # only show categories where they missed something
        pct = round((st["wrong"] / st["n"]) * 100) if st["n"] else 0
        ws4.append([nm, eid, cat, st["n"], st["wrong"], f"{pct}%"])
    for i, wdt in enumerate([18, 10, 20, 10, 8, 10], start=1):
        ws4.column_dimensions[chr(64 + i)].width = wdt

    bio = io.BytesIO()
    wb.save(bio)
    bio.seek(0)
    from flask import Response
    safe = re.sub(r"[^A-Za-z0-9]+", "_", title).strip("_")
    return Response(
        bio.getvalue(),
        mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": f'attachment; filename="report_{safe}.xlsx"'}
    )


# ---- Learner side ----
@app.route("/api/my-pending-counts")
@login_required
def api_my_pending_counts():
    """How many induction modules, training modules and assessments the
    logged-in learner still has pending. Powers the red tab badges.
    Module pending = no completion record. Assessment pending = not passed."""
    u = current_user()
    db = get_db()

    def _modules_pending(kind):
        rows = db.execute(
            "SELECT id, roles FROM content_modules WHERE kind=? AND status='live'", (kind,)
        ).fetchall()
        mine = [r for r in rows if _roles_match_designation(r["roles"], u["designation"])]
        if not mine:
            return 0
        done = {c["module_id"] for c in db.execute(
            "SELECT module_id FROM module_completions WHERE emp_id=?", (u["emp_id"],)
        ).fetchall()}
        return sum(1 for r in mine if r["id"] not in done)

    # assessments: matched by role, pending until passed
    arows = db.execute("SELECT id, roles FROM assessments WHERE active=1").fetchall()
    mine_a = [r for r in arows if _roles_match_designation(r["roles"], u["designation"])]
    passed = {p["assessment_id"] for p in db.execute(
        "SELECT DISTINCT assessment_id FROM assessment_results WHERE emp_id=? AND passed=1",
        (u["emp_id"],)
    ).fetchall()}
    assess_pending = sum(1 for r in mine_a if r["id"] not in passed)

    # videos: matched by role, pending until marked watched
    vrows = db.execute("SELECT id, roles FROM videos WHERE status='live'").fetchall()
    mine_v = [r for r in vrows if _roles_match_designation(r["roles"], u["designation"])]
    watched = {w["video_id"] for w in db.execute(
        "SELECT video_id FROM video_completions WHERE emp_id=?", (u["emp_id"],)).fetchall()}
    video_pending = sum(1 for r in mine_v if r["id"] not in watched)

    return jsonify(ok=True,
                   induction=_modules_pending("induction"),
                   training=_modules_pending("training"),
                   assess=assess_pending,
                   videos=video_pending)


def _expiry_state(issued_at, valid_months):
    """Given when a certificate was issued and its validity in months,
    return (state, expiry_date_str, days_left).
    state is one of: 'valid', 'expiring', 'expired', or None (never expires).
    Wrapped so no unexpected input type can raise — a bad value simply
    means 'no expiry shown' rather than crashing the whole page."""
    try:
        if not valid_months or not issued_at:
            return None, None, None
        vm = int(valid_months)
        if vm <= 0:
            return None, None, None
        s = issued_at if isinstance(issued_at, str) else str(issued_at)
        s = s.replace("Z", "").strip()
        try:
            issued = datetime.fromisoformat(s)
        except Exception:
            issued = datetime.fromisoformat(s[:19]) if len(s) >= 19 else datetime.fromisoformat(s[:10])
        month0 = issued.month - 1 + vm
        year = issued.year + month0 // 12
        month = month0 % 12 + 1
        leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
        day = min(issued.day, [31, 29 if leap else 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31][month - 1])
        expiry = issued.replace(year=year, month=month, day=day)
        days_left = (expiry.date() - datetime.utcnow().date()).days
        if days_left < 0:
            state = "expired"
        elif days_left <= 30:
            state = "expiring"
        else:
            state = "valid"
        return state, expiry.strftime("%d %B %Y"), days_left
    except Exception:
        return None, None, None


@app.route("/api/my-certificates")
@login_required
def api_my_certificates():
    """All certificates this learner earned: assessment passes + completion tracks."""
    u = current_user()
    db = get_db()
    certs = []

    # 1) assessment certificates (passed assessments) — these do not expire
    rows = db.execute(
        "SELECT a.title, MAX(r.percent) AS best, MAX(r.taken_at) AS last_date "
        "FROM assessment_results r JOIN assessments a ON a.id = r.assessment_id "
        "WHERE r.emp_id = ? AND r.passed = 1 "
        "GROUP BY r.assessment_id, a.title ORDER BY last_date DESC",
        (u["emp_id"],)
    ).fetchall()
    for r in rows:
        d = r["last_date"]
        try:
            dt = datetime.fromisoformat(d.replace("Z", "")) if d else None
            date_str = dt.strftime("%d %B %Y") if dt else ""
        except Exception:
            date_str = ""
        certs.append({
            "type": "assessment", "assessment": r["title"], "score": r["best"],
            "date": date_str, "name": u["name"], "emp_id": u["emp_id"],
            "expiry_state": None, "expiry_date": None, "days_left": None
        })

    # 2) completion-track certificates (issued) — these can expire.
    # Fetch tracks defensively: if valid_months column is missing on an older
    # database, fall back to a query without it rather than 500-ing.
    try:
        trows = db.execute(
            "SELECT ic.cert_name, ic.issued_at, ct.valid_months "
            "FROM issued_certificates ic "
            "LEFT JOIN certificate_tracks ct ON ct.id = ic.track_id "
            "WHERE ic.emp_id=? ORDER BY ic.issued_at DESC",
            (u["emp_id"],)
        ).fetchall()
    except Exception:
        trows = db.execute(
            "SELECT cert_name, issued_at, NULL AS valid_months "
            "FROM issued_certificates WHERE emp_id=? ORDER BY issued_at DESC",
            (u["emp_id"],)
        ).fetchall()
    for t in trows:
        d = t["issued_at"]
        try:
            dt = datetime.fromisoformat(d.replace("Z", "")) if d else None
            date_str = dt.strftime("%d %B %Y") if dt else ""
        except Exception:
            date_str = ""
        try:
            vm = t["valid_months"]
        except Exception:
            vm = None
        state, expiry_date, days_left = _expiry_state(t["issued_at"], vm)
        certs.append({
            "type": "completion", "assessment": t["cert_name"], "score": None,
            "date": date_str, "name": u["name"], "emp_id": u["emp_id"],
            "expiry_state": state, "expiry_date": expiry_date, "days_left": days_left
        })

    return jsonify(ok=True, certificates=certs)


@app.route("/api/my-assessments")
@login_required
def api_my_assessments():
    """Assessments available to the logged-in learner, with their best result."""
    u = current_user()
    db = get_db()
    rows = db.execute("SELECT * FROM assessments WHERE active=1 AND (status IS NULL OR status='live') ORDER BY created_at DESC").fetchall()
    out = []
    for a in rows:
        if not _assessment_allowed_for(a, u):
            continue
        best = db.execute(
            "SELECT MAX(percent) p, MAX(passed) passed FROM assessment_results "
            "WHERE assessment_id=? AND emp_id=?", (a["id"], u["emp_id"])
        ).fetchone()
        pool = db.execute("SELECT COUNT(*) c FROM questions WHERE assessment_id=?", (a["id"],)).fetchone()["c"]
        out.append({
            "id": a["id"], "title": a["title"], "description": a["description"],
            "num_questions": a["num_questions"], "pass_percent": a["pass_percent"],
            "time_limit": a["time_limit"], "pool": pool, "ready": (pool > 0),
            "best": best["p"] if best and best["p"] is not None else None,
            "passed": bool(best["passed"]) if best and best["passed"] else False
        })
    return jsonify(ok=True, assessments=out)


@app.route("/api/start-assessment")
@login_required
def api_start_assessment():
    """Return a random, shuffled subset of questions for this learner.
    Correct answers are NOT sent to the browser — scoring happens server-side."""
    u = current_user()
    aid = request.args.get("id")
    db = get_db()
    a = db.execute("SELECT * FROM assessments WHERE id=? AND active=1", (aid,)).fetchone()
    if not a:
        return jsonify(ok=False, msg="Assessment not available."), 404
    if not _assessment_allowed_for(a, u):
        return jsonify(ok=False, msg="This assessment is not assigned to your role."), 403

    qs = db.execute("SELECT * FROM questions WHERE assessment_id=?", (aid,)).fetchall()
    qs = list(qs)
    # Guard: an assessment with NO questions must not open as a blank exam with a
    # running timer. Tell the learner it's not ready instead.
    if not qs:
        return jsonify(ok=False,
                       msg="This assessment has no questions yet. Please contact your admin / trainer — it isn't ready to take."), 400

    # Which language did the learner pick? ('en' or ta/te/hi/kn). Only use a
    # translation when it's APPROVED for that question; otherwise show English.
    lang = (request.args.get("lang") or "en").strip().lower()
    if lang not in ASSESS_LANGS:
        lang = "en"

    def _loc(q, base):
        """Return the chosen-language text for a field ('question' or 'opt_a'
        etc.), falling back to English if there's no approved translation."""
        if lang == "en":
            return q[base]
        col = ("q_" + lang) if base == "question" else (base + "_" + lang)
        try:
            approved = ((q["tr_status"] if "tr_status" in q.keys() else "") == "approved")
            val = q[col] if col in q.keys() else None
        except Exception:
            approved, val = False, None
        if approved and (val or "").strip():
            return val
        return q[base]  # English fallback

    # Which languages are actually ready (approved) for this assessment, so the
    # learner's picker only offers languages that will really show up.
    avail = set()
    for q in qs:
        if (q["tr_status"] if "tr_status" in q.keys() else "") != "approved":
            continue
        for lc in ASSESS_LANG_ORDER:
            qcol = "q_" + lc
            if (qcol in q.keys()) and (q[qcol] or "").strip():
                avail.add(lc)
    languages = [{"code": "en", "label": "English"}] + [
        {"code": lc, "label": ASSESS_LANGS[lc][0]} for lc in ASSESS_LANG_ORDER if lc in avail]

    # If the client passes a fixed list of question ids (e.g. the learner is
    # switching language mid-exam), keep EXACTLY those questions in that order,
    # so only the on-screen language changes — their answers stay lined up.
    fixed = request.args.get("qids")
    if fixed:
        try:
            want_ids = [int(x) for x in fixed.split(",") if x.strip()]
        except ValueError:
            want_ids = []
        by_id = {q["id"]: q for q in qs}
        take = [by_id[i] for i in want_ids if i in by_id]
        if not take:                      # ids didn't match — fall back to normal
            _random.shuffle(qs); take = qs[: a["num_questions"]]
    else:
        _random.shuffle(qs)
        take = qs[: a["num_questions"]]

    out = []
    for q in take:
        # build options list and shuffle, keeping track of which is correct.
        # Only the DISPLAY text is localized; the original letter (_orig) that
        # scoring uses is untouched, so scoring is identical in every language.
        opts = [("A", _loc(q, "opt_a")), ("B", _loc(q, "opt_b"))]
        if q["opt_c"]:
            opts.append(("C", _loc(q, "opt_c")))
        if q["opt_d"]:
            opts.append(("D", _loc(q, "opt_d")))
        # On a language switch (fixed qids) keep the SAME option order as the
        # first time, so the learner's picks stay in the same slots — seed the
        # shuffle from the question id. A fresh attempt shuffles randomly.
        if fixed:
            _random.Random(q["id"]).shuffle(opts)
        else:
            _random.shuffle(opts)
        out.append({
            "qid": q["id"],
            "question": _loc(q, "question"),
            # send shuffled options with NEW display letters, hide original correct
            "options": [{"key": chr(65 + idx), "text": text, "_orig": orig}
                        for idx, (orig, text) in enumerate(opts)]
        })

    return jsonify(ok=True, assessment={
        "id": a["id"], "title": a["title"], "time_limit": a["time_limit"],
        "pass_percent": a["pass_percent"], "total": len(out),
        "lang": lang, "languages": languages
    }, questions=out)


@app.route("/api/submit-assessment", methods=["POST"])
@login_required
def api_submit_assessment():
    """Receive answers, score server-side, save result + per-question details, return pass/fail + cert data."""
    u = current_user()
    d = request.get_json(force=True)
    aid = d.get("assessment_id")
    answers = d.get("answers") or {}   # { qid: chosen_orig_letter }
    try:
        time_taken = int(d.get("time_taken") or 0)   # seconds spent, sent by browser
    except (ValueError, TypeError):
        time_taken = 0

    db = get_db()
    a = db.execute("SELECT * FROM assessments WHERE id=?", (aid,)).fetchone()
    if not a:
        return jsonify(ok=False, msg="Assessment not found."), 404

    # ---- Duplicate-submission guard ----
    # If this learner already submitted THIS assessment moments ago (e.g. they
    # tapped Submit several times because the network felt slow), don't record
    # another row. Return the result they already got. A genuine re-take later
    # is unaffected because it falls outside this short window.
    _recent = db.execute(
        "SELECT id, score, total, percent, passed FROM assessment_results "
        "WHERE assessment_id=? AND emp_id=? "
        "AND taken_at > ? ORDER BY id DESC LIMIT 1",
        (aid, u["emp_id"], (datetime.utcnow() - timedelta(seconds=60)).isoformat())
    ).fetchone()
    if _recent:
        _p = bool(_recent["passed"])
        return jsonify(ok=True, score=_recent["score"], total=_recent["total"],
                       percent=_recent["percent"], passed=_p,
                       pass_percent=a["pass_percent"],
                       new_certificates=[], renewed_certificates=[],
                       duplicate=True,
                       cert={
                           "name": u["name"], "emp_id": u["emp_id"],
                           "assessment": a["title"], "score": _recent["percent"],
                           "date": datetime.utcnow().strftime("%d %B %Y")
                       } if _p else None)
    qids = [int(k) for k in answers.keys()] if answers else []
    score = 0
    total = len(answers)

    # ---- Partial-submission guard ----
    # The result must contain a full set of answers. A glitched or premature
    # submit (network hiccup, questions not fully loaded, double-tap) can arrive
    # with only 1-2 answers; scoring that would let someone "pass" a 1-question
    # quiz at 100%. We work out how many questions this attempt SHOULD have had
    # (num_questions, capped at the actual pool) and reject anything short of it,
    # without saving a row — the learner simply retakes.
    try:
        _pool = db.execute("SELECT COUNT(*) c FROM questions WHERE assessment_id=?", (aid,)).fetchone()["c"]
    except Exception:
        _pool = 0
    try:
        _want = int(a["num_questions"] or 0)
    except (ValueError, TypeError):
        _want = 0
    expected = min(_want, _pool) if (_want > 0 and _pool > 0) else (_pool or _want)
    # allow a tiny tolerance of 0 (must answer all served questions); if we
    # couldn't determine an expected count, fall back to a sane floor of 5.
    min_required = expected if expected > 0 else 5
    if total < min_required:
        return jsonify(ok=False, incomplete=True,
                       msg=("This attempt didn't record all your answers "
                            "(received %d of %d). Nothing was saved — please "
                            "take the assessment again." % (total, min_required))), 400

    qinfo = {}   # qid -> full question row (for saving details)
    if qids:
        placeholders = ",".join("?" * len(qids))
        qrows = db.execute(
            f"SELECT id, question, opt_a, opt_b, opt_c, opt_d, correct, category "
            f"FROM questions WHERE id IN ({placeholders})", qids
        ).fetchall()
        qinfo = {r["id"]: r for r in qrows}
        for qid_str, chosen in answers.items():
            qid = int(qid_str)
            r = qinfo.get(qid)
            if r and str(chosen).upper() == r["correct"]:
                score += 1

    percent = round((score / total) * 100) if total else 0
    passed = 1 if percent >= a["pass_percent"] else 0
    now_iso = datetime.utcnow().isoformat()

    # Save the summary result and get its id back (for linking the details).
    # Wrapped so a transient database blip (e.g. the free-plan server was just
    # waking up) returns a clean "please try again" instead of a 500 error page
    # that the app can't read. Nothing is half-saved: on failure we roll back.
    # which language the learner took the exam in (sent by the exam page)
    _elang = (d.get("lang") or "en").strip().lower()
    if _elang not in ASSESS_LANGS:
        _elang = "en"
    try:
        cur = db.execute(
            "INSERT INTO assessment_results (assessment_id,emp_id,score,total,percent,passed,taken_at,time_taken,exam_lang) "
            "VALUES (?,?,?,?,?,?,?,?,?) RETURNING id",
            (aid, u["emp_id"], score, total, percent, passed, now_iso, time_taken, _elang)
        )
        result_id = cur.fetchone()["id"]

        # Save each question's detail (what they chose, correct answer, right/wrong)
        def _letter_text(row, letter):
            m = {"A": row["opt_a"], "B": row["opt_b"], "C": row["opt_c"], "D": row["opt_d"]}
            return m.get((letter or "").upper(), "")

        for qid_str, chosen in answers.items():
            qid = int(qid_str)
            r = qinfo.get(qid)
            if not r:
                continue
            chosen_u = str(chosen).upper()
            is_correct = 1 if chosen_u == r["correct"] else 0
            chosen_full = f"{chosen_u}. {_letter_text(r, chosen_u)}" if chosen_u else "(no answer)"
            correct_full = f"{r['correct']}. {_letter_text(r, r['correct'])}"
            db.execute(
                "INSERT INTO answer_details (result_id,assessment_id,emp_id,question_id,question_text,chosen,correct,is_correct,category,taken_at) "
                "VALUES (?,?,?,?,?,?,?,?,?,?)",
                (result_id, aid, u["emp_id"], qid, r["question"], chosen_full, correct_full,
                 is_correct, r["category"] or "", now_iso)
            )
        db.commit()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        return jsonify(ok=False,
                       msg="Your answers couldn't be saved just now — the connection may have dropped. Please tap Submit once more."), 503

    # Passing an assessment may complete a certificate track, or renew one on a
    # re-take. The result is already safely saved above, so if this extra step
    # hits a snag we don't fail the whole submission — the learner still passed.
    new_certs, renewed_certs = [], []
    if passed:
        try:
            new_certs = _check_and_issue_tracks(u["emp_id"])
            renewed_certs = _process_retakes(u["emp_id"], a["id"])
        except Exception:
            new_certs, renewed_certs = [], []

    return jsonify(ok=True, score=score, total=total, percent=percent,
                   passed=bool(passed), pass_percent=a["pass_percent"],
                   new_certificates=new_certs,
                   renewed_certificates=renewed_certs,
                   cert={
                       "name": u["name"], "emp_id": u["emp_id"],
                       "assessment": a["title"], "score": percent,
                       "date": datetime.utcnow().strftime("%d %B %Y")
                   } if passed else None)


# ===============================================================
#  NEW — DELIVERY 2: Content Management (modules + videos)
# ===============================================================

def _can_manage_content():
    """Admin OR instructor may add content. Returns the user row or None."""
    u = current_user()
    if u is None:
        return None
    if u["role"] in ("admin", "instructor"):
        return u
    return None


def _content_visible_for(item, u):
    # Instructors and admins are learning the whole system — show them everything.
    try:
        if u and u["role"] in ("admin", "instructor"):
            return True
    except Exception:
        pass
    roles = (item["roles"] or "all").strip().lower()
    if roles in ("", "all"):
        return True
    desg = (u["designation"] or "").lower()
    allowed = [r.strip().lower() for r in roles.split(",")]
    return any(a and a in desg for a in allowed)


# ---------- ADMIN/INSTRUCTOR: manage modules ----------
@app.route("/api/admin/modules")
@login_required
def api_admin_modules():
    """List all modules (admin/instructor view). Shows live + pending."""
    u = _can_manage_content()
    if u is None:
        return jsonify(ok=False, msg="Not allowed."), 403
    db = get_db()
    rows = db.execute("SELECT * FROM content_modules ORDER BY kind, sort_order, id").fetchall()
    vids = db.execute("SELECT * FROM videos ORDER BY sort_order, id").fetchall()
    return jsonify(ok=True, modules=[dict(r) for r in rows], videos=[dict(v) for v in vids],
                   role_choices=get_role_choices(), is_admin=(u["role"] == "admin"))


@app.route("/api/admin/upload-file", methods=["POST"])
@login_required
def api_admin_upload_file():
    """Receive a file from the admin/instructor and upload it to Supabase
    Storage. Returns the public URL, which the caller saves as the module link."""
    u = _can_manage_content()
    if u is None:
        return jsonify(ok=False, msg="Not allowed."), 403

    if "file" not in request.files:
        return jsonify(ok=False, msg="No file was selected."), 400
    f = request.files["file"]
    if not f or not f.filename:
        return jsonify(ok=False, msg="No file was selected."), 400

    # validate extension
    import os as _os
    name = f.filename
    ext = _os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_UPLOAD_EXT:
        return jsonify(ok=False, msg=f"File type {ext} is not allowed."), 400

    data = f.read()
    size_mb = len(data) / (1024 * 1024)
    if size_mb > MAX_UPLOAD_MB:
        return jsonify(ok=False, msg=f"File is too large ({size_mb:.1f} MB). Max is {MAX_UPLOAD_MB} MB."), 400

    if not SUPABASE_SECRET or not SUPABASE_URL:
        return jsonify(ok=False, msg="File storage is not configured. Please contact the administrator."), 500

    # Build a safe, unique object path inside the bucket
    import re as _re
    from datetime import datetime as _dt
    safe = _re.sub(r"[^A-Za-z0-9._-]", "_", name)
    stamp = _dt.utcnow().strftime("%Y%m%d%H%M%S")
    object_path = f"{stamp}_{safe}"

    # content type guess
    ctype_map = {
        ".pdf": "application/pdf",
        ".doc": "application/msword",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".ppt": "application/vnd.ms-powerpoint",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        ".xls": "application/vnd.ms-excel",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".gif": "image/gif", ".webp": "image/webp", ".txt": "text/plain",
    }
    ctype = ctype_map.get(ext, "application/octet-stream")

    # Upload to Supabase Storage via its REST endpoint
    import urllib.request
    import urllib.error
    upload_url = f"{SUPABASE_URL}/storage/v1/object/{SUPABASE_BUCKET}/{object_path}"
    req = urllib.request.Request(upload_url, data=data, method="POST")
    req.add_header("Authorization", f"Bearer {SUPABASE_SECRET}")
    req.add_header("apikey", SUPABASE_SECRET)
    req.add_header("Content-Type", ctype)
    req.add_header("x-upsert", "true")
    try:
        urllib.request.urlopen(req, timeout=60)
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode()[:200]
        except Exception:
            pass
        return jsonify(ok=False, msg=f"Upload failed ({e.code}). {body}"), 502
    except Exception as e:
        return jsonify(ok=False, msg=f"Upload error: {str(e)[:200]}"), 502

    # Public URL for the uploaded file
    public_url = f"{SUPABASE_URL}/storage/v1/object/public/{SUPABASE_BUCKET}/{object_path}"
    # a friendly label for the file type
    label = "pdf" if ext == ".pdf" else ext.lstrip(".")
    return jsonify(ok=True, url=public_url, filename=name, file_type=label,
                   msg="File uploaded.")


@app.route("/api/admin/save-module", methods=["POST"])
@login_required
def api_admin_save_module():
    """Create or update a module. Instructor uploads are 'pending' until admin approves."""
    u = _can_manage_content()
    if u is None:
        return jsonify(ok=False, msg="Not allowed."), 403
    d = request.get_json(force=True)
    mid = d.get("id")
    title = (d.get("title") or "").strip()
    desc = (d.get("description") or "").strip()
    link = (d.get("link") or "").strip()
    kind = (d.get("kind") or "induction").strip()
    file_type = (d.get("file_type") or "").strip()
    roles = (d.get("roles") or "all").strip() or "all"
    try:
        mins = int(d.get("min_minutes") or 0)
    except (ValueError, TypeError):
        mins = 0
    try:
        sort_order = int(d.get("sort_order") or 0)
    except (ValueError, TypeError):
        sort_order = 0

    if not title or not link:
        return jsonify(ok=False, msg="Title and link are required."), 400
    if kind not in ("induction", "training"):
        kind = "induction"

    # Admin content goes live; instructor content is pending approval
    status = "live" if u["role"] == "admin" else "pending"

    db = get_db()
    if mid:
        existing = db.execute("SELECT * FROM content_modules WHERE id=?", (mid,)).fetchone()
        if not existing:
            return jsonify(ok=False, msg="Module not found."), 404

        # ADMIN edit: applies immediately (stays live).
        if u["role"] == "admin":
            db.execute(
                "UPDATE content_modules SET kind=?,title=?,description=?,link=?,file_type=?,min_minutes=?,roles=?,sort_order=?,status='live' WHERE id=?",
                (kind, title, desc, link, file_type, mins, roles, sort_order, mid)
            )
            db.commit()
            return jsonify(ok=True, msg="Module updated.")

        # INSTRUCTOR edit of an EXISTING module:
        # keep the OLD version live and untouched; stage the NEW version as a
        # pending edit for admin approval (edit-approval workflow).
        import json as _json
        proposed = {
            "kind": kind, "title": title, "description": desc, "link": link,
            "file_type": file_type, "min_minutes": mins, "roles": roles,
            "sort_order": sort_order
        }
        # if the module is still pending, OR was sent back for changes,
        # update it in place and put it (back) into the pending queue.
        if existing["status"] in ("pending", "needs_changes"):
            db.execute(
                "UPDATE content_modules SET kind=?,title=?,description=?,link=?,file_type=?,min_minutes=?,roles=?,sort_order=?,status='pending' WHERE id=?",
                (kind, title, desc, link, file_type, mins, roles, sort_order, mid)
            )
            db.commit()
            resubmit = existing["status"] == "needs_changes"
            return jsonify(ok=True, msg=("Resubmitted for admin approval." if resubmit else "Changes saved — still pending admin approval."))

        # live module: stage the edit, don't touch the live copy
        # replace any earlier pending edit for the same module
        db.execute(
            "UPDATE pending_actions SET status='rejected' "
            "WHERE action_type='edit' AND target_type='module' AND target_id=? AND status='pending'",
            (str(mid),)
        )
        db.execute(
            "INSERT INTO pending_actions (action_type,target_type,target_id,target_label,payload,"
            "requested_by,requested_by_name,status,created_at) "
            "VALUES ('edit','module',?,?,?,?,?,'pending',?)",
            (str(mid), title, _json.dumps(proposed), u["emp_id"], u["name"],
             datetime.utcnow().isoformat())
        )
        db.commit()
        return jsonify(ok=True, msg="Edit submitted for admin approval. The current version stays live until approved.")
    else:
        db.execute(
            "INSERT INTO content_modules (kind,title,description,link,file_type,min_minutes,roles,sort_order,status,created_by,created_at) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
            (kind, title, desc, link, file_type, mins, roles, sort_order, status, u["emp_id"], datetime.utcnow().isoformat())
        )
        db.commit()
        msg = "Module added and live." if status == "live" else "Module submitted — pending admin approval."
        return jsonify(ok=True, msg=msg)


@app.route("/api/admin/approve-module", methods=["POST"])
@admin_required
def api_admin_approve_module():
    d = request.get_json(force=True)
    mid = d.get("id")
    db = get_db()
    db.execute("UPDATE content_modules SET status='live' WHERE id=?", (mid,))
    db.commit()
    return jsonify(ok=True, msg="Module approved and live.")


@app.route("/api/admin/approve-assessment", methods=["POST"])
@admin_required
def api_admin_approve_assessment():
    d = request.get_json(force=True)
    db = get_db()
    db.execute("UPDATE assessments SET status='live' WHERE id=?", (d.get("id"),))
    db.commit()
    return jsonify(ok=True, msg="Assessment approved and live.")


@app.route("/api/admin/decline-assessment", methods=["POST"])
@admin_required
def api_admin_decline_assessment():
    """Decline a pending assessment: kept in the system but not live."""
    d = request.get_json(force=True)
    db = get_db()
    db.execute("UPDATE assessments SET status='declined' WHERE id=?", (d.get("id"),))
    db.commit()
    return jsonify(ok=True, msg="Declined. The assessment is kept but not live.")


@app.route("/api/admin/decline-content", methods=["POST"])
@admin_required
def api_admin_decline_content():
    """Decline pending content: it is KEPT in the system but marked 'declined'
    so it leaves the Approvals tab and does not go live to learners."""
    d = request.get_json(force=True)
    kind = (d.get("kind") or "").strip()   # 'module' | 'video' | 'cert'
    cid = d.get("id")
    db = get_db()
    if kind == "module":
        db.execute("UPDATE content_modules SET status='declined' WHERE id=?", (cid,))
    elif kind == "video":
        db.execute("UPDATE videos SET status='declined' WHERE id=?", (cid,))
    elif kind == "cert":
        db.execute("UPDATE certificate_tracks SET status='declined' WHERE id=?", (cid,))
    else:
        return jsonify(ok=False, msg="Unknown content type."), 400
    db.commit()
    return jsonify(ok=True, msg="Declined. The item is kept but not live.")


@app.route("/api/admin/delete-module", methods=["POST"])
@login_required
def api_admin_delete_module():
    u = _can_manage_content()
    if u is None:
        return jsonify(ok=False, msg="Not allowed."), 403
    d = request.get_json(force=True)
    mid = d.get("id")
    db = get_db()
    m = db.execute("SELECT title FROM content_modules WHERE id=?", (mid,)).fetchone()
    if not m:
        return jsonify(ok=False, msg="Module not found."), 404
    if u["role"] == "instructor":
        _queue_delete_request("module", mid, m["title"])
        return jsonify(ok=True, msg="Delete request sent for admin approval.")
    db.execute("DELETE FROM content_modules WHERE id=?", (mid,))
    db.execute("DELETE FROM module_completions WHERE module_id=?", (mid,))
    db.commit()
    return jsonify(ok=True, msg="Module deleted.")


# ---------- ADMIN/INSTRUCTOR: manage videos ----------
@app.route("/api/admin/save-video", methods=["POST"])
@login_required
def api_admin_save_video():
    u = _can_manage_content()
    if u is None:
        return jsonify(ok=False, msg="Not allowed."), 403
    d = request.get_json(force=True)
    vid = d.get("id")
    title = (d.get("title") or "").strip()
    desc = (d.get("description") or "").strip()
    link = (d.get("link") or "").strip()
    roles = (d.get("roles") or "all").strip() or "all"
    try:
        sort_order = int(d.get("sort_order") or 0)
    except (ValueError, TypeError):
        sort_order = 0
    if not title or not link:
        return jsonify(ok=False, msg="Title and link are required."), 400

    status = "live" if u["role"] == "admin" else "pending"
    db = get_db()
    if vid:
        existing = db.execute("SELECT * FROM videos WHERE id=?", (vid,)).fetchone()
        if not existing:
            return jsonify(ok=False, msg="Video not found."), 404
        if u["role"] == "admin":
            db.execute("UPDATE videos SET title=?,description=?,link=?,roles=?,sort_order=?,status='live' WHERE id=?",
                       (title, desc, link, roles, sort_order, vid))
            db.commit()
            return jsonify(ok=True, msg="Video saved.")
        # instructor editing
        import json as _json
        proposed = {"title": title, "description": desc, "link": link,
                    "roles": roles, "sort_order": sort_order}
        if existing["status"] in ("pending", "needs_changes"):
            db.execute("UPDATE videos SET title=?,description=?,link=?,roles=?,sort_order=?,status='pending' WHERE id=?",
                       (title, desc, link, roles, sort_order, vid))
            db.commit()
            resubmit = existing["status"] == "needs_changes"
            return jsonify(ok=True, msg=("Resubmitted for admin approval." if resubmit else "Changes saved — still pending admin approval."))
        db.execute("UPDATE pending_actions SET status='rejected' WHERE action_type='edit' AND target_type='video' AND target_id=? AND status='pending'", (str(vid),))
        db.execute("INSERT INTO pending_actions (action_type,target_type,target_id,target_label,payload,requested_by,requested_by_name,status,created_at) "
                   "VALUES ('edit','video',?,?,?,?,?,'pending',?)",
                   (str(vid), title, _json.dumps(proposed), u["emp_id"], u["name"], datetime.utcnow().isoformat()))
        db.commit()
        return jsonify(ok=True, msg="Edit submitted for admin approval. The current version stays live until approved.")
    else:
        db.execute("INSERT INTO videos (title,description,link,roles,sort_order,status,created_by,created_at) VALUES (?,?,?,?,?,?,?,?)",
                   (title, desc, link, roles, sort_order, status, u["emp_id"], datetime.utcnow().isoformat()))
    db.commit()
    return jsonify(ok=True, msg="Video saved." + ("" if status == "live" or vid else " Pending admin approval."))


@app.route("/api/admin/approve-video", methods=["POST"])
@admin_required
def api_admin_approve_video():
    d = request.get_json(force=True)
    vid = d.get("id")
    db = get_db()
    db.execute("UPDATE videos SET status='live' WHERE id=?", (vid,))
    db.commit()
    return jsonify(ok=True)


@app.route("/api/admin/delete-video", methods=["POST"])
@login_required
def api_admin_delete_video():
    u = _can_manage_content()
    if u is None:
        return jsonify(ok=False, msg="Not allowed."), 403
    d = request.get_json(force=True)
    vid = d.get("id")
    db = get_db()
    v = db.execute("SELECT title FROM videos WHERE id=?", (vid,)).fetchone()
    if not v:
        return jsonify(ok=False, msg="Video not found."), 404
    if u["role"] == "instructor":
        _queue_delete_request("video", vid, v["title"])
        return jsonify(ok=True, msg="Delete request sent for admin approval.")
    db.execute("DELETE FROM videos WHERE id=?", (vid,))
    db.commit()
    return jsonify(ok=True)


# ---------- LEARNER: view modules + videos ----------
@app.route("/api/content/<kind>")
@login_required
def api_content(kind):
    """Learner-facing modules of a kind ('induction' or 'training'), with completion state."""
    u = current_user()
    if kind not in ("induction", "training"):
        return jsonify(ok=False, msg="Unknown content type."), 400
    db = get_db()
    rows = db.execute(
        "SELECT * FROM content_modules WHERE kind=? AND status='live' ORDER BY sort_order, id", (kind,)
    ).fetchall()
    done = {r["module_id"] for r in db.execute(
        "SELECT module_id FROM module_completions WHERE emp_id=?", (u["emp_id"],)).fetchall()}
    out = []
    for m in rows:
        if not _content_visible_for(m, u):
            continue
        d = dict(m); d["completed"] = m["id"] in done
        out.append(d)
    return jsonify(ok=True, modules=out)


@app.route("/api/content/videos")
@login_required
def api_content_videos():
    u = current_user()
    db = get_db()
    rows = db.execute("SELECT * FROM videos WHERE status='live' ORDER BY sort_order, id").fetchall()
    done = {r["video_id"] for r in db.execute(
        "SELECT video_id FROM video_completions WHERE emp_id=?", (u["emp_id"],)).fetchall()}
    out = []
    for v in rows:
        if not _content_visible_for(v, u):
            continue
        d = dict(v); d["completed"] = v["id"] in done
        out.append(d)
    return jsonify(ok=True, videos=out)


@app.route("/api/content/complete-video", methods=["POST"])
@login_required
def api_content_complete_video():
    """Mark a video watched for this learner (the 'Mark as watched' button)."""
    u = current_user()
    d = request.get_json(force=True)
    vid = d.get("video_id")
    if not vid:
        return jsonify(ok=False, msg="Missing video."), 400
    db = get_db()
    already = db.execute(
        "SELECT id FROM video_completions WHERE video_id=? AND emp_id=?", (vid, u["emp_id"])
    ).fetchone()
    if not already:
        db.execute(
            "INSERT INTO video_completions (video_id, emp_id, completed_at) VALUES (?,?,?)",
            (vid, u["emp_id"], datetime.utcnow().isoformat())
        )
        db.commit()
    return jsonify(ok=True)


@app.route("/api/content/complete", methods=["POST"])
@login_required
def api_content_complete():
    """Mark a module complete for this learner (called after the timer elapses)."""
    u = current_user()
    d = request.get_json(force=True)
    mid = d.get("module_id")
    if not mid:
        return jsonify(ok=False, msg="Missing module."), 400
    db = get_db()
    already = db.execute("SELECT 1 FROM module_completions WHERE module_id=? AND emp_id=?",
                         (mid, u["emp_id"])).fetchone()
    if not already:
        db.execute("INSERT INTO module_completions (module_id,emp_id,completed_at) VALUES (?,?,?)",
                   (mid, u["emp_id"], datetime.utcnow().isoformat()))
        db.commit()
    # check if this completion earned any track certificate
    newly = _check_and_issue_tracks(u["emp_id"])
    return jsonify(ok=True, msg="Marked complete.", new_certificates=newly)


# ===============================================================
#  Certificate Tracks (completion certificates) — Delivery
# ===============================================================

def _check_and_issue_tracks(emp_id):
    """Check all live tracks for this user; issue any newly-earned certificates.
    Returns list of newly issued cert names."""
    db = get_db()
    u = db.execute("SELECT * FROM users WHERE emp_id=?", (emp_id,)).fetchone()
    if not u:
        return []
    tracks = db.execute("SELECT * FROM certificate_tracks WHERE status='live'").fetchall()
    newly = []
    for t in tracks:
        # already issued?
        got = db.execute("SELECT 1 FROM issued_certificates WHERE track_id=? AND emp_id=?",
                         (t["id"], emp_id)).fetchone()
        if got:
            continue
        # does this track apply to the user's role?
        roles = (t["roles"] or "all").strip().lower()
        if roles not in ("", "all"):
            desg = (u["designation"] or "").lower()
            allowed = [r.strip().lower() for r in roles.split(",")]
            if not any(a and a in desg for a in allowed):
                continue

        qualifies = True

        # requirement 1: complete all matching live modules of this kind+roles
        if t["require_modules"]:
            mods = db.execute("SELECT * FROM content_modules WHERE kind=? AND status='live'",
                              (t["kind"],)).fetchall()
            # filter modules that apply to this user's role
            relevant = []
            for m in mods:
                mroles = (m["roles"] or "all").strip().lower()
                if mroles in ("", "all"):
                    relevant.append(m)
                else:
                    desg = (u["designation"] or "").lower()
                    if any(a.strip() and a.strip() in desg for a in mroles.split(",")):
                        relevant.append(m)
            if len(relevant) == 0:
                qualifies = False  # nothing to complete yet
            else:
                done_ids = {r["module_id"] for r in db.execute(
                    "SELECT module_id FROM module_completions WHERE emp_id=?", (emp_id,)).fetchall()}
                for m in relevant:
                    if m["id"] not in done_ids:
                        qualifies = False
                        break

        # requirement 2: pass a specific assessment (if set)
        if qualifies and t["require_assessment_id"]:
            passed = db.execute(
                "SELECT 1 FROM assessment_results WHERE emp_id=? AND assessment_id=? AND passed=1 LIMIT 1",
                (emp_id, t["require_assessment_id"])).fetchone()
            if not passed:
                qualifies = False

        if qualifies:
            db.execute("INSERT INTO issued_certificates (track_id,emp_id,cert_name,issued_at) VALUES (?,?,?,?)",
                       (t["id"], emp_id, t["cert_name"], datetime.utcnow().isoformat()))
            newly.append(t["cert_name"])

    if newly:
        db.commit()
    return newly


def _process_retakes(emp_id, assessment_id):
    """If the assessment just passed is a track's RE-TAKE assessment, renew that
    certificate: stamp a fresh issue date (today), resetting its validity period.
    Returns list of renewed certificate names."""
    db = get_db()
    try:
        tracks = db.execute(
            "SELECT * FROM certificate_tracks WHERE status='live' AND retake_assessment_id=?",
            (assessment_id,)
        ).fetchall()
    except Exception:
        return []
    renewed = []
    for t in tracks:
        # only renew if they already hold this certificate (re-take is for renewal)
        existing = db.execute(
            "SELECT id FROM issued_certificates WHERE track_id=? AND emp_id=? ORDER BY issued_at DESC LIMIT 1",
            (t["id"], emp_id)
        ).fetchone()
        now = datetime.utcnow().isoformat()
        if existing:
            db.execute("UPDATE issued_certificates SET issued_at=? WHERE id=?", (now, existing["id"]))
        else:
            # they passed the re-take without ever holding it — issue it fresh
            db.execute("INSERT INTO issued_certificates (track_id,emp_id,cert_name,issued_at) VALUES (?,?,?,?)",
                       (t["id"], emp_id, t["cert_name"], now))
        renewed.append(t["cert_name"])
    if renewed:
        db.commit()
    return renewed


@app.route("/api/admin/cert-tracks")
@login_required
def api_admin_cert_tracks():
    """List certificate tracks (admin/instructor)."""
    u = _can_manage_content()
    if u is None:
        return jsonify(ok=False, msg="Not allowed."), 403
    db = get_db()
    rows = db.execute("SELECT * FROM certificate_tracks ORDER BY created_at DESC").fetchall()
    # attach assessment titles + issue counts
    out = []
    for t in rows:
        d = dict(t)
        if t["require_assessment_id"]:
            a = db.execute("SELECT title FROM assessments WHERE id=?", (t["require_assessment_id"],)).fetchone()
            d["assessment_title"] = a["title"] if a else "(deleted)"
        else:
            d["assessment_title"] = None
        d["issued_count"] = db.execute("SELECT COUNT(*) c FROM issued_certificates WHERE track_id=?", (t["id"],)).fetchone()["c"]
        out.append(d)
    # also send assessments list for the dropdown
    assessments = db.execute("SELECT id,title FROM assessments ORDER BY title").fetchall()
    return jsonify(ok=True, tracks=out, assessments=[dict(a) for a in assessments],
                   role_choices=get_role_choices(), is_admin=(u["role"] == "admin"))


@app.route("/api/admin/save-cert-track", methods=["POST"])
@login_required
def api_admin_save_cert_track():
    u = _can_manage_content()
    if u is None:
        return jsonify(ok=False, msg="Not allowed."), 403
    d = request.get_json(force=True)
    tid = d.get("id")
    cert_name = (d.get("cert_name") or "").strip()
    kind = (d.get("kind") or "training").strip()
    roles = (d.get("roles") or "all").strip() or "all"
    require_modules = 1 if d.get("require_modules", True) else 0
    req_assess = d.get("require_assessment_id")
    if req_assess in ("", "none", "0", 0):
        req_assess = None
    retake_assess = d.get("retake_assessment_id")
    if retake_assess in ("", "none", "0", 0):
        retake_assess = None
    # validity period in months (blank/0 stored as NULL = admin must set one later)
    try:
        valid_months = int(d.get("valid_months")) if str(d.get("valid_months") or "").strip() else None
    except (ValueError, TypeError):
        valid_months = None
    if valid_months is not None and valid_months <= 0:
        valid_months = None

    if not cert_name:
        return jsonify(ok=False, msg="Certificate name is required."), 400
    if kind not in ("induction", "training"):
        kind = "training"
    if not require_modules and not req_assess:
        return jsonify(ok=False, msg="Pick at least one requirement (modules and/or an assessment)."), 400

    status = "live" if u["role"] == "admin" else "pending"
    db = get_db()
    if tid:
        existing = db.execute("SELECT * FROM certificate_tracks WHERE id=?", (tid,)).fetchone()
        if not existing:
            return jsonify(ok=False, msg="Certificate track not found."), 404
        if u["role"] == "admin":
            db.execute("UPDATE certificate_tracks SET cert_name=?,kind=?,roles=?,require_modules=?,require_assessment_id=?,retake_assessment_id=?,valid_months=?,status='live' WHERE id=?",
                       (cert_name, kind, roles, require_modules, req_assess, retake_assess, valid_months, tid))
            db.commit()
            return jsonify(ok=True, msg="Certificate track saved.")
        # instructor editing
        import json as _json
        proposed = {"cert_name": cert_name, "kind": kind, "roles": roles,
                    "require_modules": require_modules, "require_assessment_id": req_assess,
                    "retake_assessment_id": retake_assess, "valid_months": valid_months}
        if existing["status"] in ("pending", "needs_changes"):
            db.execute("UPDATE certificate_tracks SET cert_name=?,kind=?,roles=?,require_modules=?,require_assessment_id=?,retake_assessment_id=?,valid_months=?,status='pending' WHERE id=?",
                       (cert_name, kind, roles, require_modules, req_assess, retake_assess, valid_months, tid))
            db.commit()
            resubmit = existing["status"] == "needs_changes"
            return jsonify(ok=True, msg=("Resubmitted for admin approval." if resubmit else "Changes saved — still pending admin approval."))
        db.execute("UPDATE pending_actions SET status='rejected' WHERE action_type='edit' AND target_type='cert' AND target_id=? AND status='pending'", (str(tid),))
        db.execute("INSERT INTO pending_actions (action_type,target_type,target_id,target_label,payload,requested_by,requested_by_name,status,created_at) "
                   "VALUES ('edit','cert',?,?,?,?,?,'pending',?)",
                   (str(tid), cert_name, _json.dumps(proposed), u["emp_id"], u["name"], datetime.utcnow().isoformat()))
        db.commit()
        return jsonify(ok=True, msg="Edit submitted for admin approval. The current version stays live until approved.")
    else:
        db.execute("INSERT INTO certificate_tracks (cert_name,kind,roles,require_modules,require_assessment_id,retake_assessment_id,valid_months,status,created_by,created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                   (cert_name, kind, roles, require_modules, req_assess, retake_assess, valid_months, status, u["emp_id"], datetime.utcnow().isoformat()))
    db.commit()
    msg = "Certificate track saved." if status == "live" else "Track submitted — pending admin approval."
    return jsonify(ok=True, msg=msg)


@app.route("/api/admin/approve-cert-track", methods=["POST"])
@admin_required
def api_admin_approve_cert_track():
    d = request.get_json(force=True)
    db = get_db()
    db.execute("UPDATE certificate_tracks SET status='live' WHERE id=?", (d.get("id"),))
    db.commit()
    return jsonify(ok=True, msg="Track approved.")


@app.route("/api/admin/delete-cert-track", methods=["POST"])
@login_required
def api_admin_delete_cert_track():
    u = _can_manage_content()
    if u is None:
        return jsonify(ok=False, msg="Not allowed."), 403
    d = request.get_json(force=True)
    db = get_db()
    db.execute("DELETE FROM certificate_tracks WHERE id=?", (d.get("id"),))
    db.execute("DELETE FROM issued_certificates WHERE track_id=?", (d.get("id"),))
    db.commit()
    return jsonify(ok=True, msg="Track deleted.")


# ---------------------------------------------------------------
#  OJT module (lives in ojt.py) — Phase 1 post-training tracking
# ---------------------------------------------------------------
from ojt import init_ojt
init_ojt(app, get_db, current_user)

# ---------------------------------------------------------------
#  Daily Route Audit module (lives in audit.py)
# ---------------------------------------------------------------
from audit import init_audit
init_audit(app, get_db, current_user)

# ---------------------------------------------------------------
#  Home dashboard module (dashboard.py)
# ---------------------------------------------------------------
from dashboard import init_dashboard
init_dashboard(app, get_db, current_user)

# ---------------------------------------------------------------
#  Training credit / trainer productivity (training_credit.py)
# ---------------------------------------------------------------
from training_credit import init_training_credit
init_training_credit(app, get_db, current_user)

# ---------------------------------------------------------------
#  Reporting hierarchy / "My Team" visibility (hierarchy.py)
# ---------------------------------------------------------------
from hierarchy import init_hierarchy
init_hierarchy(app, get_db, current_user)

from analytics import init_analytics
init_analytics(app, get_db, current_user)

# ---------------------------------------------------------------
#  Daily EOD report for the HR managers WhatsApp group (eod_report.py)
# ---------------------------------------------------------------
from eod_report import init_eod_report
init_eod_report(app, get_db, current_user)


# ---------------------------------------------------------------
#  Start
# ---------------------------------------------------------------
init_db()

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=False)