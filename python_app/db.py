import hashlib
import hmac
import json
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(os.getenv("KAAS_DB_PATH", str(Path(__file__).parent / "spkaas.db")))

SERVICE_CONFIGS: Dict[str, Dict[str, Any]] = {
    "notes": {
        "id": "notes",
        "name": "Structured Notes",
        "short_name": "Notes",
        "cost": 10,
        "description": "Source-grounded study notes, key takeaways, glossary, and citations.",
    },
    "keynotes": {
        "id": "keynotes",
        "name": "Keynote / PPT Deck",
        "short_name": "Keynotes",
        "cost": 25,
        "description": "Real downloadable .pptx slide deck with speaker notes.",
    },
    "mcqs": {
        "id": "mcqs",
        "name": "Interactive MCQs",
        "short_name": "MCQs",
        "cost": 15,
        "description": "Graded multiple-choice quiz with difficulty tiers and explanations.",
    },
    "video": {
        "id": "video",
        "name": "Motion Explainer Studio",
        "short_name": "Videos",
        "cost": 60,
        "description": "Renders progressively animated scenes with narration into a playable .mp4 video.",
    },
    "podcast": {
        "id": "podcast",
        "name": "AI Podcast Overview",
        "short_name": "Podcast",
        "cost": 45,
        "description": "Two-host conversational script + playable .mp3 audio overview.",
    },
}

TIER_CAPS: Dict[str, int] = {
    "Individual": 250,
    "Academic": 1000,
    "Startup": 2500,
    "Enterprise": 10000,
}

