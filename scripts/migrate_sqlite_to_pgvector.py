"""Sentinari SQLite to PostgreSQL + pgvector Migration Tool.

Migrates the local Sentinari library, stored embedding JSON, Article V records,
and Pattern Discovery entities, relations, and patterns into PostgreSQL 16 +
pgvector. The SQLite source is opened read-only and is never modified.
"""

from __future__ import annotations

import argparse
import json
import os
import sqlite3
import sys
import time
from pathlib import Path
from typing import Any


DEFAULT_SQLITE_PATH = Path(r"E:\Sentinari\data\sentinari.db")
DEFAULT_MAIN_SQLITE_PATH = Path(r"E:\Sentinari\data\smi_vocationalllm.db")
DEFAULT_PATTERN_SQLITE_PATH = Path(r"E:\Sentinari\data\patterns.db")
DEFAULT_VECTOR_DIM = 1024
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def parse_args():
    parser = argparse.ArgumentParser(description="Migrate Sentinari to PostgreSQL + pgvector")
    parser.add_argument("--sqlite", type=Path, default=DEFAULT_SQLITE_PATH, help="Source SQLite DB")
    parser.add_argument("--main-sqlite", type=Path, default=DEFAULT_MAIN_SQLITE_PATH, help="Source application-state SQLite DB")
    parser.add_argument("--patterns-sqlite", type=Path, default=DEFAULT_PATTERN_SQLITE_PATH, help="Source Pattern Discovery SQLite DB")
    parser.add_argument("--pg-url", type=str, default=os.environ.get("DATABASE_URL", ""), help="PostgreSQL connection string")
    parser.add_argument("--batch-size", type=int, default=5000, help="Batch commit size")
    parser.add_argument("--skip-vectors", action="store_true", help="Skip populating vectors")
    parser.add_argument("--vector-dim", type=int, default=DEFAULT_VECTOR_DIM, help="Expected source embedding width (Qwen3-Embedding-0.6B defaults to 1024)")
    parser.add_argument("--limit-chunks", type=int, default=0, help="Optional chunk limit for testing")
    return parser.parse_args()


def _pg_type_for_sqlite(declared: str) -> str:
    value = str(declared or "").upper()
    if "INT" in value:
        return "BIGINT"
    if any(token in value for token in ("REAL", "FLOA", "DOUB")):
        return "DOUBLE PRECISION"
    if "BLOB" in value:
        return "BYTEA"
    return "TEXT"


def _target_columns(cur_pg: Any, table: str) -> list[tuple[str, str, str]]:
    cur_pg.execute(
        "SELECT column_name, data_type, udt_name FROM information_schema.columns "
        "WHERE table_schema='public' AND table_name=%s ORDER BY ordinal_position",
        (table,),
    )
    return [(str(r[0]), str(r[1]), str(r[2])) for r in cur_pg.fetchall()]


def _ensure_target_table(cur_pg: Any, source_conn: sqlite3.Connection, table: str) -> list[tuple[str, str, str]]:
    from psycopg2 import sql

    source_info = source_conn.execute(f'PRAGMA table_info("{table}")').fetchall()
    target_info = _target_columns(cur_pg, table)
    target_names = {name for name, _, _ in target_info}
    if not target_info:
        defs: list[str] = []
        primary: list[tuple[int, str]] = []
        for row in source_info:
            name, declared, not_null, pk = str(row[1]), str(row[2] or ""), bool(row[3]), int(row[5] or 0)
            coldef = sql.SQL("{} {}{}").format(
                sql.Identifier(name),
                sql.SQL(_pg_type_for_sqlite(declared)),
                sql.SQL(" NOT NULL") if not_null and not pk else sql.SQL(""),
            )
            defs.append(coldef.as_string(cur_pg))
            if pk:
                primary.append((pk, name))
        if primary:
            key_cols = sql.SQL(", ").join(sql.Identifier(name) for _, name in sorted(primary))
            defs.append(sql.SQL("PRIMARY KEY ({})").format(key_cols).as_string(cur_pg))
        cur_pg.execute(
            sql.SQL("CREATE TABLE IF NOT EXISTS {} ({})").format(
                sql.Identifier(table), sql.SQL(", ").join(sql.SQL(part) for part in defs)
            )
        )
        target_info = _target_columns(cur_pg, table)
        target_names = {name for name, _, _ in target_info}

    for row in source_info:
        name, declared = str(row[1]), str(row[2] or "")
        if name in target_names:
            continue
        cur_pg.execute(
            sql.SQL("ALTER TABLE {} ADD COLUMN {} {}").format(
                sql.Identifier(table), sql.Identifier(name), sql.SQL(_pg_type_for_sqlite(declared))
            )
        )
    return _target_columns(cur_pg, table)


