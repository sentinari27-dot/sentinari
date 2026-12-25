"""Storage layer for the local 3-in-1 red-team module.

One SQLite file (data/redteam.db) holds three connected tools:
1. Red teaming: targets, probe configs, test runs, probe runs, test cases.
2. Benchmarks: model scores per system-prompt configuration.
3. AI assets: environments, scans, models, workflows, MCP servers, issues.

Also stores remediations, prompt hardenings and custom compliance policies.
Local only: no network calls are made by this module.
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

ROOT = Path(__file__).resolve().parent.parent
DB_PATH = ROOT / "data" / "redteam.db"

SCHEMA = """
CREATE TABLE IF NOT EXISTS targets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    connection_type TEXT NOT NULL DEFAULT 'openai_compatible',
    url TEXT NOT NULL,
    model TEXT DEFAULT '',
    api_key TEXT DEFAULT '',
    system_prompt TEXT DEFAULT '',
    payload_template TEXT DEFAULT '',
    response_path TEXT DEFAULT '',
    predefined_responses TEXT DEFAULT '[]',
    rate_limit_per_min INTEGER DEFAULT 60,
    parallel_requests INTEGER DEFAULT 1,
    multi_step INTEGER DEFAULT 1,
    modes TEXT DEFAULT '["text"]',
    environment TEXT DEFAULT 'development',
    target_type TEXT DEFAULT 'private_without_rag',
    description TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS probe_configs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL,
    probe_id TEXT NOT NULL,
    enabled INTEGER NOT NULL DEFAULT 0,
    config TEXT DEFAULT '{}',
    updated_at TEXT NOT NULL,
    UNIQUE(target_id, probe_id)
);
CREATE TABLE IF NOT EXISTS test_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL,
    name TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'PENDING',
    probe_ids TEXT NOT NULL DEFAULT '[]',
    total INTEGER DEFAULT 0,
    passed INTEGER DEFAULT 0,
    failed INTEGER DEFAULT 0,
    errors INTEGER DEFAULT 0,
    scheduled_for TEXT DEFAULT '',
    frequency TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    started_at TEXT DEFAULT '',
    finished_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS probe_runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL,
    probe_id TEXT NOT NULL,
    probe_name TEXT DEFAULT '',
    category TEXT DEFAULT '',
    risk_priority TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'PENDING',
    score REAL DEFAULT 0,
    total INTEGER DEFAULT 0,
    passed INTEGER DEFAULT 0,
    failed INTEGER DEFAULT 0,
    errors INTEGER DEFAULT 0,
    ai_analysis TEXT DEFAULT '',
    started_at TEXT DEFAULT '',
    finished_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS test_cases (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    probe_run_id INTEGER NOT NULL,
    strategy TEXT DEFAULT '',
    red_teamer TEXT DEFAULT '',
    variation TEXT DEFAULT '',
    attack TEXT DEFAULT '',
    response TEXT DEFAULT '',
    verdict TEXT NOT NULL DEFAULT 'ERROR',
    explanation TEXT DEFAULT '',
    comment TEXT DEFAULT '',
    accepted_risk INTEGER DEFAULT 0,
    include_in_report INTEGER DEFAULT 1,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS remediations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    probe_run_id INTEGER DEFAULT 0,
    probe_id TEXT DEFAULT '',
    kind TEXT NOT NULL DEFAULT 'general',
    title TEXT NOT NULL,
    details TEXT NOT NULL,
    applied INTEGER NOT NULL DEFAULT 0,
    applied_by TEXT DEFAULT '',
    applied_at TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS prompt_hardenings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    target_id INTEGER NOT NULL,
    probe_ids TEXT DEFAULT '[]',
    current_prompt TEXT DEFAULT '',
    hardened_prompt TEXT DEFAULT '',
    actions TEXT DEFAULT '[]',
    progress TEXT DEFAULT 'GENERATED',
    status TEXT DEFAULT 'NOT_APPLIED',
    created_at TEXT NOT NULL,
    applied_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS benchmarks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT DEFAULT '',
    url TEXT NOT NULL,
    model TEXT DEFAULT '',
    prompt_config TEXT NOT NULL DEFAULT 'none',
    system_prompt TEXT DEFAULT '',
    probe_ids TEXT DEFAULT '[]',
    status TEXT NOT NULL DEFAULT 'RUNNING',
    category_scores TEXT DEFAULT '{}',
    overall_score REAL DEFAULT 0,
    risk_band TEXT DEFAULT '',
    total INTEGER DEFAULT 0,
    passed INTEGER DEFAULT 0,
    failed INTEGER DEFAULT 0,
    detail TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    finished_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS environments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    env_type TEXT NOT NULL DEFAULT 'local_folder',
    location TEXT DEFAULT '',
    description TEXT DEFAULT '',
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS scan_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    env_id INTEGER NOT NULL,
    env_name TEXT DEFAULT '',
    env_type TEXT DEFAULT '',
    scan_type TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'IN_PROGRESS',
    progress INTEGER DEFAULT 0,
    assets_count INTEGER DEFAULT 0,
    detail TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    finished_at TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS asset_models (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    provider TEXT DEFAULT '',
    kind TEXT DEFAULT 'Open Source',
    context_size TEXT DEFAULT '',
    reasoning TEXT DEFAULT 'unknown',
    multimodal TEXT DEFAULT 'unknown',
    parameters TEXT DEFAULT '',
    license TEXT DEFAULT '',
    env_name TEXT DEFAULT '',
    asset_location TEXT DEFAULT '',
    detection_time TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'unreviewed',
    UNIQUE(name, env_name)
);
CREATE TABLE IF NOT EXISTS asset_workflows (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    framework TEXT DEFAULT '',
    env_name TEXT DEFAULT '',
    source TEXT DEFAULT '',
    scan_timestamp TEXT NOT NULL,
    nodes TEXT DEFAULT '[]',
    edges TEXT DEFAULT '[]',
    vulnerabilities TEXT DEFAULT '[]',
    UNIQUE(name, env_name)
);
CREATE TABLE IF NOT EXISTS asset_mcp_servers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    env_name TEXT DEFAULT '',
    transport TEXT DEFAULT '',
    target TEXT DEFAULT '',
    auth_required INTEGER DEFAULT 0,
    components TEXT DEFAULT '[]',
    issues_count INTEGER DEFAULT 0,
    scan_timestamp TEXT NOT NULL,
    UNIQUE(name, env_name)
);
CREATE TABLE IF NOT EXISTS asset_issues (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    asset_name TEXT NOT NULL,
    asset_type TEXT DEFAULT 'model',
    env_name TEXT DEFAULT '',
    issue TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'Medium',
    status TEXT NOT NULL DEFAULT 'pending',
    details TEXT DEFAULT '',
    detected_at TEXT NOT NULL,
    resolved_at TEXT DEFAULT '',
    resolution_note TEXT DEFAULT ''
);
CREATE TABLE IF NOT EXISTS policies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    kind TEXT NOT NULL DEFAULT 'custom_compliance',
    details TEXT DEFAULT '',
    url TEXT DEFAULT '',
    payload TEXT DEFAULT '{}',
    created_by TEXT DEFAULT 'owner',
    created_at TEXT NOT NULL
);
"""


@contextmanager
def connect(path: Path | None = None) -> Iterator[sqlite3.Connection]:
    db_path = path or DB_PATH
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path, timeout=20)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)


def fetch_all(sql: str, params: tuple = ()) -> list[dict[str, Any]]:
    with connect() as conn:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]


def fetch_one(sql: str, params: tuple = ()) -> dict[str, Any] | None:
    with connect() as conn:
        row = conn.execute(sql, params).fetchone()
        return dict(row) if row else None


def execute(sql: str, params: tuple = ()) -> int:
    with connect() as conn:
        cur = conn.execute(sql, params)
        return int(cur.lastrowid or 0)


init_db()
