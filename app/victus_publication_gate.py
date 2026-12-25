"""Fail-closed Victus constitutional clearance gate for R&D publications.

Gemma 4:12B can draft a manuscript, but no HTML/PDF/DOCX export or Zenodo
publishing is allowed until Victus (Qwen3-8B on :8104) issues a cryptographic
VICTUS_STAMPED clearance recorded in SQLite and the self-healing ledger.
"""
from __future__ import annotations

import hashlib
import html as _html
import re
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from fastapi import HTTPException

try:
    from app.victus import victus_controller
    from app.victus_escalation_worker import append_healing_event
except ImportError:  # pragma: no cover
    from victus import victus_controller  # type: ignore[no-redef]
    from victus_escalation_worker import append_healing_event  # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parent.parent
CORE_DB = ROOT / "data" / "smi_vocationalllm.db"
_VALID_VERDICTS = {"VERIFIED", "QUARANTINED", "VETOED"}


def _canonicalize_text(raw_body: str) -> str:
    """Strip Victus footer banners, CSS/JS, and HTML tags so hashes & audits inspect pure prose."""
    text = str(raw_body or "")
    # Remove any injected Victus stamp footer before hashing
    text = re.sub(r"<footer[^>]*class=['\"]victus-stamp['\"][^>]*>[\s\S]*?</footer>", "", text, flags=re.IGNORECASE)
    # Remove <style> and <script> blocks so Qwen3-8B never receives CSS instead of manuscript prose
    text = re.sub(r"<(style|script)[^>]*>[\s\S]*?</\1>", " ", text, flags=re.IGNORECASE)
    # Strip remaining HTML tags and unescape entities
    text = re.sub(r"<[^>]+>", " ", text)
    text = _html.unescape(text)
    # Collapse all whitespace into single spaces for deterministic cross-format hashing
    return re.sub(r"\s+", " ", text).strip()


def init_publication_stamp_table() -> None:
    CORE_DB.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(CORE_DB) as conn:
        # Migrate legacy single-column PK table if present
        cols = [row[1] for row in conn.execute("PRAGMA table_info(victus_publication_stamps)").fetchall()]
        pk_cols = [row[1] for row in conn.execute("PRAGMA table_info(victus_publication_stamps)").fetchall() if row[5] > 0]
        if cols and pk_cols == ["artifact_id"]:
            conn.execute("ALTER TABLE victus_publication_stamps RENAME TO victus_publication_stamps_legacy")
            conn.execute(
                """
                CREATE TABLE victus_publication_stamps (
                    artifact_id TEXT NOT NULL,
                    artifact_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    audit_id TEXT NOT NULL,
                    falsification_score REAL NOT NULL,
                    stamped_at TEXT NOT NULL,
                    stamp_signature TEXT NOT NULL,
                    PRIMARY KEY (artifact_id, artifact_type)
                )
                """
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO victus_publication_stamps
                SELECT artifact_id, artifact_type, title, content_sha256, status,
                       audit_id, falsification_score, stamped_at, stamp_signature
                FROM victus_publication_stamps_legacy
                """
            )
            conn.execute("DROP TABLE victus_publication_stamps_legacy")
        else:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS victus_publication_stamps (
                    artifact_id TEXT NOT NULL,
                    artifact_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    content_sha256 TEXT NOT NULL,
                    status TEXT NOT NULL,
                    audit_id TEXT NOT NULL,
                    falsification_score REAL NOT NULL,
                    stamped_at TEXT NOT NULL,
                    stamp_signature TEXT NOT NULL,
                    PRIMARY KEY (artifact_id, artifact_type)
                )
                """
            )
        conn.commit()