def _adapt_source_value(value: Any, data_type: str) -> Any:
    if value is None:
        return None
    if data_type in {"json", "jsonb"}:
        if isinstance(value, (dict, list)):
            return json.dumps(value, ensure_ascii=False)
        text = str(value)
        try:
            json.loads(text)
            return text
        except Exception:
            return json.dumps(text, ensure_ascii=False)
    if data_type == "boolean":
        return bool(value)
    if data_type in {"timestamp with time zone", "timestamp without time zone", "date"} and str(value).strip() == "":
        return None
    if data_type in {"integer", "bigint", "smallint"}:
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
    if data_type in {"real", "double precision", "numeric"}:
        try:
            return float(value)
        except (TypeError, ValueError):
            return None
    return value


def _migrate_sqlite_tables(cur_pg: Any, conn_pg: Any, source_path: Path, *, skip: set[str], batch_size: int) -> None:
    """Copy app/pattern/library auxiliary tables without changing SQLite sources."""
    if not source_path.exists():
        print(f"[*] Optional SQLite source not found; skipping {source_path.name}.")
        return
    from psycopg2 import sql
    import psycopg2.extras

    source = sqlite3.connect(f"file:{source_path}?mode=ro", uri=True)
    source.row_factory = sqlite3.Row
    try:
        table_names = [
            str(row[0])
            for row in source.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")
            if str(row[0]) not in skip and not str(row[0]).startswith("chunk_fts")
        ]
        priority = [
            "chat_sessions", "app_runtime_state", "sentinel_domains", "sentinel_scientific_fields",
            "documents", "chunks", "ingest_events", "article_v_knowledge", "pattern_entities",
            "pattern_templates", "pattern_relations", "patterns", "pattern_evidence",
            "pattern_settings", "pattern_extraction_log", "pattern_priority_queue",
            "chat_messages", "chat_session_memory", "unsupervised_runs", "unsupervised_clusters",
            "unsupervised_cluster_members", "future_requests",
        ]
        table_names.sort(key=lambda name: (priority.index(name) if name in priority else len(priority), name))
        for table in table_names:
            columns = _ensure_target_table(cur_pg, source, table)
            target_names = [name for name, _, _ in columns]
            source_names = {str(row[1]) for row in source.execute(f'PRAGMA table_info("{table}")').fetchall()}
            common = [name for name in target_names if name in source_names]
            if not common:
                continue
            count = int(source.execute(f'SELECT COUNT(*) FROM "{table}"').fetchone()[0])
            if count == 0:
                continue
            type_by_name = {name: dtype for name, dtype, _ in columns}
            placeholders = ["%s::jsonb" if type_by_name[name] in {"json", "jsonb"} else "%s" for name in common]
            template = "(" + ", ".join(placeholders) + ")"
            statement = sql.SQL("INSERT INTO {} ({}) VALUES %s ON CONFLICT DO NOTHING").format(
                sql.Identifier(table), sql.SQL(", ").join(sql.Identifier(name) for name in common)
            )
            cursor = source.execute(f'SELECT {", ".join(chr(34)+name+chr(34) for name in common)} FROM "{table}"')
            copied = 0
            while True:
                batch = cursor.fetchmany(max(100, min(batch_size, 2000)))
                if not batch:
                    break
                values = [
                    tuple(_adapt_source_value(row[index], type_by_name[name]) for index, name in enumerate(common))
                    for row in batch
                ]
                psycopg2.extras.execute_values(cur_pg, statement, values, template=template, page_size=len(values))
                conn_pg.commit()
                copied += len(values)
            print(f"    {source_path.name}:{table}: read {copied:,} rows (conflicts left unchanged).", flush=True)
    finally:
        source.close()


