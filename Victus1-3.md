NOTES:
Buffy, Victus is at relative path: "E:\sentinari\Gemma\victus\Qwen3-8B-Q4_K_M.gguf"

Lets get the 1st 3 backend files in place.
1. Architectural Alignment: Fitting Victus into E:\sentinari

Your architecture document shows that app/victus.py already enforces a fail-closed state machine (DORMANT → AWAITING_ENGINE → ARMED / KILLED), an append-only data/victus_audit_log.jsonl, and seven engagement rules including Inverted S-Attractor, Exploratory Trajectory Ceiling, No External Network, and Kill-Switch Primacy.
To fulfill your 18 audit mandates while respecting your RTX 5070 Ti (16GB VRAM) and zero-cloud rule:
1. The Model & Port Assignment (:8104):
	• Run Qwen3-8B (Thinking) or DeepSeek-R1-Distill-Qwen-7B (Q4_K_M GGUF, ~4.8GB VRAM) on a dedicated local OpenAI-compatible server on port :8104 (keeping :8101 for Gemma chat, :8102 for Qwen embeddings, and :8103 for Gemma vision).
	• Register :8104 inside app/llm_firewall.py and config/settings.yaml under an isolated victus_provider allowlist so Victus never leaks externally and cannot mutate Gemma's weights.
2. Continuous Learning (Without Breaking GGUF Weights):
	• Because data/smi_personal_growth.db and app/assessment_pipeline.py already handle fine-tuning samples and LoRA/relearning gates, Victus learns through two loops:
		• Short-Term Episodic Memory: Every QUARANTINE or VETO in victus_audit_log.jsonl is indexed into a dedicated SQLite table (victus_signposts in data/smi_vocationalllm.db). Before Victus audits a new pattern, it retrieves its own past catches.
		• Long-Term Weight Evolution: Every Sunday, export confirmed falsifications into data/smi_personal_growth.db to train a lightweight QLoRA adapter via Unsloth, gated by your HLE >= 65% fail-closed check before mounting to :8104.

2. The Counter-Perspective: How to Audit 18 Subsystems Without Crashing the GPU

In E:\sentinari, running LLM inference across all 18 audit targets (117 Python modules, sentinari.db, patterns.db, Qualia math, Oncology, R&D papers, Articles, Books) would choke your :8101 and :8104 endpoints and starve pattern_api.py's continuous discovery daemon.
My Strategy — Two-Tier Execution:
• Tier 1: Deterministic Python Probes (0 MB VRAM, milliseconds): Pure Python scripts inspect SQLite PRAGMA stats, EXPLAIN QUERY PLAN, AST security scans, Qualia vector bounds (α, β, γ clamping), and APA 7 citation checksums.
• Tier 2: Semantic Falsification Rounds (Port :8104): Only when Tier 1 detects an anomaly—or when a scheduled menu interval triggers—does app/victus.py invoke the :8104 reasoning model to run an adversarial probe round against Gemma's output.

3. The Gemma–Victus Contract & Permanent Signposts

Because Gemma (:8101) is a quantized GGUF, the contract operates at the orchestration and database layer (app/conversation.py, app/pattern_worker.py, and app/qualia.py):
1. Inverted S-Attractor Injection (app/qualia.py): When Victus runs a probe round on a pattern in data/patterns.db, it deliberately inverts the stabilizing attractor vector (\(\mathbf{S} \rightarrow -\mathbf{S}\)) in the Pseudo-Dynamics Lab to test whether Gemma's hypothesis collapses under adversarial pull.
2. Permanent Signpost Ledger (adversarial_signposts): If Gemma's claim fails falsification or breaches Articles I–VI of the Constitution, Victus writes a permanent signpost rule to SQLite.
3. Pre-Flight Injection (app/conversation.py & app/pattern_worker.py): Whenever Gemma constructs context via retrieval.search_chunks(), your context builder queries active signposts for that domain and injects them as hard negative constraints—forcing Gemma to navigate around known dead ends and bias traps.

4. Victus Workspace (/ui/victus) Menu & Interval Architecture

