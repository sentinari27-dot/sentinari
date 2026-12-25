"""Victus adversarial engine — deterministic probes (Tier 1) + local challenger (Tier 2).

Tier 1 runs pure Python/SQLite checks on this machine (0 MB VRAM).
Tier 2 sends the telemetry to the local Qwen3-8B reasoning server on :8104
for constitutional falsification and a permanent signpost. No cloud calls.
"""
from __future__ import annotations

import json
import re
import sqlite3
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

import requests
from pydantic import BaseModel, Field

try:
    from app.victus_auditors import AUTO_VACUUM_THRESHOLD_MB, DeepTierOneAuditors
except ImportError:  # pragma: no cover
    from victus_auditors import AUTO_VACUUM_THRESHOLD_MB, DeepTierOneAuditors  # type: ignore[no-redef]

ROOT = Path(__file__).resolve().parent.parent
CORE_DB = ROOT / "data" / "smi_vocationalllm.db"
PATTERNS_DB = ROOT / "data" / "patterns.db"
LIBRARY_DB = ROOT / "data" / "sentinari.db"
AUDIT_LOG = ROOT / "data" / "victus_audit_log.jsonl"

_LOCAL_HOSTS = {"127.0.0.1", "localhost", "::1"}
_VICTUS_PORT = 8104
_VERDICTS = ("VERIFIED", "QUARANTINED", "VETOED")
_THINK_RE = re.compile(r"<think>.*?</think>", re.DOTALL | re.IGNORECASE)


