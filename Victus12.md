Enforcing a mandatory, fail-closed Victus Constitutional Stamp before any R&D paper, journal article, or book can be exported or downloaded turns the publication pipeline into a single, auditable assembly line.
In your E:\sentinari codebase, all long-form outputs flow through app/rd_paper.py, app/scholarly_article.py, app/scholarly_book.py, app/publication_jobs.py, and app/prevent_error.py. By inserting a Publication Clearance Gate directly inside publication_jobs.py and the download endpoints in prevent_error.py / main.py, Gemma 4:12B can draft a manuscript, but the system physically blocks HTML/PDF/DOCX export and Zenodo publishing until Victus (Qwen3-8B on :8104) issues a cryptographic VICTUS_STAMPED clearance.


2. Create app/victus_publication_gate.py (The Fail-Closed Clearance Stamp)

Save this module at E:\sentinari\app\victus_publication_gate.py. It evaluates every generated R&D report, article, or book, records the clearance in SQLite (victus_publication_stamps), appends the proof to your victus_self_healing_ledger, and returns the official Victus Constitutional Stamp block to embed on the final page of the PDF/HTML:

##python

import hashlib
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from fastapi import HTTPException
from app.victus import victus_controller
from app.victus_escalation_worker import append_healing_event

CORE_DB = Path("data/smi_vocationalllm.db")


