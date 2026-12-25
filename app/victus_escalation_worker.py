"""VICTUS escalation worker: numbered, self-clearing review flags.

On QUARANTINED or VETOED reports the worker opens or updates a numbered flag
(FLAG #001, #002, ...) in SQLite and stages a read-only review package in
data/escalation_queue/. It asks the local model on :8104 for a proposed diff
when Victus names an eligible app/*.py file. Live code is never modified.

When a later audit for the same menu returns VERIFIED, the worker marks all
OPEN flags for that menu as RESOLVED. The audit log keeps the full trail.
"""
from __future__ import annotations

import hashlib
import json
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

import requests

try:
    from app.victus_ide_bridge import PROTECTED_FILES, create_gemma_ide_remediation_ticket
except ImportError:  # pragma: no cover
    from victus_ide_bridge import (  # type: ignore[no-redef]
        PROTECTED_FILES,
        create_gemma_ide_remediation_ticket,
    )

ROOT = Path(__file__).resolve().parent.parent
CORE_DB = ROOT / "data" / "smi_vocationalllm.db"
ESCALATION_DIR = ROOT / "data" / "escalation_queue"
HEALING_LEDGER_JSONL = ROOT / "data" / "self_healing_evidence.jsonl"
GEMMA_URL = "http://127.0.0.1:8104/v1/chat/completions"
MODEL_URL = "http://127.0.0.1:8104/v1/models"
DEFAULT_MODEL = "Gemma/victus/Qwen3-8B-Q4_K_M.gguf"

_FILE_RE = re.compile(r"(?:app/)?([a-zA-Z0-9_]+\.py)\b")


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(CORE_DB, timeout=20)
    conn.row_factory = sqlite3.Row
    return conn