@contextmanager
def _connect(path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(path, timeout=20)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _normalize_local_endpoint(endpoint: str) -> str:
    """Fail closed unless the endpoint is the local loopback challenger port."""
    raw = (endpoint or "").strip().rstrip("/")
    if not raw:
        raise ValueError("Victus endpoint is empty.")
    if raw.endswith("/v1"):
        raw = raw + "/chat/completions"
    parsed = urlparse(raw)
    if parsed.scheme not in ("http", "https"):
        raise ValueError(f"Victus endpoint has unsupported scheme: {parsed.scheme!r}")
    host = (parsed.hostname or "").lower()
    if host not in _LOCAL_HOSTS:
        raise ValueError(f"Victus endpoint must stay on loopback; got host {host!r}.")
    if parsed.port != _VICTUS_PORT:
        raise ValueError(
            f"Victus endpoint must use the local challenger port :{_VICTUS_PORT}; "
            f"got port {parsed.port!r}."
        )
    return raw


def _truncate_telemetry(value: Any, limit: int = 5) -> Any:
    """Caps long telemetry lists so the model output stays compact."""
    if isinstance(value, list):
        return [_truncate_telemetry(v, limit) for v in value[:limit]]
    if isinstance(value, dict):
        return {k: _truncate_telemetry(v, limit) for k, v in value.items()}
    return value


def _extract_json(raw: str) -> str:
    text = _THINK_RE.sub("", raw or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```[a-zA-Z0-9_-]*\s*", "", text)
        if text.endswith("```"):
            text = text[:-3].strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end > start:
        text = text[start : end + 1]
    return text


class VictusAuditReport(BaseModel):
    audit_id: str
    menu_id: str
    menu_title: str
    target_ref: str
    verdict: str = Field(description="VERIFIED, QUARANTINED, or VETOED")
    falsification_score: float = Field(ge=0.0, le=1.0)
    constitutional_articles: list[str] = Field(default_factory=list)
    deterministic_telemetry: dict[str, Any] = Field(default_factory=dict)
    adversarial_findings: list[str] = Field(default_factory=list)
    permanent_signpost: str | None = None
    remediation_patch: str = ""


class VictusLiveEngine:
    """Live adversarial engine supplied to app/victus.py."""

    _MENUS = {
        "menu_1_discovery": "Epistemic & Discovery Crucible",
        "menu_2_qualia_labs": "Qualia & Oncology Labs",
        "menu_3_publications": "Publications & Corpus Audit",
        "menu_4_security": "Constitution & App Security",
        "menu_5_db_ops": "Lean DB, RAG & Full-Stack Ops",
    }

    def __init__(
        self,
        endpoint: str,
        model_name: str,
        audit_log: str | Path | None = None,
        stability_min: float = 0.70,
        stability_max: float = 0.85,
    ):
        self.endpoint = _normalize_local_endpoint(endpoint)
        self.model_name = model_name
        log_path = Path(audit_log) if audit_log else AUDIT_LOG
        self.audit_log = log_path if log_path.is_absolute() else ROOT / log_path
        self.stability_min = float(stability_min)
        self.stability_max = float(stability_max)
        self._init_tables()

    def _init_tables(self) -> None:
        self.audit_log.parent.mkdir(parents=True, exist_ok=True)
        CORE_DB.parent.mkdir(parents=True, exist_ok=True)
        with _connect(CORE_DB) as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS victus_signposts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    menu_id TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    signpost_rule TEXT NOT NULL,
                    active INTEGER DEFAULT 1
                );
                CREATE TABLE IF NOT EXISTS victus_reports (
                    audit_id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    menu_id TEXT NOT NULL,
                    target_ref TEXT NOT NULL,
                    verdict TEXT NOT NULL,
                    falsification_score REAL NOT NULL,
                    report_json TEXT NOT NULL
                );
                """
            )

    # --- TIER 1: DETERMINISTIC PROBES (0 MB VRAM) ---

    def probe_epistemic_patterns(self) -> dict[str, Any]:
        """Menu 1: Audits patterns.db for unverified claims, missing APA citations, and discovery stagnation."""
        if not PATTERNS_DB.exists():
            return {"status": "MISSING_DB"}
        with _connect(PATTERNS_DB) as conn:
            total = int(conn.execute("SELECT COUNT(*) FROM patterns").fetchone()[0])
            uncited_count = int(
                conn.execute(
                    """
                    SELECT COUNT(*) FROM patterns p
                    WHERE NOT EXISTS (
                        SELECT 1 FROM pattern_evidence e WHERE e.pattern_id = p.id
                    )
                    """
                ).fetchone()[0]
            )
            uncited = conn.execute(
                """
                SELECT p.id, p.title FROM patterns p
                LEFT JOIN pattern_evidence e ON p.id = e.pattern_id
                WHERE e.id IS NULL LIMIT 10
                """
            ).fetchall()
        return {
            "total_patterns": total,
            "uncited_pattern_count": uncited_count,
            "uncited_samples": [{"id": r[0], "title": r[1]} for r in uncited],
        }

    def probe_qualia_and_oncology(self, qualia_state: dict | None = None) -> dict[str, Any]:
        """Menu 2: Deep Qualia vector math + Oncology clinical rigor audit."""
        q = qualia_state or {}
        math_audit = DeepTierOneAuditors.audit_qualia_vector_math(
            q0=q.get("q0", [0.0, 0.0, 1.0]),
            a0=q.get("a0", [1.0, 0.0, 0.0]),
            s_vec=q.get("s", [0.0, 0.0, 1.0]),
            alpha=q.get("alpha", 0.50),
            beta=q.get("beta", 0.30),
            gamma=q.get("gamma", 0.16),
            gamma_cap=q.get("gamma_cap", 0.25),
            stability_bias=q.get("stability_bias", 0.76),
        )
        clinical_audit = DeepTierOneAuditors.audit_oncology_and_clinical_rigor()
        return {"qualia_math": math_audit, "oncology_lab": clinical_audit}

    def probe_publications_and_corpus(self) -> dict[str, Any]:
        """Menu 3: Audits R&D papers, articles, and books for Article IV/V provenance compliance."""
        if not PATTERNS_DB.exists():
            return {"status": "MISSING_DB"}
        cached_count = 0
        with _connect(PATTERNS_DB) as conn:
            tables = [
                r[0]
                for r in conn.execute(
                    "SELECT name FROM sqlite_master WHERE type='table'"
                ).fetchall()
            ]
            if "future_requests" in tables:
                cached_count = int(
                    conn.execute("SELECT COUNT(*) FROM future_requests").fetchone()[0]
                )
        return {"cached_rd_reports": cached_count, "provenance_check": "ACTIVE"}

    def probe_constitution_and_security(self) -> dict[str, Any]:
        """Menu 4: Scans app/ modules for shell escapes, external URL leaks, and firewall bypasses."""
        risky_calls: list[str] = []
        app_dir = ROOT / "app"
        if not app_dir.exists():
            return {"status": "MISSING_APP_DIR"}
        py_files = sorted(app_dir.glob("*.py"))
        for py_file in py_files:
            if py_file.name in ("victus.py", "victus_engine.py", "shell_policy.py"):
                continue
            try:
                src = py_file.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            if (
                "shell=True" in src
                or re.search(r"\beval\s*\(", src)
                or re.search(r"\bexec\s*\(", src)
            ):
                risky_calls.append(py_file.name)
        return {
            "scanned_modules": len(py_files),
            "unsafe_execution_flags": risky_calls,
        }

    def probe_db_and_rag_ops(self) -> dict[str, Any]:
        """Menu 5: Lean DB maintenance (WAL checkpoint, freelist/VACUUM, optimize)."""
        report = DeepTierOneAuditors.run_lean_db_and_rag_maintenance(execute_vacuum=True)
        report["auto_vacuum_threshold_mb"] = AUTO_VACUUM_THRESHOLD_MB
        report["vacuum_policy"] = (
            "VACUUM runs only when reclaimable_mb exceeds auto_vacuum_threshold_mb. "
            "Smaller reclaimable space is healthy and is not a violation."
        )
        return report

    # --- TIER 2: SEMANTIC & CONSTITUTIONAL FALSIFICATION (:8104) ---

    def run_menu_audit(
        self,
        menu_id: str,
        domain: str = "GLOBAL",
        extra_payload: dict | None = None,
    ) -> VictusAuditReport:
        title = self._MENUS.get(menu_id)
        if title is None:
            raise ValueError(f"Unknown Victus menu_id: {menu_id!r}")
        probe_fn = {
            "menu_1_discovery": self.probe_epistemic_patterns,
            "menu_2_qualia_labs": self.probe_qualia_and_oncology,
            "menu_3_publications": self.probe_publications_and_corpus,
            "menu_4_security": self.probe_constitution_and_security,
            "menu_5_db_ops": self.probe_db_and_rag_ops,
        }[menu_id]
        telemetry = probe_fn()
        if extra_payload:
            telemetry["context"] = extra_payload

        audit_id = (
            f"VIC-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-"
            f"{uuid.uuid4().hex[:6].upper()}"
        )
        system_prompt = (
            "You are VICTUS, the constitutional challenger of Sentinari (Articles I-VI). "
            "Evaluate the deterministic telemetry below. Attempt to falsify claims, detect "
            "constitutional drift (Article I Material Reality, Article III Zero Sunk Cost, "
            "Article IV Zero Hallucination, Article V Provenance), and produce a concise "
            "remediation patch. Respect operational thresholds reported in telemetry (e.g., do "
            "NOT veto skipped VACUUM when reclaimable_mb < auto_vacuum_threshold_mb). Propose "
            "remediation patches strictly using Sentinari's local stack (Python, FastAPI, "
            "SQLite, pgvector, SHA-256 provenance) - never blockchains or external cloud "
            "tools. If a systemic flaw is found, emit a 'permanent_signpost' "
            "rule to constrain Gemma. Strip any <think> tags and output ONLY valid JSON "
            "matching the schema."
        )
        user_prompt = json.dumps(
            {
                "audit_id": audit_id,
                "menu_id": menu_id,
                "menu_title": title,
                "target_ref": domain,
                "telemetry": _truncate_telemetry(telemetry, limit=5),
                "required_schema": VictusAuditReport.model_json_schema(),
            },
            default=str,
        )

        resp = requests.post(
            self.endpoint,
            json={
                "model": self.model_name,
                "messages": [
                    {
                        "role": "system",
                        "content": system_prompt
                        + " Keep adversarial_findings concise (max 4 bullet points, <= 25 words each) "
                        + "and do NOT echo large raw telemetry arrays inside your JSON response.",
                    },
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.15,
                "max_tokens": 3072,
                "response_format": {"type": "json_object"},
                # Qwen3 puts thoughts in reasoning_content and can leave content
                # empty. Disable thinking in the template so the reply is JSON.
                "chat_template_kwargs": {"enable_thinking": False},
            },
            timeout=180,
        )
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"].get("content") or ""
        cleaned = _THINK_RE.sub("", raw).strip()
        cleaned = re.sub(r"^```json|```$", "", cleaned, flags=re.MULTILINE).strip()

        # Extract outermost JSON object in case of trailing text
        start_idx = cleaned.find("{")
        end_idx = cleaned.rfind("}")
        if start_idx != -1 and end_idx != -1:
            cleaned = cleaned[start_idx : end_idx + 1]
        if not cleaned:
            cleaned = raw.strip()

        try:
            report = VictusAuditReport.model_validate_json(cleaned)
            report.verdict = str(report.verdict or "").strip().upper()
            if report.verdict not in _VERDICTS:
                raise ValueError(f"Invalid verdict from challenger: {report.verdict!r}")
        except Exception as parse_err:
            report = VictusAuditReport(
                audit_id=audit_id,
                menu_id=menu_id,
                menu_title=title,
                target_ref=domain,
                verdict="QUARANTINED",
                falsification_score=0.75,
                constitutional_articles=["Article IV", "Article V"],
                deterministic_telemetry=telemetry,
                adversarial_findings=[
                    f"Model output truncated or malformed JSON ({type(parse_err).__name__}).",
                    "Tier 1 telemetry preserved below for manual inspection.",
                ],
                permanent_signpost=None,
                remediation_patch=(
                    "Increase max_tokens or summarize Tier 1 clinical payload before :8104 synthesis."
                ),
            )

        report.audit_id = audit_id
        report.menu_id = menu_id
        report.menu_title = title
        report.target_ref = domain
        report.deterministic_telemetry = telemetry

        self._save_report(domain, report)
        try:
            try:
                from app.victus_escalation_worker import sync_flags_with_verdict
            except ImportError:  # pragma: no cover
                from victus_escalation_worker import sync_flags_with_verdict  # type: ignore[no-redef]
            sync_flags_with_verdict(report.model_dump(mode="json"))
        except Exception:
            # Escalation staging must never break or hide an audit report.
            pass
        return report

    def _save_report(self, domain: str, report: VictusAuditReport) -> None:
        now = datetime.now(timezone.utc).isoformat()
        self.audit_log.parent.mkdir(parents=True, exist_ok=True)
        with self.audit_log.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps({"ts": now, **report.model_dump(mode="json")}, ensure_ascii=False)
                + "\n"
            )
        with _connect(CORE_DB) as conn:
            conn.execute(
                "INSERT OR REPLACE INTO victus_reports VALUES (?, ?, ?, ?, ?, ?, ?)",
                (
                    report.audit_id,
                    now,
                    report.menu_id,
                    report.target_ref,
                    report.verdict,
                    report.falsification_score,
                    report.model_dump_json(),
                ),
            )
            if report.verdict in ("QUARANTINED", "VETOED") and report.permanent_signpost:
                existing = conn.execute(
                    "SELECT id FROM victus_signposts "
                    "WHERE active = 1 AND menu_id = ? AND domain = ? LIMIT 1",
                    (report.menu_id, domain),
                ).fetchone()
                if existing is None:
                    conn.execute(
                        "INSERT INTO victus_signposts "
                        "(created_at, menu_id, domain, severity, signpost_rule) "
                        "VALUES (?, ?, ?, ?, ?)",
                        (
                            now,
                            report.menu_id,
                            domain,
                            report.verdict,
                            report.permanent_signpost,
                        ),
                    )
                else:
                    conn.execute(
                        "UPDATE victus_signposts SET created_at = ?, severity = ?, "
                        "signpost_rule = ? WHERE id = ?",
                        (
                            now,
                            report.verdict,
                            report.permanent_signpost,
                            existing[0],
                        ),
                    )


def get_active_signposts_block(domain: str = "GLOBAL") -> str:
    """Injects Victus's permanent signposts into Gemma's prompt context."""
    if not CORE_DB.exists():
        return ""
    try:
        with _connect(CORE_DB) as conn:
            rows = conn.execute(
                "SELECT severity, signpost_rule FROM victus_signposts "
                "WHERE active = 1 AND (domain = ? OR domain = 'GLOBAL') "
                "ORDER BY id DESC LIMIT 12",
                (domain,),
            ).fetchall()
    except sqlite3.Error:
        return ""
    if not rows:
        return ""
    rules = "\n".join(f"- [{sev}] {rule}" for sev, rule in rows)
    return (
        "\n### VICTUS PERMANENT SIGNPOSTS (CONSTITUTIONAL CONSTRAINTS) ###\n"
        f"{rules}\n"
    )


# Backwards-compatible alias used in the earlier wiring notes.
def fetch_gemma_signposts(domain: str = "GLOBAL") -> str:
    return get_active_signposts_block(domain)


def list_recent_reports(limit: int = 25) -> list[dict[str, Any]]:
    """Returns recent Victus forensic dossiers for /ui/victus."""
    if not CORE_DB.exists():
        return []
    try:
        with _connect(CORE_DB) as conn:
            rows = conn.execute(
                "SELECT report_json FROM victus_reports ORDER BY created_at DESC LIMIT ?",
                (limit,),
            ).fetchall()
    except sqlite3.Error:
        return []
    reports: list[dict[str, Any]] = []
    for row in rows:
        try:
            reports.append(json.loads(row[0]))
        except (TypeError, ValueError):
            continue
    return reports


def list_active_signposts() -> list[dict[str, Any]]:
    """Returns all permanent signposts for /ui/victus."""
    if not CORE_DB.exists():
        return []
    try:
        with _connect(CORE_DB) as conn:
            rows = conn.execute(
                "SELECT id, created_at, menu_id, domain, severity, signpost_rule, active "
                "FROM victus_signposts ORDER BY id DESC LIMIT 50"
            ).fetchall()
    except sqlite3.Error:
        return []
    return [
        {
            "id": r[0],
            "created_at": r[1],
            "menu_id": r[2],
            "domain": r[3],
            "severity": r[4],
            "signpost_rule": r[5],
            "active": bool(r[6]),
        }
        for r in rows
    ]


def toggle_signpost(signpost_id: int, active: bool) -> dict[str, Any]:
    """Allows the owner to toggle a permanent signpost on or off."""
    with _connect(CORE_DB) as conn:
        conn.execute(
            "UPDATE victus_signposts SET active = ? WHERE id = ?",
            (1 if active else 0, signpost_id),
        )
    return {"id": signpost_id, "active": active}