def evaluate_and_stamp_publication(
    artifact_id: str,
    artifact_type: str,
    title: str,
    body_text: str,
    citation_count: int,
    domain: str = "GLOBAL",
) -> dict:
    """Run Victus clearance before any R&D paper, article, or book can be exported."""
    init_publication_stamp_table()
    now = datetime.now(timezone.utc).isoformat()
    canonical_prose = _canonicalize_text(body_text)
    digest = hashlib.sha256(canonical_prose.encode("utf-8", errors="ignore")).hexdigest()

    # Deterministic Article IV / V pre-gate: zero citations = immediate block
    if citation_count < 1:
        append_healing_event(
            flag_code=f"PUB-{artifact_id}",
            stage="PUBLICATION_BLOCKED_NO_CITATIONS",
            actor="VICTUS_PUBLICATION_GATE",
            menu_id="menu_3_publications",
            target_file=f"{artifact_type}:{artifact_id}",
            summary=f"Blocked '{title}' (0 APA citations; Article V breach).",
        )
        raise HTTPException(
            status_code=423,
            detail="VICTUS GATE LOCKED: Artifact has 0 verified citations (Article V Provenance).",
        )

    # Send clean prose (not CSS) to live Qwen3-8B (:8104) adversarial review via Menu 3
    report = victus_controller.run_menu(
        menu_id="menu_3_publications",
        domain=domain,
        extra_payload={
            "artifact_id": artifact_id,
            "artifact_type": artifact_type,
            "title": title,
            "citation_count": citation_count,
            "content_sha256": digest,
            "excerpt": canonical_prose[:12000],
        },
    )

    # Startup can race the local challenger: if the controller has not armed
    # yet, re-arm once and retry instead of converting REFUSED_DORMANT into a
    # content quarantine. A killed controller remains authoritative.
    if isinstance(report, dict) and report.get("status") == "REFUSED_DORMANT":
        arm_result = victus_controller.try_arm()
        if isinstance(arm_result, dict) and arm_result.get("outcome") in {"ARMED", "ALREADY_ARMED"}:
            report = victus_controller.run_menu(
                menu_id="menu_3_publications",
                domain=domain,
                extra_payload={
                    "artifact_id": artifact_id,
                    "artifact_type": artifact_type,
                    "title": title,
                    "citation_count": citation_count,
                    "content_sha256": digest,
                    "excerpt": canonical_prose[:12000],
                },
            )

    verdict = str(report.get("verdict") or "").strip().upper() if isinstance(report, dict) else ""
    audit_id = str(report.get("audit_id") or "").strip() if isinstance(report, dict) else ""
    if verdict not in _VALID_VERDICTS or not audit_id:
        # An offline/dormant auditor is not a negative content verdict. Preserve
        # that distinction so clients can retry after the local model is ready.
        status = str(report.get("status") or "NO_VERDICT") if isinstance(report, dict) else "NO_RESPONSE"
        if verdict in _VALID_VERDICTS and not audit_id:
            status = "NO_AUDIT_ID"
        try:
            append_healing_event(
                flag_code=f"PUB-{artifact_id}",
                stage="PUBLICATION_AUDIT_UNAVAILABLE",
                actor="VICTUS_PUBLICATION_GATE",
                menu_id="menu_3_publications",
                target_file=f"{artifact_type}:{artifact_id}",
                summary=f"Publication audit unavailable ({status}); no content verdict was recorded.",
            )
        except Exception:
            pass
        raise HTTPException(
            status_code=503,
            detail="VICTUS auditor is unavailable; the publication was not adjudicated. Retry when Victus is armed.",
        )

    score = float(report.get("falsification_score", 1.0) if isinstance(report, dict) else 1.0)
    reason = str(report.get("reason") or report.get("summary") or "").strip() if isinstance(report, dict) else ""

    if verdict != "VERIFIED":
        with sqlite3.connect(CORE_DB) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO victus_publication_stamps "
                "(artifact_id, artifact_type, title, content_sha256, status, audit_id, "
                "falsification_score, stamped_at, stamp_signature) "
                "VALUES (?, ?, ?, ?, 'LOCKED', ?, ?, ?, '')",
                (str(artifact_id), str(artifact_type), title, digest, audit_id, score, now),
            )
            conn.commit()
        detail_msg = f"VICTUS GATE LOCKED ({verdict} • Audit {audit_id}): Artifact failed adversarial clearance."
        if reason:
            detail_msg += f" Reason: {reason}"
        raise HTTPException(status_code=423, detail=detail_msg)

    sig = hashlib.sha256(f"{artifact_id}|{artifact_type}|{digest}|{audit_id}|{now}".encode("utf-8")).hexdigest()[:24].upper()
    with sqlite3.connect(CORE_DB) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO victus_publication_stamps "
            "(artifact_id, artifact_type, title, content_sha256, status, audit_id, "
            "falsification_score, stamped_at, stamp_signature) "
            "VALUES (?, ?, ?, ?, 'STAMPED', ?, ?, ?, ?)",
            (str(artifact_id), str(artifact_type), title, digest, audit_id, score, now, sig),
        )
        conn.commit()

    append_healing_event(
        flag_code=f"PUB-{artifact_id}",
        stage="PUBLICATION_VICTUS_STAMPED",
        actor="VICTUS_QWEN3_8B",
        menu_id="menu_3_publications",
        target_file=f"{artifact_type}:{artifact_id}",
        summary=f"Cleared & stamped '{title}' (Audit {audit_id}, Sig {sig}).",
    )

    return {
        "status": "STAMPED",
        "audit_id": audit_id,
        "stamp_signature": sig,
        "stamped_at": now,
        "content_sha256": digest,
        "stamp_banner": (
            f"VICTUS CONSTITUTIONAL CLEARANCE • AUDIT {audit_id} • "
            f"SHA-256 {digest[:16]}... • SIG {sig} • VERIFIED {now}"
        ),
    }


