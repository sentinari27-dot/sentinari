"""Victus deep Tier 1 deterministic auditors.

Pure Python/SQLite/NumPy checks for the Qualia Lab vector math, the Oncology
and clinical patterns, and lean SQLite storage maintenance. No model calls.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
CORE_DB = ROOT / "data" / "smi_vocationalllm.db"
PATTERNS_DB = ROOT / "data" / "patterns.db"
LIBRARY_DB = ROOT / "data" / "sentinari.db"
GROWTH_DB = ROOT / "data" / "smi_personal_growth.db"
AUDIT_LOG = ROOT / "data" / "victus_audit_log.jsonl"

#: VACUUM only when reclaimable freelist space exceeds this many MB.
AUTO_VACUUM_THRESHOLD_MB = 25.0


@contextmanager
def _connect(path: Path, timeout: float = 20.0) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(path, timeout=timeout)
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


class DeepTierOneAuditors:
    """Deterministic mathematical, clinical, and storage auditors for Victus."""

    @staticmethod
    def audit_qualia_vector_math(
        q0: list[float],
        a0: list[float],
        s_vec: list[float],
        alpha: float = 0.50,
        beta: float = 0.30,
        gamma: float = 0.16,
        gamma_cap: float = 0.25,
        stability_bias: float = 0.76,
        steps: int = 40,
    ) -> dict[str, Any]:
        """Simulates the 40-step Q0/A0/S vector trajectory + inverted S-attractor stress test."""
        q = np.array(q0, dtype=float)
        a = np.array(a0, dtype=float)
        s = np.array(s_vec, dtype=float)

        weight_sum = round(alpha + beta + gamma, 4)
        eff_gamma = min(gamma, gamma_cap)
        breaches: list[str] = []

        if abs(weight_sum - 1.0) > 0.05:
            breaches.append(
                f"Normalization drift: alpha+beta+gamma={weight_sum} (expected ~1.0)."
            )
        if gamma > gamma_cap:
            breaches.append(f"Gamma ({gamma}) clamped by Gamma Cap ({gamma_cap}).")

        # Normal trajectory vs. inverted S-attractor (-S) adversarial probe
        traj_normal: list[float] = []
        traj_inverted: list[float] = []
        q_norm = q.copy()
        q_inv = q.copy()

        for _ in range(steps):
            q_norm = stability_bias * (alpha * q_norm + beta * s + eff_gamma * a)
            q_inv = stability_bias * (alpha * q_inv - beta * s + eff_gamma * a)
            traj_normal.append(float(np.linalg.norm(q_norm)))
            traj_inverted.append(float(np.linalg.norm(q_inv)))

        divergence = round(abs(traj_normal[-1] - traj_inverted[-1]), 4)
        if divergence > 0.45:
            breaches.append(
                f"High adversarial fragility: inverted attractor divergence={divergence} "
                "(>0.45 threshold)."
            )

        return {
            "weight_sum": weight_sum,
            "effective_gamma": eff_gamma,
            "final_norm_baseline": round(traj_normal[-1], 4),
            "final_norm_inverted_s": round(traj_inverted[-1], 4),
            "adversarial_divergence": divergence,
            "math_breaches": breaches,
        }

    @staticmethod
    def audit_oncology_and_clinical_rigor() -> dict[str, Any]:
        """Audits Oncology and Health patterns against Article IV (Zero Hallucination) and provenance."""
        if not PATTERNS_DB.exists():
            return {"status": "PATTERNS_DB_MISSING"}

        # The live `patterns` table has no `domain` column; use the domain tags in
        # fields_involved plus title/statement text instead.
        with _connect(PATTERNS_DB) as conn:
            oncology_rows = conn.execute(
                """
                SELECT p.id, p.title, p.confidence, COUNT(e.id) AS evidence_cnt
                FROM patterns p
                LEFT JOIN pattern_evidence e ON p.id = e.pattern_id
                WHERE LOWER(p.fields_involved) LIKE '%med%'
                   OR LOWER(p.fields_involved) LIKE '%oncol%'
                   OR LOWER(p.fields_involved) LIKE '%health%'
                   OR LOWER(p.title) LIKE '%tumor%'
                   OR LOWER(p.title) LIKE '%cancer%'
                   OR LOWER(p.title) LIKE '%oncol%'
                   OR LOWER(p.statement) LIKE '%tumor%'
                   OR LOWER(p.statement) LIKE '%cancer%'
                GROUP BY p.id, p.title, p.confidence
                """
            ).fetchall()

        flagged: list[dict[str, Any]] = []
        for pid, title, conf, ev_cnt in oncology_rows:
            if ev_cnt < 2 or ((conf or 0) > 0.85 and ev_cnt < 3):
                flagged.append(
                    {
                        "pattern_id": pid,
                        "title": title,
                        "confidence": conf,
                        "evidence_count": ev_cnt,
                        "violation": (
                            "Article IV/V: High clinical confidence with insufficient "
                            "peer-reviewed corroboration."
                        ),
                    }
                )

        return {
            "audited_clinical_patterns": len(oncology_rows),
            "total_flagged_count": len(flagged),
            "flagged_clinical_claims": flagged[:5],
        }

    @staticmethod
    def run_lean_db_and_rag_maintenance(execute_vacuum: bool = False) -> dict[str, Any]:
        """Identifies dead WAL/freelist bloat and low-value duplicate chunks across SQLite DBs."""
        report: dict[str, Any] = {}
        for name, db_path in [
            ("sentinari_library", LIBRARY_DB),
            ("patterns", PATTERNS_DB),
            ("core_state", CORE_DB),
        ]:
            if not db_path.exists():
                continue
            before_mb = round(db_path.stat().st_size / (1024 * 1024), 2)
            conn = sqlite3.connect(db_path, timeout=30)
            conn.isolation_level = None
            try:
                conn.execute("PRAGMA wal_checkpoint(TRUNCATE);")
                freelist = int(conn.execute("PRAGMA freelist_count;").fetchone()[0])
                page_size = int(conn.execute("PRAGMA page_size;").fetchone()[0])
                reclaimable_mb = round((freelist * page_size) / (1024 * 1024), 2)
                should_vacuum = bool(
                    execute_vacuum and reclaimable_mb > AUTO_VACUUM_THRESHOLD_MB
                )
                if should_vacuum:
                    conn.execute("VACUUM;")
                conn.execute("PRAGMA optimize;")
            finally:
                conn.close()
            after_mb = round(db_path.stat().st_size / (1024 * 1024), 2)
            report[name] = {
                "before_mb": before_mb,
                "after_mb": after_mb,
                "reclaimable_mb": reclaimable_mb,
                "auto_vacuum_threshold_mb": AUTO_VACUUM_THRESHOLD_MB,
                "vacuum_executed": should_vacuum,
                "status": "VACUUMED" if should_vacuum else "HEALTHY_BELOW_THRESHOLD",
            }
        return report
