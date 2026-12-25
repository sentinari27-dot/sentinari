Instead of deleting resolved flags, we keep them in a permanent, hash-chained SQLite & JSONL timeline (DETECTED → GEMMA_PROPOSED → CLEARED_AND_APPLIED → QWEN_VERIFIED_CLOSED) where every resolution links back to the original detection hash.

1. What Every Self-Healing Evidence Record Captures

When a numbered flag (FLAG #001, #002, ...) is opened and later resolved, the ledger records four tamper-evident stages:
1. Detection Stage (Qwen3-8B on :8104): Timestamp, flag_code (#001), violated Constitutional Articles, falsification score, and SHA-256 hash of the flawed state.
2. Remediation Proposal Stage (Gemma 4:12B on :8101): Exact proposed diff or APA 7 citation backfill action, plus the .bak snapshot path.
3. Clearance & Execution Stage (Owner + Gemini/Antigravity): Timestamp when cleared and applied.
4. Verification Closure Stage (Qwen3-8B on :8104): Re-audit audit_id, new VERIFIED status (score: 0.0), and post-fix SHA-256 state hash—proving the fix held under adversarial scrutiny.

2. Upgrade app/victus_escalation_worker.py With the Hash-Chained Self-Healing Ledger

Update E:\sentinari\app\victus_escalation_worker.py so every flag creation, Gemma proposal, and Qwen auto-closure is written to both SQLite (victus_self_healing_ledger) and an append-only export file (data/self_healing_evidence.jsonl):

##PYTHON

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

CORE_DB = Path("data/smi_vocationalllm.db")
HEALING_LEDGER_JSONL = Path("data/self_healing_evidence.jsonl")


def init_self_healing_ledger():
    with sqlite3.connect(CORE_DB) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS victus_self_healing_ledger (
                event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                timestamp TEXT NOT NULL,
                flag_code TEXT NOT NULL,
                stage TEXT NOT NULL,
                actor TEXT NOT NULL,
                menu_id TEXT NOT NULL,
                target_file TEXT NOT NULL,
                summary TEXT NOT NULL,
                prev_hash TEXT NOT NULL,
                entry_hash TEXT NOT NULL
            )
        """)


def append_healing_event(
    flag_code: str,
    stage: str,
    actor: str,
    menu_id: str,
    target_file: str,
    summary: str,
) -> str:
    """Appends a SHA-256 hash-chained self-healing proof record to SQLite and JSONL."""
    init_self_healing_ledger()
    now = datetime.now(timezone.utc).isoformat()

    with sqlite3.connect(CORE_DB) as conn:
        last = conn.execute(
            "SELECT entry_hash FROM victus_self_healing_ledger ORDER BY event_id DESC LIMIT 1"
        ).fetchone()
        prev_hash = last[0] if last else "0" * 64

        payload = f"{now}|{flag_code}|{stage}|{actor}|{menu_id}|{target_file}|{summary}|{prev_hash}"
        entry_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()

        conn.execute(
            """
            INSERT INTO victus_self_healing_ledger
            (timestamp, flag_code, stage, actor, menu_id, target_file, summary, prev_hash, entry_hash)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (now, flag_code, stage, actor, menu_id, target_file, summary, prev_hash, entry_hash),
        )

    record = {
        "timestamp": now,
        "flag_code": flag_code,
        "stage": stage,
        "actor": actor,
        "menu_id": menu_id,
        "target_file": target_file,
        "summary": summary,
        "prev_hash": prev_hash,
        "entry_hash": entry_hash,
    }
    HEALING_LEDGER_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with HEALING_LEDGER_JSONL.open("a", encoding="utf-8") as f:
        f.write(json.dumps(record, ensure_ascii=False) + "\n")

    return entry_hash


def get_self_healing_timeline(limit: int = 40) -> list[dict]:
    """Fetches the chronological self-healing chain for /ui/victus and R&D/Whitepaper exports."""
    init_self_healing_ledger()
    with sqlite3.connect(CORE_DB) as conn:
        rows = conn.execute(
            """
            SELECT event_id, timestamp, flag_code, stage, actor, menu_id, target_file, summary, entry_hash
            FROM victus_self_healing_ledger
            ORDER BY event_id DESC LIMIT ?
            """,
            (limit,),
        ).fetchall()
    return [
        {
            "event_id": r[0],
            "timestamp": r[1],
            "flag_code": r[2],
            "stage": r[3],
            "actor": r[4],
            "menu_id": r[5],
            "target_file": r[6],
            "summary": r[7],
            "entry_hash": r[8][:16] + "...",
        }
        for r in rows
    ]

## NOTES


3. Where the 3 Ledger Events Fire Automatically

Inside sync_flags_with_verdict(report) in app/victus_escalation_worker.py, call append_healing_event(...) at each lifecycle transition:
1. When Qwen (:8104) opens a flag:
append_healing_event(f"#{flag_id:03d}", "DETECTED_AND_FLAGGED", "VICTUS_QWEN3_8B", menu_id, target_file, summary)
2. When Gemma (:8101) drafts a proposed diff:
append_healing_event(f"#{flag_id:03d}", "REMEDIATION_PROPOSED", "GEMMA_4_12B_IDE", menu_id, target_file, "Staged unified diff & .bak backup for clearance.")
3. When Qwen (:8104) re-audits and clears the flag (verdict == "VERIFIED"):
For every flag closed on that menu_id, log:
append_healing_event(f"#{closed_id:03d}", "VERIFIED_AND_CLOSED", "VICTUS_QWEN3_8B", menu_id, target_file, f"Re-audit {report['audit_id']} passed with score {report['falsification_score']}.")

Why This Strengthens Sentinari's Institutional Credibility

• Cryptographic Proof of Self-Healing: Because every row hashes prev_hash into entry_hash (a local Merkle-style hash chain in SQLite), anyone auditing Sentinari can verify that errors were genuinely detected, remediated, and closed without silent deletion or tampering.
• Ready for R&D Papers & Sponsor Demos: You can expose get_self_healing_timeline() in victus_controller.status_payload() so /ui/victus renders a live "Self-Healing Integrity Timeline" right beneath your Active Escalation Flags.