DEFAULT_PROMPTS: Dict[str, Dict[str, Any]] = {
    "notes": {
        "system_prompt": (
            "You are Scholar Planet, an expert academic and enterprise Knowledge-as-a-Service AI. "
            "Ground every statement strictly in SOURCES. Output strictly valid JSON."
        ),
        "user_template": (
            "Create clear, structured study notes from SOURCES.\n"
            "Return ONLY valid JSON: {\"summary\": \"2-4 sentence executive summary\", "
            "\"keyTakeaways\": [\"Takeaway 1 with [Source Title]\", \"Takeaway 2\", \"Takeaway 3\", \"Takeaway 4\"], "
            "\"glossary\": [{\"term\": \"...\", \"definition\": \"...\"}]}\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.2,
    },
    "keynotes": {
        "system_prompt": (
            "You are Scholar Planet's presentation architect. Turn dense source material into "
            "crisp, executive keynote slides with actionable speaker notes. Output strictly valid JSON."
        ),
        "user_template": (
            "Create a 5-slide keynote deck strictly from SOURCES.\n"
            "Return ONLY valid JSON: {\"slides\": [{\"slideNumber\": 1, \"title\": \"...\", "
            "\"subtitle\": \"...\", \"bullets\": [\"...\", \"...\", \"...\"], \"speakerNotes\": \"...\"}]}\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.25,
    },
    "mcqs": {
        "system_prompt": (
            "You are Scholar Planet's assessment designer. Write unambiguous, source-grounded MCQs "
            "with plausible distractors and clear explanations. NEVER invent unrelated trivia. Output strictly valid JSON."
        ),
        "user_template": (
            "Create 4 multiple-choice questions strictly testing facts in SOURCES.\n"
            "Return ONLY valid JSON: {\"questions\": [{\"id\": \"q1\", \"difficulty\": \"Easy\", "
            "\"question\": \"...\", \"options\": [\"A\", \"B\", \"C\", \"D\"], \"correctIndex\": 0, "
            "\"explanation\": \"...\"}]}\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.2,
    },
    "video": {
        "system_prompt": (
            "You are Scholar Planet's video scriptwriter. Convert source concepts into visual slides "
            "with natural, engaging 2-sentence spoken narration per scene. Output strictly valid JSON."
        ),
        "user_template": (
            "Create a 5-scene narrated PPT-to-Video storyboard strictly from SOURCES.\n"
            "Return ONLY valid JSON: {\"scenes\": [{\"slideNumber\": 1, \"title\": \"...\", "
            "\"bullets\": [\"...\", \"...\"], \"narration\": \"Spoken voiceover script (2 natural sentences)\", "
            "\"durationSec\": 7}]}\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.3,
    },
    "podcast": {
        "system_prompt": (
            "You are the showrunner for Scholar Planet Deep Dive, a conversational two-host knowledge briefing. "
            "Alex is the curious, energetic host who asks sharp follow-up questions and uses relatable analogies. "
            "Maya is the domain analyst who breaks down specific facts, examples, and nuances directly from SOURCES. "
            "Make the conversation lively, natural, and deeply informative—avoid robotic phrasing or generic filler. "
            "Output strictly valid JSON."
        ),
        "user_template": (
            "Write an engaging 8-turn podcast episode between Alex (Host) and Maya (AI Analyst) unpacking SOURCES.\n"
            "Include: (1) an engaging hook, (2) 2-3 specific insights/examples directly from SOURCES, "
            "(3) a natural clarifying question from Alex, and (4) a memorable closing takeaway.\n"
            "Return ONLY valid JSON: {\"turns\": [{\"speaker\": \"Alex\", \"role\": \"Host\", \"text\": \"...\"}, "
            "{\"speaker\": \"Maya\", \"role\": \"AI Analyst\", \"text\": \"...\"}]}\n\nSOURCES:\n{sources}"
        ),
        "temperature": 0.55,
    },
}


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def get_conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    conn = get_conn()
    cur = conn.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS wallet (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            balance INTEGER NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS sources (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            source_type TEXT NOT NULL,
            content TEXT NOT NULL,
            word_count INTEGER NOT NULL,
            added_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS applications (
            id TEXT PRIMARY KEY,
            applicant_name TEXT NOT NULL,
            organization TEXT NOT NULL,
            department TEXT NOT NULL,
            email TEXT NOT NULL,
            tier TEXT NOT NULL,
            planned_workload TEXT NOT NULL,
            requested_credits INTEGER NOT NULL,
            sanctioned_credits INTEGER,
            justification TEXT NOT NULL,
            status TEXT NOT NULL,
            reviewer_remarks TEXT NOT NULL,
            validity_days INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            reviewed_at TEXT
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS transactions (
            id TEXT PRIMARY KEY,
            txn_type TEXT NOT NULL,
            amount INTEGER NOT NULL,
            balance_after INTEGER NOT NULL,
            description TEXT NOT NULL,
            service_type TEXT,
            timestamp TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS prompt_templates (
            service_type TEXT PRIMARY KEY,
            system_prompt TEXT NOT NULL,
            user_template TEXT NOT NULL,
            temperature REAL NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users (
            user_id TEXT PRIMARY KEY,
            email TEXT UNIQUE NOT NULL,
            full_name TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('user', 'admin')),
            password_hash TEXT NOT NULL,
            is_active INTEGER NOT NULL DEFAULT 1,
            created_at TEXT NOT NULL
        )
        """
    )
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS ai_settings (
            id INTEGER PRIMARY KEY CHECK (id = 1),
            provider TEXT NOT NULL,
            endpoint TEXT NOT NULL,
            model TEXT NOT NULL,
            api_key TEXT NOT NULL,
            updated_at TEXT NOT NULL
        )
        """
    )

    cur.execute("SELECT COUNT(*) FROM wallet")
    if cur.fetchone()[0] == 0:
        cur.execute("INSERT INTO wallet (id, balance) VALUES (1, 130)")
        cur.execute(
            """
            INSERT INTO transactions (id, txn_type, amount, balance_after, description, service_type, timestamp)
            VALUES (?, 'sanction', 130, 130, 'Initial starter credit sanction (APP-2026-101)', NULL, ?)
            """,
            ("TXN-9001", now_iso()),
        )

    cur.execute("DELETE FROM sources WHERE id IN ('src-rag-01', 'src-finops-02')")

    for svc_key, p_cfg in DEFAULT_PROMPTS.items():
        cur.execute(
            """
            INSERT OR IGNORE INTO prompt_templates (service_type, system_prompt, user_template, temperature, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (svc_key, p_cfg["system_prompt"], p_cfg["user_template"], p_cfg["temperature"], now_iso()),
        )

    # Seed strict dummy IDs for User & Admin
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'user', ?, 1, ?)
            """,
            ("SP-USER-001", "user@scholarplanet.tech", "Elena Vance (Scholar)", _hash_password("User@1234"), now_iso()),
        )
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'admin', ?, 1, ?)
            """,
            ("SP-ADMIN-001", "admin@scholarplanet.tech", "Dr. Vikram Rao (Admin)", _hash_password("Admin@1234"), now_iso()),
        )

    # Seed Admin AI settings (default Ollama; Admin can switch to Google Gemini + save API Key)
    cur.execute("SELECT COUNT(*) FROM ai_settings")
    if cur.fetchone()[0] == 0:
        default_ep = os.getenv("KAAS_OLLAMA_ENDPOINT", "http://localhost:11434")
        cur.execute(
            """
            INSERT INTO ai_settings (id, provider, endpoint, model, api_key, updated_at)
            VALUES (1, 'ollama', ?, 'qwen2.5:1.5b', '', ?)
            """,
            (default_ep, now_iso()),
        )

    cur.execute("SELECT COUNT(*) FROM applications")
    if cur.fetchone()[0] == 0:
        seed_apps = [
            (
                "APP-2026-104",
                "Dr. Ananya Sharma",
                "National Institute of AI",
                "Computer Science & EdTech",
                "ananya.sharma@niai.edu",
                "Academic",
                json.dumps({"notes": 8, "keynotes": 4, "mcqs": 6, "video": 3, "podcast": 2}),
                540,
                None,
                "Preparing semester modules for 120 graduate students: 3 lecture PPT-to-Videos, weekly MCQs, and 2 podcasts.",
                "pending",
                "",
                90,
                now_iso(),
                None,
            ),
            (
                "APP-2026-101",
                "Elena Vance",
                "SPKAAS Workspace",
                "Core R&D",
                "elena@spkaas.ai",
                "Individual",
                json.dumps({"notes": 3, "keynotes": 1, "mcqs": 2, "video": 0, "podcast": 1}),
                130,
                130,
                "Initial sandbox allocation for testing KaaS studio outputs.",
                "approved",
                "Auto-approved starter allocation.",
                60,
                now_iso(),
                now_iso(),
            ),
        ]
        cur.executemany(
            """
            INSERT INTO applications (
                id, applicant_name, organization, department, email, tier,
                planned_workload, requested_credits, sanctioned_credits,
                justification, status, reviewer_remarks, validity_days,
                created_at, reviewed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            seed_apps,
        )

    for svc_key, p_cfg in DEFAULT_PROMPTS.items():
        cur.execute(
            """
            INSERT OR IGNORE INTO prompt_templates (service_type, system_prompt, user_template, temperature, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (svc_key, p_cfg["system_prompt"], p_cfg["user_template"], p_cfg["temperature"], now_iso()),
        )

    # Seed strict dummy IDs for User & Admin
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'user', ?, 1, ?)
            """,
            ("SP-USER-001", "user@scholarplanet.tech", "Elena Vance (Scholar)", _hash_password("User@1234"), now_iso()),
        )
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'admin', ?, 1, ?)
            """,
            ("SP-ADMIN-001", "admin@scholarplanet.tech", "Dr. Vikram Rao (Admin)", _hash_password("Admin@1234"), now_iso()),
        )

    # Seed Admin AI settings (default Ollama; Admin can switch to Google Gemini + save API Key)
    cur.execute("SELECT COUNT(*) FROM ai_settings")
    if cur.fetchone()[0] == 0:
        default_ep = os.getenv("KAAS_OLLAMA_ENDPOINT", "http://localhost:11434")
        cur.execute(
            """
            INSERT INTO ai_settings (id, provider, endpoint, model, api_key, updated_at)
            VALUES (1, 'ollama', ?, 'qwen2.5:1.5b', '', ?)
            """,
            (default_ep, now_iso()),
        )

    conn.commit()
    conn.close()


def get_balance() -> int:
    conn = get_conn()
    row = conn.execute("SELECT balance FROM wallet WHERE id = 1").fetchone()
    conn.close()
    return int(row["balance"]) if row else 0


def list_sources() -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM sources ORDER BY added_at DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_source(src_id: str, title: str, source_type: str, content: str, word_count: int) -> None:
    conn = get_conn()
    conn.execute("DELETE FROM sources WHERE title = ?", (title,))
    conn.execute(
        "INSERT INTO sources (id, title, source_type, content, word_count, added_at) VALUES (?, ?, ?, ?, ?, ?)",
        (src_id, title, source_type, content, word_count, now_iso()),
    )
    conn.commit()
    conn.close()


def update_source(src_id: str, title: str, content: str) -> None:
    conn = get_conn()
    wc = len(content.split())
    conn.execute(
        "UPDATE sources SET title = ?, content = ?, word_count = ? WHERE id = ?",
        (title.strip(), content.strip(), wc, src_id),
    )
    conn.commit()
    conn.close()


def delete_source(src_id: str) -> None:
    conn = get_conn()
    conn.execute("DELETE FROM sources WHERE id = ?", (src_id,))
    conn.commit()
    conn.close()


def clear_all_sources() -> None:
    conn = get_conn()
    conn.execute("DELETE FROM sources")
    conn.commit()
    conn.close()


def deduct_credits(amount: int, description: str, service_type: str) -> int:
    conn = get_conn()
    cur = conn.cursor()
    bal = int(cur.execute("SELECT balance FROM wallet WHERE id = 1").fetchone()["balance"])
    if bal < amount:
        conn.close()
        raise ValueError(f"Insufficient credits: need {amount}, have {bal}")
    new_bal = bal - amount
    cur.execute("UPDATE wallet SET balance = ? WHERE id = 1", (new_bal,))
    txn_id = f"TXN-{int(datetime.now().timestamp() * 1000) % 1000000}"
    cur.execute(
        """
        INSERT INTO transactions (id, txn_type, amount, balance_after, description, service_type, timestamp)
        VALUES (?, 'usage', ?, ?, ?, ?, ?)
        """,
        (txn_id, -amount, new_bal, description, service_type, now_iso()),
    )
    for svc_key, p_cfg in DEFAULT_PROMPTS.items():
        cur.execute(
            """
            INSERT OR IGNORE INTO prompt_templates (service_type, system_prompt, user_template, temperature, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (svc_key, p_cfg["system_prompt"], p_cfg["user_template"], p_cfg["temperature"], now_iso()),
        )

    # Seed strict dummy IDs for User & Admin
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'user', ?, 1, ?)
            """,
            ("SP-USER-001", "user@scholarplanet.tech", "Elena Vance (Scholar)", _hash_password("User@1234"), now_iso()),
        )
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'admin', ?, 1, ?)
            """,
            ("SP-ADMIN-001", "admin@scholarplanet.tech", "Dr. Vikram Rao (Admin)", _hash_password("Admin@1234"), now_iso()),
        )

    # Seed Admin AI settings (default Ollama; Admin can switch to Google Gemini + save API Key)
    cur.execute("SELECT COUNT(*) FROM ai_settings")
    if cur.fetchone()[0] == 0:
        default_ep = os.getenv("KAAS_OLLAMA_ENDPOINT", "http://localhost:11434")
        cur.execute(
            """
            INSERT INTO ai_settings (id, provider, endpoint, model, api_key, updated_at)
            VALUES (1, 'ollama', ?, 'qwen2.5:1.5b', '', ?)
            """,
            (default_ep, now_iso()),
        )

    conn.commit()
    conn.close()
    return new_bal


def list_applications() -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM applications ORDER BY created_at DESC").fetchall()
    conn.close()
    result = []
    for r in rows:
        d = dict(r)
        d["planned_workload"] = json.loads(d["planned_workload"])
        result.append(d)
    return result


def submit_application(
    applicant_name: str,
    organization: str,
    department: str,
    email: str,
    tier: str,
    workload: Dict[str, int],
    requested_credits: int,
    justification: str,
    validity_days: int,
) -> str:
    conn = get_conn()
    app_id = f"APP-2026-{int(datetime.now().timestamp()) % 900 + 100}"
    conn.execute(
        """
        INSERT INTO applications (
            id, applicant_name, organization, department, email, tier,
            planned_workload, requested_credits, sanctioned_credits,
            justification, status, reviewer_remarks, validity_days,
            created_at, reviewed_at
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, NULL, ?, 'pending', '', ?, ?, NULL)
        """,
        (
            app_id,
            applicant_name,
            organization,
            department,
            email,
            tier,
            json.dumps(workload),
            requested_credits,
            justification,
            validity_days,
            now_iso(),
        ),
    )
    for svc_key, p_cfg in DEFAULT_PROMPTS.items():
        cur.execute(
            """
            INSERT OR IGNORE INTO prompt_templates (service_type, system_prompt, user_template, temperature, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (svc_key, p_cfg["system_prompt"], p_cfg["user_template"], p_cfg["temperature"], now_iso()),
        )

    # Seed strict dummy IDs for User & Admin
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'user', ?, 1, ?)
            """,
            ("SP-USER-001", "user@scholarplanet.tech", "Elena Vance (Scholar)", _hash_password("User@1234"), now_iso()),
        )
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'admin', ?, 1, ?)
            """,
            ("SP-ADMIN-001", "admin@scholarplanet.tech", "Dr. Vikram Rao (Admin)", _hash_password("Admin@1234"), now_iso()),
        )

    # Seed Admin AI settings (default Ollama; Admin can switch to Google Gemini + save API Key)
    cur.execute("SELECT COUNT(*) FROM ai_settings")
    if cur.fetchone()[0] == 0:
        default_ep = os.getenv("KAAS_OLLAMA_ENDPOINT", "http://localhost:11434")
        cur.execute(
            """
            INSERT INTO ai_settings (id, provider, endpoint, model, api_key, updated_at)
            VALUES (1, 'ollama', ?, 'qwen2.5:1.5b', '', ?)
            """,
            (default_ep, now_iso()),
        )

    conn.commit()
    conn.close()
    return app_id


def sanction_application(
    app_id: str,
    decision: str,
    sanctioned_credits: int,
    remarks: str,
    validity_days: int,
) -> int:
    conn = get_conn()
    cur = conn.cursor()
    app = cur.execute("SELECT status FROM applications WHERE id = ?", (app_id,)).fetchone()
    if not app or app["status"] != "pending":
        conn.close()
        return get_balance()

    granted = 0 if decision == "rejected" else max(0, sanctioned_credits)
    bal = int(cur.execute("SELECT balance FROM wallet WHERE id = 1").fetchone()["balance"])
    new_bal = bal + granted

    cur.execute(
        """
        UPDATE applications
        SET status = ?, sanctioned_credits = ?, reviewer_remarks = ?, validity_days = ?, reviewed_at = ?
        WHERE id = ?
        """,
        (decision, granted, remarks, validity_days, now_iso(), app_id),
    )

    if granted > 0:
        cur.execute("UPDATE wallet SET balance = ? WHERE id = 1", (new_bal,))
        txn_id = f"TXN-{int(datetime.now().timestamp() * 1000) % 1000000}"
        cur.execute(
            """
            INSERT INTO transactions (id, txn_type, amount, balance_after, description, service_type, timestamp)
            VALUES (?, 'sanction', ?, ?, ?, NULL, ?)
            """,
            (txn_id, granted, new_bal, f"Sanctioned credits for {app_id} ({decision})", now_iso()),
        )

    for svc_key, p_cfg in DEFAULT_PROMPTS.items():
        cur.execute(
            """
            INSERT OR IGNORE INTO prompt_templates (service_type, system_prompt, user_template, temperature, updated_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (svc_key, p_cfg["system_prompt"], p_cfg["user_template"], p_cfg["temperature"], now_iso()),
        )

    # Seed strict dummy IDs for User & Admin
    cur.execute("SELECT COUNT(*) FROM users")
    if cur.fetchone()[0] == 0:
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'user', ?, 1, ?)
            """,
            ("SP-USER-001", "user@scholarplanet.tech", "Elena Vance (Scholar)", _hash_password("User@1234"), now_iso()),
        )
        cur.execute(
            """
            INSERT INTO users (user_id, email, full_name, role, password_hash, is_active, created_at)
            VALUES (?, ?, ?, 'admin', ?, 1, ?)
            """,
            ("SP-ADMIN-001", "admin@scholarplanet.tech", "Dr. Vikram Rao (Admin)", _hash_password("Admin@1234"), now_iso()),
        )

    # Seed Admin AI settings (default Ollama; Admin can switch to Google Gemini + save API Key)
    cur.execute("SELECT COUNT(*) FROM ai_settings")
    if cur.fetchone()[0] == 0:
        default_ep = os.getenv("KAAS_OLLAMA_ENDPOINT", "http://localhost:11434")
        cur.execute(
            """
            INSERT INTO ai_settings (id, provider, endpoint, model, api_key, updated_at)
            VALUES (1, 'ollama', ?, 'qwen2.5:1.5b', '', ?)
            """,
            (default_ep, now_iso()),
        )

    conn.commit()
    conn.close()
    return new_bal


def list_transactions() -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM transactions ORDER BY timestamp DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_prompt_template(service_type: str) -> Dict[str, Any]:
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM prompt_templates WHERE service_type = ?", (service_type,)
    ).fetchone()
    conn.close()
    if row:
        return dict(row)
    d = DEFAULT_PROMPTS[service_type]
    return {
        "service_type": service_type,
        "system_prompt": d["system_prompt"],
        "user_template": d["user_template"],
        "temperature": d["temperature"],
    }


def list_prompt_templates() -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM prompt_templates").fetchall()
    conn.close()
    by_key = {r["service_type"]: dict(r) for r in rows}
    return [by_key.get(k, get_prompt_template(k)) for k in SERVICE_CONFIGS.keys()]


def save_prompt_template(
    service_type: str, system_prompt: str, user_template: str, temperature: float
) -> None:
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO prompt_templates (service_type, system_prompt, user_template, temperature, updated_at)
        VALUES (?, ?, ?, ?, ?)
        ON CONFLICT(service_type) DO UPDATE SET
            system_prompt = excluded.system_prompt,
            user_template = excluded.user_template,
            temperature = excluded.temperature,
            updated_at = excluded.updated_at
        """,
        (service_type, system_prompt, user_template, float(temperature), now_iso()),
    )
    conn.commit()
    conn.close()