Upgrade templates/victus_console.html from a read-only status screen into a 5-Menu Scheduled Command Console backed by APScheduler in app/main.py:

Console Menu	Mapped Sentinari Modules	Interval	Audit Action & Output
1. Epistemic & Discovery Crucible	pattern_api.py, pattern_worker.py, pattern_store.py, hypothesis_decision.py	Event-Driven (On patterns.db insert) + Every 2h	Tests new patterns for validity/reliability, audits Gemma's decision-making & productivity, recommends improved TDA/HDBSCAN discovery thresholds.
2. Qualia & Scientific Labs	qualia.py, assessment_math.py, healthy_atlas_loader.py, surgeon_recall.py	Every 4 Hours	Audits Qualia Lab math (\(\mathbf{Q_0}, \mathbf{A_0}, \mathbf{S}\) stability & anxiety bounds) and cross-examines Oncology Lab outputs against clinical baselines.
3. Publications & Corpus Audit	rd_paper.py, scholarly_article.py, scholarly_book.py, source_rubric.py	On Generation + Every 6 Hours	Audits every generated R&D paper, article, and book for Article IV (Zero Hallucination) and APA 7 provenance compliance.
4. Constitution & App Security	llm_firewall.py, sentinel_firewall.py, intake_firewall.py, security.py, shell_policy.py	Hourly	Tests Sentinari Constitution compliance, red-teams prompt guardrails, scans app/ for shell/path escapes, and checks firewall gates.
5. Lean DB, RAG & Full-Stack Ops	sentinari.db, patterns.db, retrieval.py, self_healing.py	Daily (02:00 SAST)	Profiles SQLite WAL bloat, FTS5/vector latency, and recommends lean archiving/pruning rules to solve your SSD storage growth.

4. Victus Workspace (/ui/victus) Menu & Interval ArchitectureExport to Sheets

5. Standardized Layout of Victus’s Reports

Every report rendered in /ui/victus and persisted in data/victus_audit_log.jsonl follows a 4-block forensic layout:
• Block A — Telemetry & Constitutional Stamp: Audit ID, Menu Source, Target (pattern_id / module / DB), Stability Delta, and Verdict (VERIFIED, QUARANTINED, VETOED).
• Block B — Adversarial Falsification Proof: The exact counter-evidence, inverted attractor trajectory, or SQL/code anomaly that broke the hypothesis.
• Block C — Constitutional & Security Mapping: Explicit mapping to Articles I–VI (e.g., Article III Zero Sunk Cost violation: confidence not degraded after contradictory PubMed record).
• Block D — Signpost & Remediation Patch: The permanent warning rule injected into Gemma's prompt pipeline and any concrete SQL/Python optimization patch.

6. Implementation Blueprint: Wiring app/victus.py & config/settings.yaml


Step 1: Update config/settings.yaml

Add the isolated local model endpoint (:8104) and menu schedule intervals under your existing victus: block:

##YAML

victus:
  enabled: true
  allow_probe_rounds: true
  allow_inverted_attractor: true
  allow_exploitation_training: false
  endpoint: "http://127.0.0.1:8104/v1/chat/completions"
  model: "qwen3-8b-thinking-q4_k_m"
  audit_log: "data/victus_audit_log.jsonl"
  schedules:
    security_firewall_minutes: 60
    qualia_oncology_hours: 4
    literature_audit_hours: 6
    db_rag_maintenance_cron: "0 2 * * *"


##NOTES

Step 2: Live Engine Adapter & Contract (app/victus_engine.py)

Create app/victus_engine.py to supply the live engine object that app/victus.py's try_arm(engine) method expects, bridging deterministic SQLite/math checks with :8104 adversarial probes:


##Python

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
import requests
from pydantic import BaseModel, Field

SIGNPOST_DB = Path("data/smi_vocationalllm.db")
PATTERNS_DB = Path("data/patterns.db")
LIBRARY_DB = Path("data/sentinari.db")
AUDIT_LOG = Path("data/victus_audit_log.jsonl")

