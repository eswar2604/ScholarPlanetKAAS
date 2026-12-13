import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

DB_PATH = Path(__file__).parent / "spkaas.db"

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
        "name": "PPT-to-Video Studio",
        "short_name": "Videos",
        "cost": 60,
        "description": "Renders slides + narration into a playable .mp4 video.",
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

    cur.execute("SELECT COUNT(*) FROM sources")
    if cur.fetchone()[0] == 0:
        seed_sources = [
            (
                "src-rag-01",
                "Grounded RAG & Knowledge-as-a-Service Architecture.pdf",
                "pdf",
                (
                    "Knowledge as a Service (KaaS) transforms static organizational documents into "
                    "interactive, source-grounded intelligence. Unlike generic chatbots that rely on "
                    "parametric memory and risk hallucination, a KaaS platform indexes verified sources "
                    "into chunked stores with strict citation metadata. When a user requests Notes, "
                    "Keynotes, MCQs, PPT-to-Video conversions, or a two-host Podcast, the orchestration "
                    "layer retrieves relevant passages and attaches traceable source anchors. Because "
                    "generating video and audio consumes far more compute than text notes, KaaS uses a "
                    "Credits Sanctioner workflow to govern budgets fairly."
                ),
                92,
                now_iso(),
            ),
            (
                "src-finops-02",
                "AI Compute Metering & Credit Sanctioning Policy.md",
                "text",
                (
                    "Under the SPKAAS Credit Policy, every knowledge artifact is priced in standardized "
                    "compute credits: Structured Notes cost 10 credits, Interactive MCQs cost 15 credits, "
                    "Keynote PPT decks cost 25 credits, AI Podcasts cost 45 credits, and PPT-to-Video "
                    "conversions cost 60 credits. Applications are categorized into Individual (cap 250), "
                    "Academic (cap 1,000), Startup (cap 2,500), and Enterprise (cap 10,000). Sanctioners "
                    "may approve full amounts, issue partial sanctions, or reject requests."
                ),
                74,
                now_iso(),
            ),
        ]
        cur.executemany(
            "INSERT INTO sources (id, title, source_type, content, word_count, added_at) VALUES (?, ?, ?, ?, ?, ?)",
            seed_sources,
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

    conn.commit()
    conn.close()
    return new_bal


def list_transactions() -> List[Dict[str, Any]]:
    conn = get_conn()
    rows = conn.execute("SELECT * FROM transactions ORDER BY timestamp DESC").fetchall()
    conn.close()
    return [dict(r) for r in rows]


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
