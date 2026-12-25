"""Read-only local diagnostics for embedding services and retrieval storage."""
from __future__ import annotations

import json
import os
import sqlite3
import sys
from pathlib import Path
from typing import Any

import requests

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import get_settings
from app.library_router import library_path_for
from app.llm_gateway import LLMGateway


def _health(url: str) -> tuple[bool, str]:
    try:
        response = requests.get(url, timeout=2.5)
        return response.ok, f"HTTP {response.status_code}"
    except Exception as exc:
        return False, type(exc).__name__


def _sqlite_report(path: Path) -> None:
    if not path.exists():
        print(f"SQLite library: missing ({path})")
        return
    print(f"SQLite library: {path} ({path.stat().st_size / (1024**3):.2f} GiB)")
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True, timeout=5)
    try:
        docs = int(conn.execute("SELECT COUNT(*) FROM documents").fetchone()[0])
        chunks = int(conn.execute("SELECT COUNT(*) FROM chunks").fetchone()[0])
        embedded = int(conn.execute("SELECT COUNT(*) FROM chunks WHERE embedding_json IS NOT NULL AND embedding_json != ''").fetchone()[0])
        sample = conn.execute("SELECT embedding_json FROM chunks WHERE embedding_json IS NOT NULL AND embedding_json != '' LIMIT 1").fetchone()
        dimension: Any = "none"
        if sample:
            try:
                dimension = len(json.loads(sample[0]))
            except Exception:
                dimension = "invalid-json"
        print(f"SQLite rows: documents={docs:,}, chunks={chunks:,}, embedded={embedded:,}, sample_dimension={dimension}")
    finally:
        conn.close()


def _postgres_report(database_url: str) -> None:
    if not database_url:
        print("PostgreSQL target: DATABASE_URL is not set; app remains on SQLite.")
        return
    try:
        import psycopg2
        with psycopg2.connect(database_url, connect_timeout=3) as conn:
            with conn.cursor() as cur:
                cur.execute(
                    "SELECT format_type(a.atttypid, a.atttypmod) FROM pg_attribute a "
                    "WHERE a.attrelid=to_regclass('public.chunks') AND a.attname='embedding' AND NOT a.attisdropped"
                )
                row = cur.fetchone()
                if row is None:
                    print("PostgreSQL target: connected; Sentinari schema is not initialized.")
                    return
                vector_type = str(row[0])
                cur.execute("SELECT COUNT(*), COUNT(embedding) FROM chunks")
                counts = cur.fetchone()
                cur.execute("SELECT to_regclass('public.idx_chunks_embedding_hnsw')")
                has_hnsw = cur.fetchone()[0] is not None
        print(f"PostgreSQL target: connected; vector_type={vector_type}, chunks={counts[0]:,}, vectors={counts[1]:,}, hnsw_index={has_hnsw}")
    except Exception as exc:
        print(f"PostgreSQL target: connection/schema check failed ({type(exc).__name__}); connection value hidden.")


def main() -> int:
    settings = get_settings()
    llm = settings.get("llm") if isinstance(settings.get("llm"), dict) else {}
    gateway = LLMGateway(llm)
    provider = gateway.provider
    print("Sentinari retrieval diagnostic (read-only)")
    print(f"Configured provider={gateway.provider_name}; chat_model={getattr(provider, 'chat_model', '')}; embedding_model={getattr(provider, 'embedding_model', '')}; expected_dimension={llm.get('embedding_dimensions', 1024)}")

    for label, base_url in (("Chat", getattr(provider, "base_url", "")), ("Embedding", getattr(provider, "embedding_base_url", ""))):
        if not base_url:
            print(f"{label} endpoint: not configured")
            continue
        root = base_url.removesuffix("/v1").rstrip("/")
        ok, status = _health(root + "/health")
        print(f"{label} endpoint {root}: {'ready' if ok else 'unavailable'} ({status})")

    if callable(getattr(provider, "embed_query", None)):
        try:
            vector = provider.embed_query("How can urban heat affect hospital admissions across public health and infrastructure?")
            print(f"Embedding probe: {'ok' if vector else 'no vector returned'}; dimension={len(vector) if vector else 0}")
        except Exception as exc:
            print(f"Embedding probe: failed ({type(exc).__name__})")

    _sqlite_report(library_path_for())
    _postgres_report(os.environ.get("DATABASE_URL", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