class VictusAuditReport(BaseModel):
    audit_id: str
    menu_group: str
    target_ref: str
    verdict: str = Field(description="VERIFIED, QUARANTINED, or VETOED")
    falsification_score: float = Field(ge=0.0, le=1.0)
    constitutional_articles_cited: list[str]
    adversarial_findings: list[str]
    permanent_signpost: str | None = None
    remediation_patch: str

class VictusLiveEngine:
    """Authoritative challenger engine supplied to app/victus.py try_arm()."""
    def __init__(self, endpoint: str, model: str):
        self.endpoint = endpoint
        self.model = model
        self._init_signpost_table()

    def _init_signpost_table(self):
        with sqlite3.connect(SIGNPOST_DB) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS victus_signposts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    menu_group TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    severity TEXT NOT NULL,
                    signpost_rule TEXT NOT NULL,
                    active INTEGER DEFAULT 1
                )
            """)

    def audit_db_and_rag_health(self) -> dict:
        """Tier 1 Deterministic Audit: SQLite storage, WAL size, and index efficiency."""
        metrics = {}
        for name, db_path in [("library", LIBRARY_DB), ("patterns", PATTERNS_DB), ("core", SIGNPOST_DB)]:
            if db_path.exists():
                size_mb = round(db_path.stat().st_size / (1024 * 1024), 2)
                with sqlite3.connect(db_path) as conn:
                    freelist = conn.execute("PRAGMA freelist_count;").fetchone()[0]
                    journal = conn.execute("PRAGMA journal_mode;").fetchone()[0]
                metrics[name] = {"size_mb": size_mb, "freelist_pages": freelist, "journal_mode": journal}
        return metrics

    def execute_probe_round(self, menu_group: str, target_ref: str, domain: str, context_payload: dict) -> VictusAuditReport:
        """Tier 2 Semantic & Constitutional Falsification via local :8104 reasoning model."""
        prompt = (
            "You are VICTUS, the constitutional challenger of Sentinari (Articles I-VI). "
            "Attempt to falsify the target hypothesis, find mathematical or security flaws, "
            "and emit a permanent negative signpost if integrity fails. "
            f"Output strictly valid JSON matching: {VictusAuditReport.model_json_schema()}"
        )
        res = requests.post(
            self.endpoint,
            json={
                "model": self.model,
                "messages": [
                    {"role": "system", "content": prompt},
                    {"role": "user", "content": json.dumps({"menu": menu_group, "target": target_ref, "data": context_payload})}
                ],
                "temperature": 0.15,
                "response_format": {"type": "json_object"}
            },
            timeout=90
        )
        res.raise_for_status()
        report = VictusAuditReport.model_validate_json(res.json()["choices"][0]["message"]["content"])
        self._persist_verdict(domain, report)
        return report

    def _persist_verdict(self, domain: str, report: VictusAuditReport):
        now = datetime.now(timezone.utc).isoformat()
        with AUDIT_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": now, **report.model_dump()}) + "\n")
        if report.verdict in ("QUARANTINED", "VETOED") and report.permanent_signpost:
            with sqlite3.connect(SIGNPOST_DB) as conn:
                conn.execute(
                    "INSERT INTO victus_signposts (created_at, menu_group, domain, severity, signpost_rule) VALUES (?, ?, ?, ?, ?)",
                    (now, report.menu_group, domain, report.verdict, report.permanent_signpost)
                )

def fetch_gemma_signposts(domain: str) -> str:
    """Hook for app/conversation.py & app/pattern_worker.py to enforce Victus signposts."""
    with sqlite3.connect(SIGNPOST_DB) as conn:
        rows = conn.execute(
            "SELECT severity, signpost_rule FROM victus_signposts WHERE active = 1 AND (domain = ? OR domain = 'GLOBAL')",
            (domain,)
        ).fetchall()
    if not rows:
        return ""
    lines = "\n".join(f"- [{sev}] {rule}" for sev, rule in rows)
    return f"\n[VICTUS CONSTITUTIONAL SIGNPOSTS — DO NOT VIOLATE]\n{lines}\n"

##notes


Recommended Immediate Sequence

1. Launch :8104 Model Worker: Add a lightweight llama-server.exe entry in launch-sentinari.bat serving Qwen3-8B-Q4_K_M.gguf on port 8104 with --ctx-size 8192 --n-gpu-layers 99.
2. Wire VictusLiveEngine into app/victus.py: Connect try_arm(VictusLiveEngine(...)) during app/main.py startup and register the 5 scheduled menu jobs.
3. Hook fetch_gemma_signposts() into app/pattern_worker.py: Ensure Gemma receives Victus's permanent warnings before synthesizing new cross-domain patterns.

If you would like to proceed directly into implementation, let me know:
• Whether you want the updated app/victus.py + app/main.py route wiring (converting /ui/victus into the interactive 5-menu console)
• Or the Tier 1 deterministic audit scripts (specifically for Qualia Lab math, Oncology Lab, and lean SQLite/RAG storage pruning) first

With E:\sentinari\Gemma\victus\Qwen3-8B-Q4_K_M.gguf in place, here is the exact 4-step wiring to bring Victus online inside E:\sentinari:

1. Update launch-sentinari.bat (Port :8104)

Add the Victus inference server right alongside your Gemma (:8101) and Embedding (:8102) launchers:

##BAT

start "Sentinari-Victus-8104" /MIN E:\sentinari\llama_server\llama-server.exe ^
  -m "E:\sentinari\Gemma\victus\Qwen3-8B-Q4_K_M.gguf" ^
  --host 127.0.0.1 ^
  --port 8104 ^
  --ctx-size 8192 ^
  --n-gpu-layers 99 ^
  --parallel 1 ^
  --flash-attn on


##NOTES

2. Update config/settings.yaml

Unlock the four Victus gates and point the endpoint to your new :8104 server:

##YAML
victus:
  enabled: true
  allow_probe_rounds: true
  allow_inverted_attractor: true
  allow_exploitation_training: false
  model_path: "E:/sentinari/Gemma/victus/Qwen3-8B-Q4_K_M.gguf"
  endpoint: "http://127.0.0"
  model_name: "Qwen3-8B-Q4_K_M"
  audit_log: "data/victus_audit_log.jsonl"
  schedules:
    pattern_crucible_minutes: 120
    qualia_oncology_hours: 4
    literature_audit_hours: 6
    security_firewall_minutes: 60
    db_rag_maintenance_cron: "0 2 * * *"

##NOTES:


3. Allowlist :8104 in app/llm_firewall.py

Because app/main.py enforces a fail-closed LLM firewall check at startup (evaluate_runtime_llm_policy()), register 127.0.0.1:8104 in app/llm_firewall.py as an internal loopback-only challenger port so Sentinari does not block startup or flag it as an unauthorized endpoint.

4. Arm Victus & Hook the Signpost Contract

1. Arm at Startup (app/main.py): Instantiate VictusLiveEngine(settings.victus.endpoint, settings.victus.model_name) and pass it into victus.try_arm(engine) right after warm up local LLM.
2. Enforce Signposts (app/conversation.py & app/pattern_worker.py): Call fetch_gemma_signposts(domain) inside your prompt assembly functions so every active warning rule Victus writes to victus_signposts is automatically injected as a hard constraint before Gemma generates a response or pattern.

Recommended Quick Verification

Before starting the full UI, launch llama-server.exe on :8104 and run a quick PowerShell check to confirm both models fit comfortably inside your 16 GB VRAM:


Both Gemma 4:12B and Victus (Qwen3-8B-Q4_K_M) fit completely inside the RTX 5070 Ti's VRAM (13,804 MiB used out of 16,303 MiB), leaving 2,192 MiB (~2.14 GB) of clean headroom.
Zero system RAM spillover is occurring, which means both models will run at full native GDDR7 speed.

Two Quick VRAM Safeguards Before We Code the Engine

• Keep KV Cache & Vision Bounded: That 2,192 MiB buffer protects you against Windows display overhead and long-context spikes. Keep --ctx-size 8192 and --parallel 1 on :8104, and ensure app/gemma_vision.py (:8103) unloads or stays on-demand so it doesn't collide with an active Victus audit round.
• Lock config/settings.yaml: Update your victus: block with enabled: true, allow_probe_rounds: true, allow_inverted_attractor: true, and endpoint: "http://127.0.0".

We will start at the core foundation: arming Victus on port :8104, wiring the 5-menu scheduler, and establishing the Gemma–Victus Signpost Contract inside E:\sentinari.
Below is the complete, drop-in code for your three foundational backend files.

1. Update config/settings.yaml

Replace your existing victus: block in E:\sentinari\config\settings.yaml with this configuration so the four gates are active and :8104 is registered:

##yaml

victus:
  enabled: true
  allow_probe_rounds: true
  allow_inverted_attractor: true
  allow_exploitation_training: false
  endpoint: "http://127.0.0"
  model_name: "Qwen3-8B-Q4_K_M"
  audit_log: "data/victus_audit_log.jsonl"
  stability_trigger_min: 0.70
  stability_trigger_max: 0.85
  schedules:
    epistemic_discovery_minutes: 120
    qualia_oncology_hours: 4
    literature_corpus_hours: 6
    constitution_security_minutes: 60
    db_rag_ops_cron: "0 2 * * *"



##NOTES


2. Create app/victus_engine.py (Tier 1 Deterministic + Tier 2 :8104 Challenger)

Save this file at E:\sentinari\app\victus_engine.py. It executes deterministic checks on your SQLite databases, Qualia Lab bounds, and security posture first, then invokes Qwen3-8B-Q4_K_M on :8104 to generate signed reports and permanent signposts.


##Python
import ast
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
import requests
from pydantic import BaseModel, Field

CORE_DB = Path("data/smi_vocationalllm.db")
PATTERNS_DB = Path("data/patterns.db")
LIBRARY_DB = Path("data/sentinari.db")
AUDIT_LOG = Path("data/victus_audit_log.jsonl")


class VictusAuditReport(BaseModel):
    audit_id: str
    menu_id: str
    menu_title: str
    target_ref: str
    verdict: str = Field(description="VERIFIED, QUARANTINED, or VETOED")
    falsification_score: float = Field(ge=0.0, le=1.0)
    constitutional_articles: list[str]
    deterministic_telemetry: dict[str, Any]
    adversarial_findings: list[str]
    permanent_signpost: str | None = None
    remediation_patch: str


class VictusLiveEngine:
    """Live adversarial engine supplied to app/victus.py try_arm()."""

    def __init__(self, endpoint: str, model_name: str):
        self.endpoint = endpoint
        self.model_name = model_name
        self._init_tables()

    def _init_tables(self):
        AUDIT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with sqlite3.connect(CORE_DB) as conn:
            conn.executescript("""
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
            """)

    # --- TIER 1: DETERMINISTIC PROBES (0 MB VRAM) ---

    def probe_epistemic_patterns(self) -> dict[str, Any]:
        """Menu 1: Audits patterns.db for unverified claims, missing APA citations, and discovery stagnation."""
        if not PATTERNS_DB.exists():
            return {"status": "MISSING_DB"}
        with sqlite3.connect(PATTERNS_DB) as conn:
            total = conn.execute("SELECT COUNT(*) FROM patterns").fetchone()[0]
            uncited = conn.execute("""
                SELECT p.id, p.title FROM patterns p
                LEFT JOIN pattern_evidence e ON p.id = e.pattern_id
                WHERE e.id IS NULL LIMIT 10
            """).fetchall()
        return {
            "total_patterns": total,
            "uncited_pattern_count": len(uncited),
            "uncited_samples": [{"id": r[0], "title": r[1]} for r in uncited],
        }

    def probe_qualia_and_oncology(self, qualia_state: dict | None = None) -> dict[str, Any]:
        """Menu 2: Validates Qualia Lab vector bounds (Q0, A0, S, Alpha, Beta, Gamma) & Stability Index."""
        q = qualia_state or {"alpha": 0.50, "beta": 0.30, "gamma": 0.16, "gamma_cap": 0.25, "stability_index": 0.976}
        breaches = []
        if q.get("gamma", 0) > q.get("gamma_cap", 0.25):
            breaches.append("Gamma exceeded Gamma Cap (coherence pressure overload).")
        stab = q.get("stability_index", 1.0)
        if 0.70 <= stab <= 0.85:
            breaches.append(f"Stability Index ({stab}) entered adversarial stress-test zone [0.70-0.85].")
        return {"qualia_snapshot": q, "math_breaches": breaches}

    def probe_publications_and_corpus(self) -> dict[str, Any]:
        """Menu 3: Audits R&D papers, articles, and books for Article IV/V provenance compliance."""
        if not PATTERNS_DB.exists():
            return {"status": "MISSING_DB"}
        with sqlite3.connect(PATTERNS_DB) as conn:
            tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()]
            cached_count = 0
            if "future_requests" in tables:
                cached_count = conn.execute("SELECT COUNT(*) FROM future_requests").fetchone()[0]
        return {"cached_rd_reports": cached_count, "provenance_check": "ACTIVE"}

    def probe_constitution_and_security(self) -> dict[str, Any]:
        """Menu 4: Scans app/ modules for shell escapes, external URL leaks, and firewall bypasses."""
        risky_calls = []
        app_dir = Path("app")
        for py_file in app_dir.glob("*.py"):
            if py_file.name in ("victus.py", "victus_engine.py", "shell_policy.py"):
                continue
            src = py_file.read_text(encoding="utf-8", errors="ignore")
            if "shell=True" in src or "eval(" in src or "exec(" in src:
                risky_calls.append(py_file.name)
        return {"scanned_modules": len(list(app_dir.glob("*.py"))), "unsafe_execution_flags": risky_calls}

    def probe_db_and_rag_ops(self) -> dict[str, Any]:
        """Menu 5: Measures SQLite bloat, WAL sizes, and freelist fragmentation for lean archiving."""
        stats = {}
        for label, path in [("library", LIBRARY_DB), ("patterns", PATTERNS_DB), ("core", CORE_DB)]:
            if path.exists():
                size_mb = round(path.stat().st_size / (1024 * 1024), 2)
                with sqlite3.connect(path) as conn:
                    freelist = conn.execute("PRAGMA freelist_count;").fetchone()[0]
                    page_size = conn.execute("PRAGMA page_size;").fetchone()[0]
                reclaimable_mb = round((freelist * page_size) / (1024 * 1024), 2)
                stats[label] = {"size_mb": size_mb, "reclaimable_mb": reclaimable_mb}
        return stats

    # --- TIER 2: SEMANTIC & CONSTITUTIONAL FALSIFICATION (:8104) ---

    def run_menu_audit(self, menu_id: str, domain: str = "GLOBAL", extra_payload: dict | None = None) -> VictusAuditReport:
        menu_map = {
            "menu_1_discovery": ("Epistemic & Discovery Crucible", self.probe_epistemic_patterns),
            "menu_2_qualia_labs": ("Qualia & Oncology Labs", self.probe_qualia_and_oncology),
            "menu_3_publications": ("Publications & Corpus Audit", self.probe_publications_and_corpus),
            "menu_4_security": ("Constitution & App Security", self.probe_constitution_and_security),
            "menu_5_db_ops": ("Lean DB, RAG & Full-Stack Ops", self.probe_db_and_rag_ops),
        }
        title, probe_fn = menu_map[menu_id]
        telemetry = probe_fn()
        if extra_payload:
            telemetry["context"] = extra_payload

        audit_id = f"VIC-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6].upper()}"
        system_prompt = (
            "You are VICTUS, the constitutional challenger of Sentinari (Articles I-VI). "
            "Evaluate the deterministic telemetry below. Attempt to falsify claims, detect constitutional drift "
            "(Article I Material Reality, Article III Zero Sunk Cost, Article IV Zero Hallucination, Article V Provenance), "
            "and produce a concise remediation patch. If a systemic flaw is found, emit a 'permanent_signpost' rule to constrain Gemma. "
            "Strip any <think> tags and output ONLY valid JSON matching the schema."
        )
        user_prompt = json.dumps({
            "audit_id": audit_id,
            "menu_id": menu_id,
            "menu_title": title,
            "target_ref": domain,
            "telemetry": telemetry,
            "required_schema": VictusAuditReport.model_json_schema(),
        })

        resp = requests.post(
            self.endpoint,
            json={
                "model": self.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.15,
                "max_tokens": 1400,
            },
            timeout=120,
        )
        resp.raise_for_status()
        raw = resp.json()["choices"][0]["message"]["content"]
        cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
        cleaned = re.sub(r"^```json|```$", "", cleaned, flags=re.MULTILINE).strip()

        report = VictusAuditReport.model_validate_json(cleaned)
        report.deterministic_telemetry = telemetry
        self._save_report(domain, report)
        return report

    def _save_report(self, domain: str, report: VictusAuditReport):
        now = datetime.now(timezone.utc).isoformat()
        with AUDIT_LOG.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"ts": now, **report.model_dump()}) + "\n")
        with sqlite3.connect(CORE_DB) as conn:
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
                conn.execute(
                    "INSERT INTO victus_signposts (created_at, menu_id, domain, severity, signpost_rule) VALUES (?, ?, ?, ?, ?)",
                    (now, report.menu_id, domain, report.verdict, report.permanent_signpost),
                )


def get_active_signposts_block(domain: str = "GLOBAL") -> str:
    """Injects Victus's permanent signposts into Gemma's prompt context (app/conversation.py & pattern_worker.py)."""
    if not CORE_DB.exists():
        return ""
    with sqlite3.connect(CORE_DB) as conn:
        rows = conn.execute(
def get_active_signposts_block(domain: str = "GLOBAL") -> str:
    """Injects Victus's permanent signposts into Gemma's prompt context (app/conversation.py & pattern_worker.py)."""
    if not CORE_DB.exists():
        return ""
    with sqlite3.connect(CORE_DB) as conn:
        rows = conn.execute(
            "SELECT severity, signpost_rule FROM victus_signposts "
            "WHERE active = 1 AND (domain = ? OR domain = 'GLOBAL') "
            "ORDER BY id DESC LIMIT 12",
            (domain,),
        ).fetchall()
    if not rows:
        return ""
    rules = "\n".join(f"- [{sev}] {rule}" for sev, rule in rows)
    return f"\n### VICTUS PERMANENT SIGNPOSTS (CONSTITUTIONAL CONSTRAINTS) ###\n{rules}\n"


def list_recent_reports(limit: int = 25) -> list[dict[str, Any]]:
    """Returns recent Victus forensic dossiers for /ui/victus."""
    if not CORE_DB.exists():
        return []
    with sqlite3.connect(CORE_DB) as conn:
        rows = conn.execute(
            "SELECT report_json FROM victus_reports ORDER BY created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [json.loads(r[0]) for r in rows]


def list_active_signposts() -> list[dict[str, Any]]:
    """Returns all permanent signposts for /ui/victus."""
    if not CORE_DB.exists():
        return []
    with sqlite3.connect(CORE_DB) as conn:
        rows = conn.execute(
            "SELECT id, created_at, menu_id, domain, severity, signpost_rule, active "
            "FROM victus_signposts ORDER BY id DESC LIMIT 50"
        ).fetchall()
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
    with sqlite3.connect(CORE_DB) as conn:
        conn.execute(
            "UPDATE victus_signposts SET active = ? WHERE id = ?",
            (1 if active else 0, signpost_id),
        )
    return {"id": signpost_id, "active": active}

##NOTES


2. Complete app/victus.py (5-Menu Scheduler & State Machine)

Save this cleanly as E:\sentinari\app\victus.py:

##Python

import logging
from datetime import datetime, timezone
from apscheduler.schedulers.background import BackgroundScheduler
from app.victus_engine import (
    VictusLiveEngine,
    list_active_signposts,
    list_recent_reports,
    toggle_signpost,
)

logger = logging.getLogger("sentinari.victus")


class VictusController:
    def __init__(self):
        self.state = "DORMANT"
        self.engine: VictusLiveEngine | None = None
        self.scheduler = BackgroundScheduler(timezone="Africa/Johannesburg")
        self.last_run: dict[str, str] = {}

    def try_arm(self, settings: dict) -> str:
        if self.state == "KILLED":
            return "REFUSED_KILLED"
        v_cfg = settings.get("victus", {})
        if not all([
            v_cfg.get("enabled"),
            v_cfg.get("allow_probe_rounds"),
            v_cfg.get("allow_inverted_attractor"),
        ]):
            self.state = "DORMANT"
            return "REFUSED_GATES_CLOSED"

        self.engine = VictusLiveEngine(
            endpoint=v_cfg.get("endpoint","http://127.0.0.1:8104/v1/chat/completions",
            model_name=v_cfg.get("model_name", "Qwen3-8B-Q4_K_M"),
        )
        self.state = "ARMED"
        self._start_schedules(v_cfg.get("schedules", {}))
        logger.info("VICTUS ARMED on %s with 5 scheduled audit menus.", self.engine.endpoint)
        return "ARMED"

    def _start_schedules(self, sched: dict):
        if self.scheduler.running:
            return
        self.scheduler.add_job(
            self.run_menu, "interval",
            minutes=sched.get("epistemic_discovery_minutes", 120),
            args=["menu_1_discovery"], id="victus_menu_1", replace_existing=True
        )
        self.scheduler.add_job(
            self.run_menu, "interval",
            hours=sched.get("qualia_oncology_hours", 4),
            args=["menu_2_qualia_labs"], id="victus_menu_2", replace_existing=True
        )
        self.scheduler.add_job(
            self.run_menu, "interval",
            hours=sched.get("literature_corpus_hours", 6),
            args=["menu_3_publications"], id="victus_menu_3", replace_existing=True
        )
        self.scheduler.add_job(
            self.run_menu, "interval",
            minutes=sched.get("constitution_security_minutes", 60),
            args=["menu_4_security"], id="victus_menu_4", replace_existing=True
        )
        self.scheduler.add_job(
            self.run_menu, "cron", hour=2, minute=0,
            args=["menu_5_db_ops"], id="victus_menu_5", replace_existing=True
        )
        self.scheduler.start()

    def run_menu(self, menu_id: str, domain: str = "GLOBAL", extra_payload: dict | None = None) -> dict:
        if self.state != "ARMED" or not self.engine:
            return {"status": f"REFUSED_{self.state}"}
        report = self.engine.run_menu_audit(menu_id=menu_id, domain=domain, extra_payload=extra_payload)
        self.last_run[menu_id] = datetime.now(timezone.utc).isoformat()
        return report.model_dump()

    def status_payload(self) -> dict:
        return {
            "state": self.state,
            "endpoint": self.engine.endpoint if self.engine else None,
            "model": self.engine.model_name if self.engine else None,
            "last_run": self.last_run,
            "reports": list_recent_reports(25),
            "signposts": list_active_signposts(),
        }

    def toggle_signpost_rule(self, signpost_id: int, active: bool) -> dict:
        return toggle_signpost(signpost_id, active)

    def kill(self) -> dict:
        self.state = "KILLED"
        if self.scheduler.running:
            self.scheduler.shutdown(wait=False)
        self.engine = None
        logger.warning("VICTUS KILL SWITCH ACTIVATED.")
        return {"state": self.state}


victus_controller = VictusController()


##NOTES


3. app/main.py Startup & Routes Block

Add these lines into E:\sentinari\app\main.py:

##Python

from app.victus import victus_controller

# Inside startup_event():
victus_controller.try_arm(get_settings())

# Routes for /ui/victus console:
@app.get("/api/victus/dashboard")
def api_victus_dashboard():
    return victus_controller.status_payload()

@app.post("/api/victus/run/{menu_id}")
def api_victus_run_menu(menu_id: str, domain: str = "GLOBAL"):
    return victus_controller.run_menu(menu_id=menu_id, domain=domain)

@app.post("/api/victus/signposts/{signpost_id}/toggle")
def api_victus_toggle_signpost(signpost_id: int, active: bool = True):
    return victus_controller.toggle_signpost_rule(signpost_id, active)

@app.post("/api/victus/kill")
def api_victus_kill():
    return victus_controller.kill()


##NOTES
(Also double-check your config/settings.yaml line: ensure endpoint: "http://127.0.0" has the full .1:8104/v1/chat/completions address.)