def run_migration():
    args = parse_args()
    if not args.sqlite.exists():
        print(f"[-] SQLite database not found at {args.sqlite}")
        sys.exit(1)

    print(f"[*] Opening SQLite source: {args.sqlite}")
    conn_sq = sqlite3.connect(f"file:{args.sqlite}?mode=ro", uri=True)
    cur_sq = conn_sq.cursor()

    docs_count = cur_sq.execute("SELECT COUNT(*) FROM documents;").fetchone()[0]
    chunks_count = cur_sq.execute("SELECT COUNT(*) FROM chunks;").fetchone()[0]
    art_v_count = cur_sq.execute("SELECT COUNT(*) FROM article_v_knowledge;").fetchone()[0]

    print(f"[+] Discovered source data:")
    print(f"    - Documents: {docs_count:,}")
    print(f"    - Chunks:    {chunks_count:,}")
    print(f"    - Article V: {art_v_count:,}")

    if not args.pg_url:
        print("[-] No --pg-url provided and DATABASE_URL environment variable is unset.")
        conn_sq.close()
        return

    import psycopg2
    import psycopg2.extras
    from pgvector.psycopg2 import register_vector

    print(f"[*] Connecting to PostgreSQL target...")
    conn_pg = psycopg2.connect(args.pg_url)
    cur_pg = conn_pg.cursor()

    # Refuse to mix incompatible vectors into an existing target. The schema
    # migration is intentionally non-destructive; use a fresh database or
    # perform an explicit backup/re-embed before changing an occupied vector column.
    cur_pg.execute(
        "SELECT format_type(a.atttypid, a.atttypmod) "
        "FROM pg_attribute a WHERE a.attrelid = to_regclass('public.chunks') "
        "AND a.attname = 'embedding' AND NOT a.attisdropped;"
    )
    existing_vector_type = cur_pg.fetchone()
    if existing_vector_type:
        current_type = str(existing_vector_type[0] or "")
        if current_type != f"vector({args.vector_dim})":
            print(f"[-] Existing target uses {current_type}; expected vector({args.vector_dim}). No schema or data was changed.")
            conn_pg.close()
            conn_sq.close()
            raise SystemExit(2)

    # 1. Apply Schema
    schema_sql_path = Path(__file__).parent / "cloud_cutover_schema.sql"
    if schema_sql_path.exists():
        print(f"[*] Applying PostgreSQL schema from {schema_sql_path.name}...")
        cur_pg.execute(schema_sql_path.read_text(encoding="utf-8"))
        conn_pg.commit()

    # Let the application's own schema definitions create operational state
    # and pattern tables before copying their SQLite rows.
    from app.db import initialize_database
    from app.pattern_store import ensure_pattern_store

    initialize_database()
    ensure_pattern_store()

    register_vector(conn_pg)

    # 2. Migrate Documents
    print(f"[*] Migrating {docs_count:,} documents...")
    t0 = time.time()
    cur_sq.execute(
        """
        SELECT id, source_id, title, source_type, source_url, source_path,
               checksum, archive_path, module, topic, scientific_field,
               vocational_discipline, source_collection, language, license,
               published_date, authors, publisher, document_metadata_json,
               raw_char_count, priority, created_at
        FROM documents ORDER BY id ASC;
        """
    )
    doc_rows = []
    for r in cur_sq:
        doc_rows.append(r)
        if len(doc_rows) >= args.batch_size:
            psycopg2.extras.execute_values(
                cur_pg,
                """
                INSERT INTO documents (
                    id, source_id, title, source_type, source_url, source_path,
                    checksum, archive_path, module, topic, scientific_field,
                    vocational_discipline, source_collection, language, license,
                    published_date, authors, publisher, document_metadata,
                    raw_char_count, priority, created_at
                ) VALUES %s ON CONFLICT (id) DO NOTHING;
                """,
                doc_rows,
                template="(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s)",
            )
            conn_pg.commit()
            doc_rows.clear()

    if doc_rows:
        psycopg2.extras.execute_values(
            cur_pg,
            """
            INSERT INTO documents (
                id, source_id, title, source_type, source_url, source_path,
                checksum, archive_path, module, topic, scientific_field,
                vocational_discipline, source_collection, language, license,
                published_date, authors, publisher, document_metadata,
                raw_char_count, priority, created_at
            ) VALUES %s ON CONFLICT (id) DO NOTHING;
            """,
            doc_rows,
            template="(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s, %s, %s)",
        )
        conn_pg.commit()
    print(f"[+] Documents migrated in {time.time() - t0:.1f}s!")

    # 4. Migrate Chunks
    cur_pg.execute("SELECT COALESCE(MAX(id), 0) FROM chunks;")
    max_chunk_id = cur_pg.fetchone()[0]
    if max_chunk_id > 0:
        print(f"[*] Resuming chunks migration from id > {max_chunk_id:,}...", flush=True)
        cur_sq.execute(
            """
            SELECT id, document_id, chunk_index, content, token_estimate, chunk_hash, metadata_json, embedding_json
            FROM chunks WHERE id > ? ORDER BY id ASC;
            """,
            (max_chunk_id,),
        )
    else:
        print(f"[*] Migrating {chunks_count:,} chunks with native vectors...", flush=True)
        cur_sq.execute(
            """
            SELECT id, document_id, chunk_index, content, token_estimate, chunk_hash, metadata_json, embedding_json
            FROM chunks ORDER BY id ASC;
            """
        )

    chunk_batch_size = min(args.batch_size, 2000)
    chunk_rows = []
    migrated_chunks = 0
    t_chunk = time.time()

    migrated_vectors = 0
    for cid, did, cidx, content, toksen, chash, meta_json, embedding_json in cur_sq:
        vec_param = None
        if not args.skip_vectors and embedding_json:
            try:
                vector = json.loads(embedding_json)
                if not isinstance(vector, list) or len(vector) != args.vector_dim:
                    actual_dim = len(vector) if isinstance(vector, list) else "non-list"
                    raise ValueError(f"Chunk {cid} has embedding dimension {actual_dim}; expected {args.vector_dim}.")
                vec_param = [float(value) for value in vector]
                migrated_vectors += 1
            except Exception as ex:
                conn_pg.rollback()
                conn_pg.close()
                conn_sq.close()
                raise RuntimeError(f"Stopped safely while migrating chunk {cid}: {ex}") from ex

        chunk_rows.append((cid, did, cidx, content, toksen, chash, meta_json, vec_param))
        migrated_chunks += 1

        if len(chunk_rows) >= chunk_batch_size:
            psycopg2.extras.execute_values(
                cur_pg,
                """
                INSERT INTO chunks (
                    id, document_id, chunk_index, content, token_estimate,
                    chunk_hash, metadata, embedding
                ) VALUES %s ON CONFLICT (id) DO NOTHING;
                """,
                chunk_rows,
                template="(%s, %s, %s, %s, %s, %s, %s::jsonb, %s)",
            )
            conn_pg.commit()
            chunk_rows.clear()
            rate = migrated_chunks / max(0.1, time.time() - t_chunk)
            print(f"    Staged {migrated_chunks:,} chunks ({rate:.0f} chunks/sec)...", flush=True)

        if args.limit_chunks and migrated_chunks >= args.limit_chunks:
            break

    if chunk_rows:
        psycopg2.extras.execute_values(
            cur_pg,
            """
            INSERT INTO chunks (
                id, document_id, chunk_index, content, token_estimate,
                chunk_hash, metadata, embedding
            ) VALUES %s ON CONFLICT (id) DO NOTHING;
            """,
            chunk_rows,
            template="(%s, %s, %s, %s, %s, %s, %s::jsonb, %s)",
        )
        conn_pg.commit()
    print(f"[+] Chunks migrated in {time.time() - t_chunk:.1f}s; {migrated_vectors:,} source embeddings matched vector({args.vector_dim}).", flush=True)

    # 5. Migrate Article V Knowledge Records
    cur_pg.execute("SELECT COALESCE(MAX(source_rowid), 0) FROM article_v_knowledge;")
    max_art_rowid = cur_pg.fetchone()[0]
    if max_art_rowid > 0:
        print(f"[*] Resuming Article V records from source_rowid > {max_art_rowid:,}...", flush=True)
        cur_sq.execute(
            """
            SELECT observation_id, source_db, source_table, source_rowid, timestamp,
                   scientific_field, falsifiable_claims, numerical_metrics,
                   epistemic_confidence, provenance_json
            FROM article_v_knowledge WHERE rowid > ? ORDER BY rowid ASC;
            """,
            (max_art_rowid,),
        )
    else:
        print(f"[*] Migrating {art_v_count:,} Article V telemetry records...", flush=True)
        cur_sq.execute(
            """
            SELECT observation_id, source_db, source_table, source_rowid, timestamp,
                   scientific_field, falsifiable_claims, numerical_metrics,
                   epistemic_confidence, provenance_json
            FROM article_v_knowledge ORDER BY rowid ASC;
            """
        )

    art_rows = []
    migrated_art = 0
    t_art = time.time()

    for r in cur_sq:
        art_rows.append(r)
        migrated_art += 1
        if len(art_rows) >= args.batch_size:
            psycopg2.extras.execute_values(
                cur_pg,
                """
                INSERT INTO article_v_knowledge (
                    observation_id, source_db, source_table, source_rowid, timestamp,
                    scientific_field, falsifiable_claims, numerical_metrics,
                    epistemic_confidence, provenance_json
                ) VALUES %s ON CONFLICT (observation_id) DO NOTHING;
                """,
                art_rows,
                template="(%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s::jsonb)",
            )
            conn_pg.commit()
            art_rows.clear()
            rate = migrated_art / max(0.1, time.time() - t_art)
            print(f"    Staged {migrated_art:,} Article V rows ({rate:.0f} rows/sec)...", flush=True)

    if art_rows:
        psycopg2.extras.execute_values(
            cur_pg,
            """
            INSERT INTO article_v_knowledge (
                observation_id, source_db, source_table, source_rowid, timestamp,
                scientific_field, falsifiable_claims, numerical_metrics,
                epistemic_confidence, provenance_json
            ) VALUES %s ON CONFLICT (observation_id) DO NOTHING;
            """,
            art_rows,
            template="(%s, %s, %s, %s, %s, %s, %s::jsonb, %s::jsonb, %s, %s::jsonb)",
        )
        conn_pg.commit()
    print(f"[+] Article V telemetry records migrated in {time.time() - t_art:.1f}s!", flush=True)

    # Preserve app state, Pattern Discovery data, and library-side auxiliary
    # tables. The primary library tables above use dedicated JSON/vector-aware
    # paths; SQLite sources are opened read-only by the helper.
    print("[*] Migrating application state, Pattern Discovery, and auxiliary tables...", flush=True)
    _migrate_sqlite_tables(
        cur_pg, conn_pg, args.main_sqlite,
        skip={"documents", "chunks", "article_v_knowledge"}, batch_size=args.batch_size,
    )
    _migrate_sqlite_tables(
        cur_pg, conn_pg, args.patterns_sqlite,
        skip={"documents", "chunks", "article_v_knowledge"}, batch_size=args.batch_size,
    )
    _migrate_sqlite_tables(
        cur_pg, conn_pg, args.sqlite,
        skip={"documents", "chunks", "article_v_knowledge"}, batch_size=args.batch_size,
    )

    # 6. Build High-Performance Vector & Full-Text Search Indexes
    print(f"[*] Building HNSW vector index on chunks(embedding)...", flush=True)
    t_idx = time.time()
    cur_pg.execute("""
        CREATE INDEX IF NOT EXISTS idx_chunks_embedding_hnsw 
        ON chunks USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
    """)
    conn_pg.commit()
    print(f"[+] HNSW vector index created in {time.time() - t_idx:.1f}s!", flush=True)

    print(f"[*] Building Full-Text Search index...", flush=True)
    t_fts = time.time()
    cur_pg.execute("""
        CREATE INDEX IF NOT EXISTS idx_chunks_fts 
        ON chunks USING gin(to_tsvector('english', substring(content, 1, 100000)));
    """)
    conn_pg.commit()
    print(f"[+] Full-Text Search index created in {time.time() - t_fts:.1f}s!", flush=True)

    conn_sq.close()
    conn_pg.close()
    print(f"[+] COMPLETE: Entire knowledge library migrated to Cloud PostgreSQL + pgvector successfully!", flush=True)


if __name__ == "__main__":
    run_migration()
