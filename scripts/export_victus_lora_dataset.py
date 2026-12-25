"""Export confirmed VICTUS catches into a ChatML dataset for weekly QLoRA runs.

Reads data/victus_audit_log.jsonl, keeps QUARANTINED and VETOED reports, and
writes data/victus_qlora_train.jsonl. Registers the batch in
data/smi_personal_growth.db. No model training and no network calls here.
"""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
AUDIT_LOG = ROOT / "data" / "victus_audit_log.jsonl"
OUT_JSONL = ROOT / "data" / "victus_qlora_train.jsonl"
GROWTH_DB = ROOT / "data" / "smi_personal_growth.db"


def build_victus_training_corpus() -> dict:
    if not AUDIT_LOG.exists():
        return {"exported": 0, "status": "NO_AUDIT_LOG"}

    samples = []
    skipped = 0
    with AUDIT_LOG.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entry = json.loads(line)
            except ValueError:
                skipped += 1
                continue
            if entry.get("verdict") not in ("QUARANTINED", "VETOED"):
                continue

            user_msg = json.dumps(
                {
                    "menu_id": entry.get("menu_id"),
                    "target_ref": entry.get("target_ref"),
                    "telemetry": entry.get("deterministic_telemetry", {}),
                }
            )
            assistant_msg = json.dumps(
                {
                    "audit_id": entry.get("audit_id"),
                    "verdict": entry.get("verdict"),
                    "falsification_score": entry.get("falsification_score"),
                    "constitutional_articles": entry.get("constitutional_articles", []),
                    "adversarial_findings": entry.get("adversarial_findings", []),
                    "permanent_signpost": entry.get("permanent_signpost"),
                    "remediation_patch": entry.get("remediation_patch"),
                }
            )
            samples.append(
                {
                    "messages": [
                        {
                            "role": "system",
                            "content": (
                                "You are VICTUS, the constitutional challenger of "
                                "Sentinari (Articles I-VI)."
                            ),
                        },
                        {"role": "user", "content": user_msg},
                        {"role": "assistant", "content": assistant_msg},
                    ]
                }
            )

    OUT_JSONL.parent.mkdir(parents=True, exist_ok=True)
    with OUT_JSONL.open("w", encoding="utf-8") as out:
        for sample in samples:
            out.write(json.dumps(sample, ensure_ascii=False) + "\n")

    batch_id = None
    if GROWTH_DB.exists() and samples:
        conn = sqlite3.connect(GROWTH_DB, timeout=20)
        try:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS victus_lora_batches (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    created_at TEXT NOT NULL,
                    sample_count INTEGER NOT NULL,
                    output_path TEXT NOT NULL
                )
                """
            )
            cur = conn.execute(
                "INSERT INTO victus_lora_batches (created_at, sample_count, output_path) "
                "VALUES (?, ?, ?)",
                (
                    datetime.now(timezone.utc).isoformat(),
                    len(samples),
                    str(OUT_JSONL),
                ),
            )
            batch_id = cur.lastrowid
            conn.commit()
        finally:
            conn.close()

    result = {"exported": len(samples), "output_file": str(OUT_JSONL)}
    if skipped:
        result["skipped_bad_lines"] = skipped
    if batch_id is not None:
        result["batch_id"] = batch_id
    return result


if __name__ == "__main__":
    print(json.dumps(build_victus_training_corpus(), indent=2))
