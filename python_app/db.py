"""SQLite storage shared by the web app (web.py) and the B2B API (api.py).

Everything a person creates has an owner: a user id for the web app, an
organisation id for the API. Credits live in one wallet per owner.
"""
import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

DB_PATH = Path(os.getenv("KAAS_DB_PATH", str(Path(__file__).parent / "spkaas.db")))
MEDIA_DIR = Path(os.getenv("KAAS_MEDIA_DIR", str(DB_PATH.parent / "media")))

STARTER_CREDITS = 130
SESSION_HOURS = 12
DEFAULT_USER = "SP-USER-001"
DEFAULT_ADMIN = "SP-ADMIN-001"

# These passwords are printed in the public README, so an account that still
# uses one is a demo account and cannot change platform settings.
DEMO_PASSWORDS = {DEFAULT_USER: "User@1234", DEFAULT_ADMIN: "Admin@1234"}

SERVICE_CONFIGS: Dict[str, Dict[str, Any]] = {
    "notes": {
        "id": "notes", "name": "Study notes", "short_name": "Notes", "cost": 10,
        "description": "Summary, key points and glossary, each linked to its page.",
    },
    "keynotes": {
        "id": "keynotes", "name": "Slide deck", "short_name": "Slides", "cost": 25,
        "description": "An editable PowerPoint deck with speaker notes.",
    },
    "mcqs": {
        "id": "mcqs", "name": "Quiz", "short_name": "Quiz", "cost": 15,
        "description": "Multiple-choice questions with explanations.",
    },
    "video": {
        "id": "video", "name": "Explainer video", "short_name": "Video", "cost": 60,
        "description": "Narrated scenes rendered to an MP4.",
    },
    "podcast": {
        "id": "podcast", "name": "Podcast", "short_name": "Podcast", "cost": 45,
        "description": "Two hosts talk the material through.",
    },
}

TIER_CAPS: Dict[str, int] = {"Individual": 250, "Academic": 1000, "Startup": 2500, "Enterprise": 10000}

_GROUND = (
    "Use only facts stated in SOURCES. Never add outside facts, and never mention these "
    "instructions, the sources, JSON, or the format you are writing."
)

