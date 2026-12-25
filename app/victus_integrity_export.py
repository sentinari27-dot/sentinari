"""1-click cryptographic integrity proof dossier exporter."""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE_DB = ROOT / "data" / "smi_vocationalllm.db"
EXPORT_DIR = ROOT / "data" / "exports"


def generate_integrity_proof_dossier() -> dict:
    """Verify the SHA-256 hash chain in the ledger and export an auditable dossier."""
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()

    if not CORE_DB.exists():
        return {"status": "NO_DATABASE", "chain_valid": False}

    with sqlite3.connect(CORE_DB) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

        ledger_rows = []
        if "victus_self_healing_ledger" in tables:
            ledger_rows = conn.execute(
                """
                SELECT event_id, timestamp, flag_code, stage, actor, menu_id, target_file, summary, prev_hash, entry_hash
                FROM victus_self_healing_ledger
                ORDER BY event_id ASC
                """
            ).fetchall()

        stamps = []
        if "victus_publication_stamps" in tables:
            stamps = conn.execute(
                """
                SELECT artifact_id, artifact_type, title, content_sha256, status, audit_id, falsification_score, stamped_at, stamp_signature
                FROM victus_publication_stamps
                ORDER BY stamped_at DESC
                """
            ).fetchall()

    expected_prev = "0" * 64
    chain_valid = True
    broken_at_event = None
    verified_events = []

    for r in ledger_rows:
        event_id, ts, flag_code, stage, actor, menu_id, target_file, summary, prev_hash, entry_hash = r
        recomputed = hashlib.sha256(
            f"{ts}|{flag_code}|{stage}|{actor}|{menu_id}|{target_file}|{summary}|{prev_hash}".encode("utf-8")
        ).hexdigest()

        if prev_hash != expected_prev or entry_hash != recomputed:
            chain_valid = False
            broken_at_event = event_id
            break

        expected_prev = entry_hash
        verified_events.append(
            {
                "event_id": event_id,
                "timestamp": ts,
                "flag_code": flag_code,
                "stage": stage,
                "actor": actor,
                "menu_id": menu_id,
                "target_file": target_file,
                "summary": summary,
                "entry_hash": entry_hash,
            }
        )

    dossier = {
        "document_title": "SENTINARI & VICTUS — CRYPTOGRAPHIC INTEGRITY & SELF-HEALING PROOF",
        "generated_at_utc": now,
        "constitutional_compliance": ["Article I", "Article III", "Article IV", "Article V"],
        "hash_chain_verified": chain_valid,
        "broken_at_event_id": broken_at_event,
        "total_verified_events": len(verified_events),
        "total_stamped_publications": len([s for s in stamps if s[4] == "STAMPED"]),
        "publication_clearances": [
            {
                "artifact_id": s[0],
                "artifact_type": s[1],
                "title": s[2],
                "content_sha256": s[3],
                "status": s[4],
                "audit_id": s[5],
                "falsification_score": s[6],
                "stamped_at": s[7],
                "stamp_signature": s[8],
            }
            for s in stamps
        ],
        "self_healing_audit_chain": verified_events,
    }

    out_path = EXPORT_DIR / f"victus_integrity_proof_{datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S')}.json"
    out_path.write_text(json.dumps(dossier, indent=2, ensure_ascii=False), encoding="utf-8")

    return {
        "status": "EXPORTED",
        "chain_valid": chain_valid,
        "verified_events": len(verified_events),
        "stamped_publications": dossier["total_stamped_publications"],
        "export_path": str(out_path),
    }