def init_flag_table() -> None:
    CORE_DB.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS victus_escalation_flags (
                flag_id INTEGER PRIMARY KEY AUTOINCREMENT,
                created_at TEXT NOT NULL,
                resolved_at TEXT,
                status TEXT NOT NULL DEFAULT 'OPEN',
                menu_id TEXT NOT NULL,
                menu_title TEXT NOT NULL,
                audit_id TEXT NOT NULL,
                verdict TEXT NOT NULL,
                target_file TEXT NOT NULL,
                issue_summary TEXT NOT NULL,
                detail_json TEXT NOT NULL
            )
            """
        )


def init_self_healing_ledger() -> None:
    CORE_DB.parent.mkdir(parents=True, exist_ok=True)
    with _connect() as conn:
        conn.execute(
            """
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
            """
        )


def append_healing_event(
    flag_code: str,
    stage: str,
    actor: str,
    menu_id: str,
    target_file: str,
    summary: str,
) -> str:
    """Append a SHA-256 hash-chained self-healing proof record to SQLite and JSONL."""
    init_self_healing_ledger()
    now = datetime.now(timezone.utc).isoformat()
    with _connect() as conn:
        conn.execute("BEGIN IMMEDIATE")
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
    """Return the chronological self-healing hash chain, newest first."""
    init_self_healing_ledger()
    with _connect() as conn:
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
            "event_id": r["event_id"],
            "timestamp": r["timestamp"],
            "flag_code": r["flag_code"],
            "stage": r["stage"],
            "actor": r["actor"],
            "menu_id": r["menu_id"],
            "target_file": r["target_file"],
            "summary": r["summary"],
            "entry_hash": r["entry_hash"][:16] + "...",
        }
        for r in rows
    ]


def _pick_target_file(report: dict) -> str:
    findings = report.get("adversarial_findings") or []
    patch_note = str(report.get("remediation_patch") or "")
    blob = " ".join(str(f) for f in findings) + " " + patch_note
    for match in _FILE_RE.finditer(blob):
        candidate = f"app/{match.group(1)}"
        if candidate in PROTECTED_FILES:
            continue
        if (ROOT / candidate).is_file():
            return candidate
    return "DATA_CORPUS_OR_CONFIG"


def _request_proposal(report: dict, audit_id: str, target_file: str) -> tuple[str | None, str | None]:
    """Return (proposed_diff, backup_snapshot). Never raises."""
    if target_file == "DATA_CORPUS_OR_CONFIG":
        return None, None
    context = "\n".join(
        [str(f) for f in (report.get("adversarial_findings") or [])]
        + [f"Verdict: {report.get('verdict')}"]
        + [f"Remediation guidance: {report.get('remediation_patch') or ''}"]
    )
    try:
        ticket = create_gemma_ide_remediation_ticket(
            audit_id=audit_id, target_rel_path=target_file, issue_context=context
        )
    except Exception as exc:
        return f"[Gemma proposal generation deferred: {exc}]", None
    if ticket.get("status") != "PROPOSAL_READY":
        return f"[Gemma proposal generation deferred: {ticket.get('reason', 'no ticket')}]", None
    backup_path = ticket.get("backup_path") or ticket.get("backup_created")
    model_name = DEFAULT_MODEL
    try:
        models = requests.get(MODEL_URL, timeout=5).json().get("models") or []
        if models and models[0].get("model"):
            model_name = str(models[0]["model"])
    except Exception:
        pass
    try:
        res = requests.post(
            GEMMA_URL,
            json={
                "model": model_name,
                "messages": [{"role": "user", "content": ticket["gemma_ide_prompt"]}],
                "temperature": 0.1,
                "max_tokens": 1800,
                "chat_template_kwargs": {"enable_thinking": False},
            },
            timeout=120,
        )
        res.raise_for_status()
        proposed_diff = res.json()["choices"][0]["message"].get("content") or ""
        if not proposed_diff.strip():
            proposed_diff = "[Gemma proposal generation deferred: empty response]"
    except Exception as exc:
        proposed_diff = f"[Gemma proposal generation deferred: {exc}]"
    return proposed_diff, backup_path


def sync_flags_with_verdict(report: dict) -> dict:
    """Open numbered flags on QUARANTINED/VETOED; auto-close them on VERIFIED."""
    init_flag_table()
    now = datetime.now(timezone.utc).isoformat()
    menu_id = report.get("menu_id", "GLOBAL")
    verdict = str(report.get("verdict", "QUARANTINED")).upper()

    if verdict == "VERIFIED":
        with _connect() as conn:
            closed_rows = conn.execute(
                "SELECT flag_id, target_file FROM victus_escalation_flags "
                "WHERE menu_id = ? AND status = 'OPEN' ORDER BY flag_id ASC",
                (menu_id,),
            ).fetchall()
            cur = conn.execute(
                "UPDATE victus_escalation_flags SET status = 'RESOLVED', resolved_at = ? "
                "WHERE menu_id = ? AND status = 'OPEN'",
                (now, menu_id),
            )
            cleared = cur.rowcount
        for closed in closed_rows:
            append_healing_event(
                f"#{int(closed['flag_id']):03d}",
                "VERIFIED_AND_CLOSED",
                "VICTUS_QWEN3_8B",
                menu_id,
                closed["target_file"],
                f"Re-audit {report.get('audit_id')} passed with score {report.get('falsification_score')}.",
            )
        return {"status": "FLAGS_CLEARED", "cleared_count": cleared}

    if verdict not in ("QUARANTINED", "VETOED"):
        return {"status": "NO_ESCALATION_NEEDED"}

    ESCALATION_DIR.mkdir(parents=True, exist_ok=True)
    findings = report.get("adversarial_findings") or []
    patch_note = str(report.get("remediation_patch") or "")
    audit_id = str(report.get("audit_id") or "")
    target_file = _pick_target_file(report)
    proposed_diff, backup_snapshot = _request_proposal(report, audit_id, target_file)

    summary = str(findings[0]) if findings else "Constitutional or data integrity breach detected."
    detail_pkg = {
        "audit_id": audit_id,
        "menu_title": report.get("menu_title"),
        "verdict": verdict,
        "falsification_score": report.get("falsification_score"),
        "articles": report.get("constitutional_articles", []),
        "findings": findings,
        "target_file": target_file,
        "backup_snapshot": backup_snapshot,
        "remediation_guidance": patch_note,
        "gemma_proposed_diff": proposed_diff,
        "detail": report.get("deterministic_telemetry", {}),
    }
    detail_json = json.dumps(detail_pkg, ensure_ascii=False)

    with _connect() as conn:
        existing = conn.execute(
            "SELECT flag_id FROM victus_escalation_flags "
            "WHERE menu_id = ? AND target_file = ? AND status = 'OPEN'",
            (menu_id, target_file),
        ).fetchone()
        if existing:
            flag_id = int(existing[0])
            conn.execute(
                "UPDATE victus_escalation_flags SET audit_id = ?, menu_title = ?, verdict = ?, "
                "issue_summary = ?, detail_json = ? WHERE flag_id = ?",
                (audit_id, report.get("menu_title", ""), verdict, summary, detail_json, flag_id),
            )
        else:
            cur = conn.execute(
                "INSERT INTO victus_escalation_flags (created_at, status, menu_id, menu_title, "
                "audit_id, verdict, target_file, issue_summary, detail_json) "
                "VALUES (?, 'OPEN', ?, ?, ?, ?, ?, ?, ?)",
                (
                    now,
                    menu_id,
                    report.get("menu_title", ""),
                    audit_id,
                    verdict,
                    target_file,
                    summary,
                    detail_json,
                ),
            )
            flag_id = int(cur.lastrowid)

    flag_number = f"#{flag_id:03d}"
    state_blob = json.dumps(
        {
            "audit_id": audit_id,
            "menu_id": menu_id,
            "verdict": verdict,
            "falsification_score": report.get("falsification_score"),
            "articles": report.get("constitutional_articles", []),
            "findings": findings,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    state_hash = hashlib.sha256(state_blob.encode("utf-8")).hexdigest()
    append_healing_event(
        flag_number,
        "DETECTED_AND_FLAGGED",
        "VICTUS_QWEN3_8B",
        menu_id,
        target_file,
        f"Audit {audit_id}; verdict {verdict}; score {report.get('falsification_score')}; "
        f"articles {', '.join(str(a) for a in (report.get('constitutional_articles') or []))}; "
        f"state_sha256 {state_hash}; {summary}",
    )
    if proposed_diff and not proposed_diff.startswith("[Gemma proposal generation deferred"):
        append_healing_event(
            flag_number,
            "REMEDIATION_PROPOSED",
            "GEMMA_4_12B_IDE",
            menu_id,
            target_file,
            f"Staged unified diff & .bak backup for clearance. backup={backup_snapshot}",
        )

    ticket_file = ESCALATION_DIR / f"FLAG_{flag_id:03d}_{audit_id}.json"
    ticket_file.write_text(
        json.dumps({"flag_number": flag_number, **detail_pkg}, indent=2, ensure_ascii=False),
        encoding="utf-8",
    )
    return {
        "status": "FLAG_ACTIVE",
        "flag_number": flag_number,
        "flag_id": flag_id,
        "ticket_file": str(ticket_file),
    }


def list_open_flags() -> list[dict]:
    init_flag_table()
    with _connect() as conn:
        rows = conn.execute(
            "SELECT flag_id, created_at, menu_id, menu_title, verdict, target_file, "
            "issue_summary, detail_json "
            "FROM victus_escalation_flags WHERE status = 'OPEN' ORDER BY flag_id ASC"
        ).fetchall()
    flags: list[dict] = []
    for r in rows:
        try:
            detail = json.loads(r["detail_json"])
        except (TypeError, ValueError):
            detail = {}
        flags.append(
            {
                "flag_id": r["flag_id"],
                "flag_code": f"#{int(r['flag_id']):03d}",
                "created_at": r["created_at"],
                "menu_id": r["menu_id"],
                "menu_title": r["menu_title"],
                "verdict": r["verdict"],
                "target_file": r["target_file"],
                "issue_summary": r["issue_summary"],
                "detail": detail,
            }
        )
    return flags