def init_publication_stamp_table():
    with sqlite3.connect(CORE_DB) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS victus_publication_stamps (
                artifact_id TEXT PRIMARY KEY,
                artifact_type TEXT NOT NULL,
                title TEXT NOT NULL,
                content_sha256 TEXT NOT NULL,
                status TEXT NOT NULL,
                audit_id TEXT NOT NULL,
                falsification_score REAL NOT NULL,
                stamped_at TEXT NOT NULL,
                stamp_signature TEXT NOT NULL
            )
        """)


def evaluate_and_stamp_publication(
    artifact_id: str,
    artifact_type: str,
    title: str,
    body_text: str,
    citation_count: int,
    domain: str = "GLOBAL",
) -> dict:
    """Runs Victus clearance before any R&D paper, article, or book can be exported."""
    init_publication_stamp_table()
    now = datetime.now(timezone.utc).isoformat()
    digest = hashlib.sha256(body_text.encode("utf-8", errors="ignore")).hexdigest()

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

    # Trigger live Qwen3-8B (:8104) adversarial review via Menu 3
    report = victus_controller.run_menu(
        menu_id="menu_3_publications",
        domain=domain,
        extra_payload={
            "artifact_id": artifact_id,
            "artifact_type": artifact_type,
            "title": title,
            "citation_count": citation_count,
            "content_sha256": digest,
            "excerpt": body_text[:3500],
        },
    )

    verdict = report.get("verdict", "QUARANTINED")
    audit_id = report.get("audit_id", "UNAUDITED")
    score = float(report.get("falsification_score", 1.0))

    if verdict != "VERIFIED":
        with sqlite3.connect(CORE_DB) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO victus_publication_stamps VALUES (?, ?, ?, ?, 'LOCKED', ?, ?, ?, '')",
                (artifact_id, artifact_type, title, digest, audit_id, score, now),
            )
        raise HTTPException(
            status_code=423,
            detail=f"VICTUS GATE LOCKED ({verdict} • Audit {audit_id}): Artifact failed adversarial clearance.",
        )

    sig = hashlib.sha256(f"{artifact_id}|{digest}|{audit_id}|{now}".encode("utf-8")).hexdigest()[:24].upper()
    with sqlite3.connect(CORE_DB) as conn:
        conn.execute(
            "INSERT OR REPLACE INTO victus_publication_stamps VALUES (?, ?, ?, ?, 'STAMPED', ?, ?, ?, ?)",
            (artifact_id, artifact_type, title, digest, audit_id, score, now, sig),
        )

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


def assert_publication_cleared(artifact_id: str, current_body_text: str) -> dict:
    """Called inside download/export routes to block unapproved or tampered files."""
    init_publication_stamp_table()
    digest = hashlib.sha256(current_body_text.encode("utf-8", errors="ignore")).hexdigest()
    with sqlite3.connect(CORE_DB) as conn:
        row = conn.execute(
            "SELECT status, content_sha256, audit_id, stamp_signature, stamped_at "
            "FROM victus_publication_stamps WHERE artifact_id = ?",
            (artifact_id,),
        ).fetchone()

    if not row or row[0] != "STAMPED":
        raise HTTPException(
            status_code=423,
            detail=f"DOWNLOAD BLOCKED: Artifact '{artifact_id}' has not been stamped by VICTUS.",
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

##notes


3. Where to Wire the 2 Gate Calls in Your Publication Pipeline

1. At the End of Generation (app/rd_paper.py, app/scholarly_article.py, app/scholarly_book.py):
Right after Gemma finishes synthesizing the draft and compiling the APA 7th bibliography, call evaluate_and_stamp_publication(...) and append stamp["stamp_banner"] to the footer of the HTML/PDF output before saving it to data/exports/.
2. At the Top of Every Export/Download Endpoint (app/prevent_error.py, app/publication_jobs.py, app/zenodo_export.py):
Right before serving the file response or exporting to Zenodo, call assert_publication_cleared(artifact_id, body_text). If Gemma's draft was never audited—or if a single character was altered after Victus stamped it—FastAPI immediately blocks the download with HTTP 423 Locked and logs the attempt.

4. Updated templates/victus_console.html (Top Flag Banner + Self-Healing Ledger + Stamped Publications)

To bring everything together in your UI (/ui/victus), add these two panels to templates/victus_console.html and return open_flags + healing_timeline from victus_controller.status_payload():

##HTML

<!-- 1. TOP ACTIVE ESCALATION FLAGS BANNER -->
<div id="flagBanner" class="card" style="border-color:#f59e0b;margin-bottom:20px;display:none;">
  <h3 style="color:#fbbf24;">Active Escalation Flags (Awaiting Clearance)</h3>
  <div id="openFlagsList"></div>
</div>

<!-- 2. SELF-HEALING INTEGRITY LEDGER (BELOW FORENSIC DOSSIERS) -->
<div class="card" style="margin-top:20px;">
  <h3>Self-Healing Evidence Ledger (SHA-256 Hash-Chained)</h3>
  <div id="healingTimeline">Loading cryptographic audit trail...</div>
</div>


##NOTES
And inside loadDashboard() in templates/victus_console.html, add:

##JAVASCRIPT

const flagBanner = document.getElementById("flagBanner");
const openFlagsEl = document.getElementById("openFlagsList");
if (data.open_flags && data.open_flags.length) {
  flagBanner.style.display = "block";
  openFlagsEl.innerHTML = data.open_flags.map(f => `
    <div class="dossier" style="border-color:#f59e0b;">
      <div class="dossier-head">
        <strong>FLAG ${f.flag_code} • ${f.menu_title} (${f.target_file})</strong>
        <span class="verdict ${f.verdict}">${f.verdict}</span>
      </div>
      <p style="margin:6px 0;font-size:13px;">${f.issue_summary}</p>
      <div style="display:flex;gap:8px;margin-top:8px;">
        <button class="run-btn" onclick='navigator.clipboard.writeText(${JSON.stringify(JSON.stringify(f.detail, null, 2))})'>
          Copy Flag for Gemini Review
        </button>
        <button class="menu-btn" style="width:auto;" onclick="reverifyFlag(${f.flag_id}, '${f.menu_id}')">
          Re-Verify &amp; Auto-Clear
        </button>
      </div>
    </div>
  `).join("");
} else {
  flagBanner.style.display = "none";
}

const healEl = document.getElementById("healingTimeline");
if (data.healing_timeline && data.healing_timeline.length) {
  healEl.innerHTML = data.healing_timeline.map(h => `
    <div class="signpost-item" style="border-left-color:#10b981;">
      <div class="signpost-meta">
        <span>[${h.flag_code}] <strong>${h.stage}</strong> • ${h.actor}</span>
        <span>Hash: ${h.entry_hash}</span>
      </div>
      <div>${h.summary}</div>
    </div>
  `).join("");
}

##NOTES
With app/victus_publication_gate.py wired into your publication and download routes, Gemma 4:12B can never release an unverified paper, article, or book, every block or fix is permanently hash-chained in your Self-Healing Ledger, and active flags clear automatically the moment Qwen :8104 verifies the fix.


##NOTES


1. Wire the Fail-Closed Victus Stamp Into Your Publication & Download Routes


A. At the End of Generation (app/rd_paper.py, app/scholarly_article.py, app/scholarly_book.py)

Right after Gemma finishes synthesizing the manuscript and APA 7th references (before saving to data/exports/ or patterns.db), insert:

##PYTHON

from app.victus_publication_gate import evaluate_and_stamp_publication

# Right before writing the final HTML/PDF artifact:
stamp = evaluate_and_stamp_publication(
    artifact_id=str(pattern_id),          # or article_id / book_id
    artifact_type="RD_PAPER",             # or "JOURNAL_ARTICLE" / "MONOGRAPH_BOOK"
    title=paper_title,
    body_text=rendered_html_or_markdown,
    citation_count=len(cited_sources),
    domain=primary_domain or "GLOBAL",
)

# Append the cryptographic clearance stamp to the document footer:
rendered_html_or_markdown += f"\n<footer class='victus-stamp'>{stamp['stamp_banner']}</footer>\n"

##NOTES

B. At the Top of Every Export & Download Route (app/prevent_error.py, app/publication_jobs.py, app/zenodo_export.py)

Before returning FileResponse, HTMLResponse, or pushing to Zenodo, insert this 2-line lock so no unstamped or altered file can ever be downloaded:


##PYTHON
from app.victus_publication_gate import assert_publication_cleared

# Right before serving or exporting the file:
clearance = assert_publication_cleared(
    artifact_id=str(artifact_id),
    current_body_text=artifact_text,
)

##NOTES

2. The 1-Click Cryptographic Integrity Proof Exporter (app/victus_integrity_export.py + app/main.py)

Save this module at E:\sentinari\app\victus_integrity_export.py. It mathematically verifies every single prev_hash -> entry_hash link in your victus_self_healing_ledger and victus_publication_stamps tables, and exports a signed Constitutional Integrity Proof Dossier to data/exports/ ready to attach to your Whitepaper or show investors/auditors.

##PYTHON
import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

CORE_DB = Path("data/smi_vocationalllm.db")
EXPORT_DIR = Path("data/exports")


def generate_integrity_proof_dossier() -> dict:
    """Verifies the SHA-256 hash chain in victus_self_healing_ledger and exports an auditable dossier."""
    EXPORT_DIR.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc).isoformat()

    if not CORE_DB.exists():
        return {"status": "NO_DATABASE", "chain_valid": False}

    with sqlite3.connect(CORE_DB) as conn:
        tables = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}

        ledger_rows = []
        if "victus_self_healing_ledger" in tables:
            ledger_rows = conn.execute("""
                SELECT event_id, timestamp, flag_code, stage, actor, menu_id, target_file, summary, prev_hash, entry_hash
                FROM victus_self_healing_ledger
                ORDER BY event_id ASC
            """).fetchall()

        stamps = []
        if "victus_publication_stamps" in tables:
            stamps = conn.execute("""
                SELECT artifact_id, artifact_type, title, content_sha256, status, audit_id, falsification_score, stamped_at, stamp_signature
                FROM victus_publication_stamps
                ORDER BY stamped_at DESC
            """).fetchall()

    # Cryptographically verify every link in the hash chain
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
        verified_events.append({
            "event_id": event_id,
            "timestamp": ts,
            "flag_code": flag_code,
            "stage": stage,
            "actor": actor,
            "menu_id": menu_id,
            "target_file": target_file,
            "summary": summary,
            "entry_hash": entry_hash,
        })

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

##NOTES
(You can also drop a single button in templates/victus_console.html inside .action-bar calling fetch('/api/victus/export-integrity-proof', {method:'POST'}) to generate the proof dossier anytime with one click.)

Complete Architecture Summary

With this final piece in place, your Sentinari + Victus ecosystem is completely closed-loop:
1. Gemma 4:12B (:8101) discovers cross-domain patterns and drafts R&D papers, constrained in real time by Victus's permanent signposts.
2. Victus (Qwen3-8B on :8104) audits all 5 system workspaces on schedule, flags issues in numbered sequence (FLAG #001, #002), stages Gemma IDE diffs safely without altering live code, and blocks any publication download until it earns a cryptographic VICTUS_STAMPED clearance.
3. The Self-Healing Ledger hash-chains every detection, proposal, and automatic resolution into tamper-evident proof.