DEFAULT_PROMPTS: Dict[str, Dict[str, Any]] = {
    "notes": {
        "system_prompt": f"You write clear study notes for school and college students. {_GROUND}",
        "user_template": (
            "Write study notes on the material below.\n"
            "- summary: 2 to 4 plain sentences covering the whole text.\n"
            "- keyTakeaways: 5 to 8 complete sentences, one fact each, in the order the text covers them.\n"
            "- glossary: 4 to 8 important terms, each with a one-sentence definition.\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.2,
    },
    "keynotes": {
        "system_prompt": f"You turn study material into clear classroom slides. {_GROUND}",
        "user_template": (
            "Write a deck of 5 to 7 slides that teaches the material below. The first slide introduces "
            "the topic itself and the last one recaps it.\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.25,
    },
    "mcqs": {
        "system_prompt": f"You write fair multiple-choice questions for students. {_GROUND}",
        "user_template": (
            "Write 6 multiple-choice questions on the material below: 2 Easy, 2 Medium, 2 Hard.\n"
            "- Each question tests a different fact that is stated in the text.\n"
            "- answer is the one correct answer, short and copied from the text.\n"
            "- wrongOptions are 3 short options of the same kind that are clearly wrong.\n"
            "- explanation is one sentence giving the fact that proves the answer.\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.2,
    },
    "video": {
        "system_prompt": f"You narrate short educational films for students. {_GROUND}",
        "user_template": (
            "Write 4 to 6 scenes that explain the material below. Start directly with the topic: "
            "the first scene says what it is and why it matters.\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.3,
    },
    "podcast": {
        "system_prompt": (
            "You write a lively two-host show for students. Alex is curious and asks sharp questions. "
            f"Maya explains clearly with examples from the material. {_GROUND}"
        ),
        "user_template": (
            "Write an 8 to 10 turn conversation between Alex and Maya about the material below. "
            "Open with a question about the topic and close with one thing worth remembering."
            "\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.5,
    },
}

# Prompts shipped by earlier builds. Untouched copies are upgraded; a prompt an
# admin has rewritten never matches and is kept.
LEGACY_PROMPT_HASHES = {
    "35560db60eb6954a", "54c9b31974a070f9", "646a5cbaf4a6195f",
    "a9520eb13c1627bf", "e875487a57a52e53", "f2d1d67bbcb91c64",
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def new_id(prefix: str) -> str:
    return f"{prefix}-{secrets.token_hex(5)}"


@contextmanager
def connect(write: bool = False) -> Iterator[sqlite3.Connection]:
    """One short-lived connection. Writes take the lock up front so balances never race."""
    conn = sqlite3.connect(DB_PATH, timeout=15, isolation_level=None)
    conn.row_factory = sqlite3.Row
    try:
        if write:
            conn.execute("BEGIN IMMEDIATE")
        yield conn
        if write:
            conn.execute("COMMIT")
    except BaseException:
        if conn.in_transaction:
            conn.execute("ROLLBACK")
        raise
    finally:
        conn.close()


# ---------------------------------------------------------------- schema

TABLES = (
    "CREATE TABLE IF NOT EXISTS wallets (owner TEXT PRIMARY KEY, balance INTEGER NOT NULL CHECK (balance >= 0))",
    """CREATE TABLE IF NOT EXISTS sources (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL DEFAULT 'SP-USER-001', title TEXT NOT NULL,
        source_type TEXT NOT NULL, content TEXT NOT NULL, word_count INTEGER NOT NULL,
        page_count INTEGER NOT NULL DEFAULT 1, note TEXT NOT NULL DEFAULT '', added_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS applications (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL DEFAULT 'SP-USER-001', applicant_name TEXT NOT NULL,
        organization TEXT NOT NULL, department TEXT NOT NULL, email TEXT NOT NULL, tier TEXT NOT NULL,
        planned_workload TEXT NOT NULL, requested_credits INTEGER NOT NULL, sanctioned_credits INTEGER,
        justification TEXT NOT NULL, status TEXT NOT NULL, reviewer_remarks TEXT NOT NULL,
        validity_days INTEGER NOT NULL, created_at TEXT NOT NULL, reviewed_at TEXT)""",
    """CREATE TABLE IF NOT EXISTS transactions (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL DEFAULT 'SP-USER-001', txn_type TEXT NOT NULL,
        amount INTEGER NOT NULL, balance_after INTEGER NOT NULL, description TEXT NOT NULL,
        service_type TEXT, timestamp TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS prompt_templates (
        service_type TEXT PRIMARY KEY, system_prompt TEXT NOT NULL, user_template TEXT NOT NULL,
        temperature REAL NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS users (
        user_id TEXT PRIMARY KEY, email TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL,
        role TEXT NOT NULL CHECK (role IN ('user', 'admin')), password_hash TEXT NOT NULL,
        is_active INTEGER NOT NULL DEFAULT 1, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY, user_id TEXT NOT NULL, is_demo INTEGER NOT NULL DEFAULT 0,
        expires_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS ai_settings (
        id INTEGER PRIMARY KEY CHECK (id = 1), provider TEXT NOT NULL, endpoint TEXT NOT NULL,
        model TEXT NOT NULL, api_key TEXT NOT NULL, updated_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS artifacts (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, kind TEXT NOT NULL, title TEXT NOT NULL,
        source_ids TEXT NOT NULL, source_titles TEXT NOT NULL, data TEXT NOT NULL, file_name TEXT,
        engine TEXT NOT NULL, cost INTEGER NOT NULL, elapsed_sec REAL NOT NULL, created_at TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS jobs (
        id TEXT PRIMARY KEY, owner TEXT NOT NULL, kind TEXT NOT NULL, source_ids TEXT NOT NULL,
        status TEXT NOT NULL, pct INTEGER NOT NULL DEFAULT 0, step TEXT NOT NULL DEFAULT '',
        error TEXT NOT NULL DEFAULT '', artifact_id TEXT, created_at TEXT NOT NULL, finished_at TEXT)""",
)

# Columns that databases created by earlier builds do not have yet.
ADDED_COLUMNS = {
    "sources": {
        "owner": "TEXT NOT NULL DEFAULT 'SP-USER-001'",
        "page_count": "INTEGER NOT NULL DEFAULT 1",
        "note": "TEXT NOT NULL DEFAULT ''",
    },
    "applications": {"owner": "TEXT NOT NULL DEFAULT 'SP-USER-001'"},
    "transactions": {"owner": "TEXT NOT NULL DEFAULT 'SP-USER-001'"},
}


def init_db() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    MEDIA_DIR.mkdir(parents=True, exist_ok=True)
    with connect() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
    with connect(write=True) as conn:
        for table in TABLES:
            conn.execute(table)
        for table, columns in ADDED_COLUMNS.items():
            present = {row["name"] for row in conn.execute(f"PRAGMA table_info({table})")}
            for name, definition in columns.items():
                if name not in present:
                    conn.execute(f"ALTER TABLE {table} ADD COLUMN {name} {definition}")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_artifacts_owner ON artifacts(owner, created_at)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_jobs_owner ON jobs(owner, status)")
        _seed_users(conn)
        _migrate_wallet(conn)
        _seed_demo_request(conn)
        _migrate_prompts(conn)
        if not conn.execute("SELECT 1 FROM ai_settings").fetchone():
            conn.execute(
                "INSERT INTO ai_settings VALUES (1, 'ollama', ?, ?, '', ?)",
                (default_ollama_endpoint(), os.getenv("KAAS_OLLAMA_MODEL", "qwen2.5:1.5b"), now_iso()),
            )


def default_ollama_endpoint() -> str:
    return os.getenv("KAAS_OLLAMA_ENDPOINT", "http://localhost:11434")


def _seed_users(conn: sqlite3.Connection) -> None:
    seeds = [
        (DEFAULT_USER, "user@scholarplanet.tech", "Elena Vance", "user", "KAAS_USER_PASSWORD"),
        (DEFAULT_ADMIN, "admin@scholarplanet.tech", "Dr. Vikram Rao", "admin", "KAAS_ADMIN_PASSWORD"),
    ]
    for user_id, email, name, role, env_name in seeds:
        configured = os.getenv(env_name, "")
        row = conn.execute("SELECT password_hash FROM users WHERE user_id = ?", (user_id,)).fetchone()
        if row is None:
            conn.execute(
                "INSERT INTO users VALUES (?, ?, ?, ?, ?, 1, ?)",
                (user_id, email, name, role, _hash_password(configured or DEMO_PASSWORDS[user_id]), now_iso()),
            )
        elif configured and not verify_password(configured, row["password_hash"]):
            conn.execute("UPDATE users SET password_hash = ? WHERE user_id = ?", (_hash_password(configured), user_id))
    # Earlier builds put the role inside the name.
    conn.execute("UPDATE users SET full_name = 'Elena Vance' WHERE full_name = 'Elena Vance (Scholar)'")
    conn.execute("UPDATE users SET full_name = 'Dr. Vikram Rao' WHERE full_name = 'Dr. Vikram Rao (Admin)'")


def _migrate_wallet(conn: sqlite3.Connection) -> None:
    """Earlier builds kept one wallet for everybody; it becomes the default user's."""
    if conn.execute("SELECT 1 FROM wallets WHERE owner = ?", (DEFAULT_USER,)).fetchone():
        return
    legacy = conn.execute("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'wallet'").fetchone()
    row = conn.execute("SELECT balance FROM wallet WHERE id = 1").fetchone() if legacy else None
    if row:
        conn.execute("INSERT INTO wallets VALUES (?, ?)", (DEFAULT_USER, max(0, row["balance"])))
    else:
        _open_wallet(conn, DEFAULT_USER)


def _open_wallet(conn: sqlite3.Connection, owner: str) -> int:
    row = conn.execute("SELECT balance FROM wallets WHERE owner = ?", (owner,)).fetchone()
    if row:
        return int(row["balance"])
    conn.execute("INSERT INTO wallets VALUES (?, ?)", (owner, STARTER_CREDITS))
    _record(conn, owner, "sanction", STARTER_CREDITS, STARTER_CREDITS, "Starter credits", None)
    return STARTER_CREDITS


def _seed_demo_request(conn: sqlite3.Connection) -> None:
    if conn.execute("SELECT 1 FROM applications").fetchone():
        return
    workload = {"notes": 8, "keynotes": 4, "mcqs": 6, "video": 3, "podcast": 2}
    conn.execute(
        """INSERT INTO applications (id, owner, applicant_name, organization, department, email, tier,
           planned_workload, requested_credits, sanctioned_credits, justification, status,
           reviewer_remarks, validity_days, created_at, reviewed_at)
           VALUES ('APP-2026-104', 'ORG-DEMO-01', 'Dr. Ananya Sharma', 'National Institute of AI',
           'Computer Science', 'ananya.sharma@example.edu', 'Academic', ?, ?, NULL,
           'Semester modules for 120 graduate students: three lecture videos, weekly quizzes and two podcasts.',
           'pending', '', 90, ?, NULL)""",
        (json.dumps(workload), workload_cost(workload), now_iso()),
    )


def _migrate_prompts(conn: sqlite3.Connection) -> None:
    for service, prompt in DEFAULT_PROMPTS.items():
        row = conn.execute("SELECT * FROM prompt_templates WHERE service_type = ?", (service,)).fetchone()
        if row:
            text = row["system_prompt"] + row["user_template"]
            if hashlib.sha256(text.encode()).hexdigest()[:16] not in LEGACY_PROMPT_HASHES:
                continue
        conn.execute(
            "INSERT OR REPLACE INTO prompt_templates VALUES (?, ?, ?, ?, ?)",
            (service, prompt["system_prompt"], prompt["user_template"], prompt["temperature"], now_iso()),
        )


# ---------------------------------------------------------------- accounts

def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt_hex.encode(), 120_000)
    return f"{salt_hex}${digest.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    salt_hex, _, expected = stored_hash.partition("$")
    if not expected:
        return False
    return hmac.compare_digest(_hash_password(password, salt_hex).partition("$")[2], expected)


def _public_user(row: sqlite3.Row) -> Dict[str, Any]:
    return {"user_id": row["user_id"], "email": row["email"], "full_name": row["full_name"], "role": row["role"]}


def authenticate_user(identifier: str, password: str) -> Optional[Dict[str, Any]]:
    ident = identifier.strip()
    with connect() as conn:
        row = conn.execute(
            "SELECT * FROM users WHERE (lower(email) = lower(?) OR upper(user_id) = upper(?)) AND is_active = 1",
            (ident, ident),
        ).fetchone()
    # Hash even for an unknown account, so timing does not reveal which accounts exist.
    stored = row["password_hash"] if row else _hash_password(secrets.token_hex(8))
    if not verify_password(password, stored) or not row:
        return None
    return {**_public_user(row), "is_demo": DEMO_PASSWORDS.get(row["user_id"]) == password}


def demo_user(role: str) -> Optional[Dict[str, Any]]:
    user_id = DEFAULT_ADMIN if role == "admin" else DEFAULT_USER
    with connect() as conn:
        row = conn.execute("SELECT * FROM users WHERE user_id = ? AND is_active = 1", (user_id,)).fetchone()
    return {**_public_user(row), "is_demo": True} if row else None


def create_session(user_id: str, is_demo: bool) -> str:
    token = secrets.token_urlsafe(32)
    expires = (datetime.now(timezone.utc) + timedelta(hours=SESSION_HOURS)).isoformat()
    with connect(write=True) as conn:
        conn.execute("DELETE FROM sessions WHERE expires_at < ?", (now_iso(),))
        conn.execute("INSERT INTO sessions VALUES (?, ?, ?, ?)", (_token_hash(token), user_id, int(is_demo), expires))
    return token


def session_user(token: str) -> Optional[Dict[str, Any]]:
    with connect() as conn:
        row = conn.execute(
            """SELECT u.*, s.is_demo FROM sessions s JOIN users u ON u.user_id = s.user_id
               WHERE s.token_hash = ? AND s.expires_at > ? AND u.is_active = 1""",
            (_token_hash(token), now_iso()),
        ).fetchone()
    return {**_public_user(row), "is_demo": bool(row["is_demo"])} if row else None


def end_session(token: str) -> None:
    with connect(write=True) as conn:
        conn.execute("DELETE FROM sessions WHERE token_hash = ?", (_token_hash(token),))


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


# ---------------------------------------------------------------- sources

def list_sources(owner: str) -> List[Dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM sources WHERE owner = ? ORDER BY added_at DESC", (owner,)).fetchall()
    return [dict(r) for r in rows]


def get_source(owner: str, src_id: str) -> Optional[Dict[str, Any]]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM sources WHERE owner = ? AND id = ?", (owner, src_id)).fetchone()
    return dict(row) if row else None


def add_source(
    owner: str, title: str, source_type: str, content: str, pages: int = 1, note: str = ""
) -> Dict[str, Any]:
    src_id = new_id("src")
    with connect(write=True) as conn:
        conn.execute(
            """INSERT INTO sources (id, owner, title, source_type, content, word_count, page_count, note, added_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (src_id, owner, title.strip()[:200], source_type, content, count_words(content), pages, note, now_iso()),
        )
    return get_source(owner, src_id)


def update_source(owner: str, src_id: str, title: str, content: str) -> bool:
    with connect(write=True) as conn:
        done = conn.execute(
            "UPDATE sources SET title = ?, content = ?, word_count = ? WHERE id = ? AND owner = ?",
            (title.strip()[:200], content.strip(), count_words(content), src_id, owner),
        )
        return done.rowcount > 0


def delete_source(owner: str, src_id: str) -> bool:
    with connect(write=True) as conn:
        return conn.execute("DELETE FROM sources WHERE id = ? AND owner = ?", (src_id, owner)).rowcount > 0


def count_words(content: str) -> int:
    return sum(1 for w in content.split() if any(c.isalpha() for c in w) and w != "[Page")


# ---------------------------------------------------------------- jobs and finished work

def create_job(owner: str, kind: str, source_ids: List[str]) -> Dict[str, Any]:
    """Queue a job if the wallet covers it as well as everything already queued."""
    job_id, cost = new_id("job"), SERVICE_CONFIGS[kind]["cost"]
    with connect(write=True) as conn:
        balance = _open_wallet(conn, owner)
        waiting = conn.execute(
            "SELECT kind FROM jobs WHERE owner = ? AND status IN ('queued', 'running')", (owner,)
        ).fetchall()
        free = balance - sum(SERVICE_CONFIGS[r["kind"]]["cost"] for r in waiting)
        if free < cost:
            raise InsufficientCredits(cost, free)
        conn.execute(
            """INSERT INTO jobs (id, owner, kind, source_ids, status, step, created_at)
               VALUES (?, ?, ?, ?, 'queued', 'Waiting to start', ?)""",
            (job_id, owner, kind, json.dumps(source_ids), now_iso()),
        )
    return get_job(owner, job_id)


def get_job(owner: str, job_id: str) -> Optional[Dict[str, Any]]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM jobs WHERE id = ? AND owner = ?", (job_id, owner)).fetchone()
    return {**dict(row), "source_ids": json.loads(row["source_ids"])} if row else None


def active_jobs(owner: str) -> List[Dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute(
            "SELECT * FROM jobs WHERE owner = ? AND status IN ('queued', 'running') ORDER BY created_at", (owner,)
        ).fetchall()
    return [{**dict(r), "source_ids": json.loads(r["source_ids"])} for r in rows]


def update_job(job_id: str, **fields: Any) -> None:
    names = [k for k in fields if k in {"status", "pct", "step", "error", "artifact_id", "finished_at"}]
    with connect(write=True) as conn:
        conn.execute(
            f"UPDATE jobs SET {', '.join(f'{n} = ?' for n in names)} WHERE id = ?",
            [fields[n] for n in names] + [job_id],
        )


def fail_interrupted_jobs() -> None:
    with connect(write=True) as conn:
        conn.execute(
            """UPDATE jobs SET status = 'failed', finished_at = ?,
               error = 'The server restarted before this finished. No credits were used.'
               WHERE status IN ('queued', 'running')""",
            (now_iso(),),
        )


def save_artifact(
    artifact_id: str, owner: str, kind: str, title: str, sources: List[Dict[str, Any]],
    data: Dict[str, Any], file_name: Optional[str], engine: str, elapsed: float,
) -> int:
    """Store the result and charge for it in one step, so neither can happen alone."""
    service = SERVICE_CONFIGS[kind]
    with connect(write=True) as conn:
        balance = _charge(conn, owner, service["cost"], f"{service['name']}: {title}", kind)
        conn.execute(
            "INSERT INTO artifacts VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                artifact_id, owner, kind, title, json.dumps([s["id"] for s in sources]),
                json.dumps([s["title"] for s in sources]), json.dumps(data, ensure_ascii=False),
                file_name, engine, service["cost"], round(elapsed, 1), now_iso(),
            ),
        )
    return balance


def list_artifacts(owner: str) -> List[Dict[str, Any]]:
    with connect() as conn:
        rows = conn.execute("SELECT * FROM artifacts WHERE owner = ? ORDER BY created_at DESC", (owner,)).fetchall()
    return [_artifact(r) for r in rows]


def get_artifact(owner: str, artifact_id: str) -> Optional[Dict[str, Any]]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM artifacts WHERE id = ? AND owner = ?", (artifact_id, owner)).fetchone()
    return _artifact(row) if row else None


def delete_artifact(owner: str, artifact_id: str) -> bool:
    artifact = get_artifact(owner, artifact_id)
    if not artifact:
        return False
    with connect(write=True) as conn:
        conn.execute("DELETE FROM artifacts WHERE id = ? AND owner = ?", (artifact_id, owner))
    if artifact["file_name"]:
        (MEDIA_DIR / artifact["file_name"]).unlink(missing_ok=True)
    return True


def _artifact(row: sqlite3.Row) -> Dict[str, Any]:
    out = dict(row)
    for key in ("source_ids", "source_titles", "data"):
        out[key] = json.loads(out[key])
    return out


# ---------------------------------------------------------------- credits

class InsufficientCredits(ValueError):
    def __init__(self, needed: int, available: int):
        super().__init__(f"This needs {needed} credits and you have {max(0, available)} free.")


class ReviewError(ValueError):
    pass


def workload_cost(workload: Dict[str, int]) -> int:
    return sum(SERVICE_CONFIGS[k]["cost"] * max(0, int(n)) for k, n in workload.items() if k in SERVICE_CONFIGS)


def get_balance(owner: str) -> int:
    with connect() as conn:
        row = conn.execute("SELECT balance FROM wallets WHERE owner = ?", (owner,)).fetchone()
    if row:
        return int(row["balance"])
    with connect(write=True) as conn:
        return _open_wallet(conn, owner)


def _record(
    conn: sqlite3.Connection, owner: str, txn_type: str, amount: int, balance: int, description: str,
    service: Optional[str],
) -> None:
    conn.execute(
        """INSERT INTO transactions (id, owner, txn_type, amount, balance_after, description, service_type, timestamp)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
        (new_id("TXN"), owner, txn_type, amount, balance, description, service, now_iso()),
    )


def _charge(conn: sqlite3.Connection, owner: str, amount: int, description: str, service: str) -> int:
    balance = _open_wallet(conn, owner)
    if balance < amount:
        raise InsufficientCredits(amount, balance)
    conn.execute("UPDATE wallets SET balance = ? WHERE owner = ?", (balance - amount, owner))
    _record(conn, owner, "usage", -amount, balance - amount, description, service)
    return balance - amount


def deduct_credits(owner: str, amount: int, description: str, service_type: str) -> int:
    with connect(write=True) as conn:
        return _charge(conn, owner, amount, description, service_type)


def list_transactions(owner: Optional[str] = None) -> List[Dict[str, Any]]:
    """One owner's entries, or everybody's for the admin ledger."""
    with connect() as conn:
        if owner is None:
            rows = conn.execute("SELECT * FROM transactions ORDER BY timestamp DESC LIMIT 500").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM transactions WHERE owner = ? ORDER BY timestamp DESC LIMIT 500", (owner,)
            ).fetchall()
    return [dict(r) for r in rows]


def list_applications(owner: Optional[str] = None) -> List[Dict[str, Any]]:
    """One owner's requests, or everybody's for the admin queue."""
    with connect() as conn:
        if owner is None:
            rows = conn.execute("SELECT * FROM applications ORDER BY created_at DESC").fetchall()
        else:
            rows = conn.execute(
                "SELECT * FROM applications WHERE owner = ? ORDER BY created_at DESC", (owner,)
            ).fetchall()
    return [{**dict(r), "planned_workload": json.loads(r["planned_workload"])} for r in rows]


def submit_application(
    owner: str, applicant_name: str, organization: str, department: str, email: str, tier: str,
    workload: Dict[str, int], justification: str, validity_days: int,
) -> str:
    year = datetime.now(timezone.utc).year
    with connect(write=True) as conn:
        taken = {r["id"] for r in conn.execute("SELECT id FROM applications WHERE id LIKE ?", (f"APP-{year}-%",))}
        number = 105
        while f"APP-{year}-{number}" in taken:
            number += 1
        app_id = f"APP-{year}-{number}"
        conn.execute(
            """INSERT INTO applications (id, owner, applicant_name, organization, department, email, tier,
               planned_workload, requested_credits, sanctioned_credits, justification, status,
               reviewer_remarks, validity_days, created_at, reviewed_at)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, 'pending', '', ?, ?, NULL)""",
            (
                app_id, owner, applicant_name, organization, department, email, tier, json.dumps(workload),
                workload_cost(workload), justification, validity_days, now_iso(),
            ),
        )
    return app_id


def sanction_application(app_id: str, decision: str, credits: int, remarks: str, validity_days: int) -> int:
    """Decide a pending request and credit the person who asked. Returns their new balance."""
    with connect(write=True) as conn:
        row = conn.execute("SELECT * FROM applications WHERE id = ?", (app_id,)).fetchone()
        if not row:
            raise ReviewError("That request does not exist.")
        if row["status"] != "pending":
            raise ReviewError(f"{app_id} has already been decided.")
        requested = row["requested_credits"]
        granted = {"approved": requested, "rejected": 0}.get(decision, credits)
        if decision == "partial" and not 0 < granted < requested:
            raise ReviewError(f"A partial approval must be between 1 and {requested - 1} credits.")
        conn.execute(
            """UPDATE applications SET status = ?, sanctioned_credits = ?, reviewer_remarks = ?,
               validity_days = ?, reviewed_at = ? WHERE id = ?""",
            (decision, granted, remarks, validity_days, now_iso(), app_id),
        )
        balance = _open_wallet(conn, row["owner"])
        if granted:
            balance += granted
            conn.execute("UPDATE wallets SET balance = ? WHERE owner = ?", (balance, row["owner"]))
            _record(conn, row["owner"], "sanction", granted, balance, f"Credits approved for {app_id}", None)
        return balance


def evaluate_policy_risk(tier: str, requested_credits: int) -> Dict[str, Any]:
    cap = TIER_CAPS.get(tier, 250)
    pct = round(requested_credits / cap * 100)
    if requested_credits > cap:
        level, message = "High", f"Over the limit of {cap:,} credits for this account type. A partial approval is likely."
    elif pct >= 80:
        level, message = "Moderate", f"Uses {pct}% of the {cap:,} credit limit for this account type."
    else:
        level, message = "Low", f"Within the limit of {cap:,} credits for this account type."
    return {"level": level, "cap": cap, "pct": pct, "message": message}


# ---------------------------------------------------------------- platform settings

def get_ai_settings() -> Dict[str, Any]:
    with connect() as conn:
        return dict(conn.execute("SELECT * FROM ai_settings WHERE id = 1").fetchone())


def save_ai_settings(provider: str, endpoint: str, model: str, api_key: str) -> None:
    with connect(write=True) as conn:
        conn.execute(
            "UPDATE ai_settings SET provider = ?, endpoint = ?, model = ?, api_key = ?, updated_at = ? WHERE id = 1",
            (provider, endpoint.strip(), model.strip(), api_key.strip(), now_iso()),
        )


def get_prompt_template(service_type: str) -> Dict[str, Any]:
    with connect() as conn:
        row = conn.execute("SELECT * FROM prompt_templates WHERE service_type = ?", (service_type,)).fetchone()
    return dict(row) if row else {"service_type": service_type, **DEFAULT_PROMPTS[service_type]}


def list_prompt_templates() -> List[Dict[str, Any]]:
    return [get_prompt_template(k) for k in SERVICE_CONFIGS]


def save_prompt_template(service_type: str, system_prompt: str, user_template: str, temperature: float) -> None:
    with connect(write=True) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO prompt_templates VALUES (?, ?, ?, ?, ?)",
            (service_type, system_prompt, user_template, float(temperature), now_iso()),
        )


def reset_prompt_template(service_type: str) -> None:
    prompt = DEFAULT_PROMPTS[service_type]
    save_prompt_template(service_type, prompt["system_prompt"], prompt["user_template"], prompt["temperature"])