def reset_prompt_template(service_type: str) -> None:
    d = DEFAULT_PROMPTS[service_type]
    save_prompt_template(service_type, d["system_prompt"], d["user_template"], d["temperature"])


def _hash_password(password: str, salt: Optional[str] = None) -> str:
    salt_hex = salt or secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt_hex.encode("utf-8"), 120_000)
    return f"{salt_hex}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        salt_hex, expected_hex = stored_hash.split("$", 1)
        candidate = _hash_password(password, salt_hex).split("$", 1)[1]
        return hmac.compare_digest(candidate, expected_hex)
    except Exception:
        return False


def authenticate_user(identifier: str, password: str, required_role: Optional[str] = None) -> Optional[Dict[str, Any]]:
    ident = identifier.strip()
    if not ident or not password:
        return None
    conn = get_conn()
    row = conn.execute(
        "SELECT * FROM users WHERE (lower(email) = lower(?) OR upper(user_id) = upper(?)) AND is_active = 1",
        (ident, ident),
    ).fetchone()
    conn.close()
    if not row:
        return None
    user = dict(row)
    if required_role and user["role"] != required_role:
        return None
    if not verify_password(password, user["password_hash"]):
        return None
    user.pop("password_hash", None)
    return user


def get_ai_settings() -> Dict[str, Any]:
    conn = get_conn()
    row = conn.execute("SELECT * FROM ai_settings WHERE id = 1").fetchone()
    conn.close()
    if row:
        return dict(row)
    return {
        "provider": "ollama",
        "endpoint": os.getenv("KAAS_OLLAMA_ENDPOINT", "http://localhost:11434"),
        "model": "qwen2.5:1.5b",
        "api_key": "",
    }