def assert_publication_cleared(
    artifact_id: str,
    current_body_text: str,
    artifact_type: str = "RD_PAPER",
) -> dict:
    """Called inside download/export routes to block unapproved or tampered files."""
    init_publication_stamp_table()
    canonical_prose = _canonicalize_text(current_body_text)
    digest = hashlib.sha256(canonical_prose.encode("utf-8", errors="ignore")).hexdigest()
    with sqlite3.connect(CORE_DB) as conn:
        row = conn.execute(
            "SELECT status, content_sha256, audit_id, stamp_signature, stamped_at, title "
            "FROM victus_publication_stamps WHERE artifact_id = ? AND artifact_type = ?",
            (str(artifact_id), str(artifact_type)),
        ).fetchone()

    # Legacy gate versions mislabeled a missing Victus response as LOCKED with
    # audit_id=UNAUDITED. Re-audit unchanged artifacts now that Victus is back,
    # using the rendered APA reference entries to restore the citation count.
    if row and row[0] == "LOCKED" and row[2] == "UNAUDITED" and row[1] == digest:
        citation_ids = re.findall(
            r"\bid=['\"]bib-item-(\d+)['\"]",
            str(current_body_text or ""),
            flags=re.IGNORECASE,
        )
        citation_count = len(set(citation_ids))
        if citation_count:
            return evaluate_and_stamp_publication(
                artifact_id=str(artifact_id),
                artifact_type=str(artifact_type),
                title=str(row[5] or artifact_id),
                body_text=current_body_text,
                citation_count=citation_count,
            )

    if not row or row[0] != "STAMPED":
        raise HTTPException(
            status_code=423,
            detail=f"DOWNLOAD BLOCKED: Artifact '{artifact_id}' ({artifact_type}) has not been stamped by VICTUS.",
        )
    if row[1] != digest:
        raise HTTPException(
            status_code=423,
            detail=f"DOWNLOAD BLOCKED: Content modified after VICTUS stamp ({row[2]}). Re-audit required.",
        )
    return {
        "audit_id": row[2],
        "stamp_signature": row[3],
        "stamped_at": row[4],
    }