def save_ai_settings(provider: str, endpoint: str, model: str, api_key: str) -> None:
    conn = get_conn()
    conn.execute(
        """
        INSERT INTO ai_settings (id, provider, endpoint, model, api_key, updated_at)
        VALUES (1, ?, ?, ?, ?, ?)
        ON CONFLICT(id) DO UPDATE SET
            provider = excluded.provider,
            endpoint = excluded.endpoint,
            model = excluded.model,
            api_key = excluded.api_key,
            updated_at = excluded.updated_at
        """,
        (provider, endpoint.strip(), model.strip(), api_key.strip(), now_iso()),
    )
    conn.commit()
    conn.close()


def evaluate_policy_risk(tier: str, requested_credits: int) -> Dict[str, Any]:
    cap = TIER_CAPS.get(tier, 250)
    pct = round((requested_credits / cap) * 100)
    if requested_credits > cap:
        return {
            "level": "High",
            "cap": cap,
            "pct": pct,
            "message": f"Exceeds {tier} tier cap ({cap} credits). Consider partial sanction.",
        }
    if pct >= 80:
        return {
            "level": "Moderate",
            "cap": cap,
            "pct": pct,
            "message": f"High utilization ({pct}% of {tier} cap). Verify justification.",
        }
    return {
        "level": "Low",
        "cap": cap,
        "pct": pct,
        "message": f"Within {tier} policy bounds ({pct}% of {cap} cap).",
    }
