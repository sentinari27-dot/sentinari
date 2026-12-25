# Local PostgreSQL + pgvector retrieval

Sentinari's current SQLite library is retained as the migration source and rollback copy. The new local PostgreSQL compose file exposes only the database on loopback port `5433`; the Windows app and local model servers continue to run on the host.

## First-time setup

1. Copy `.env.example` to `.env` and replace the password in both variables with the same strong alphanumeric value. `.env` is ignored by Git.
2. Double-click `START_POSTGRES.bat`. It starts the local PostgreSQL 16 + pgvector container and keeps its data in a named Docker volume.
3. Double-click `CHECK_RETRIEVAL.bat` to check the local chat and embedding endpoints, the SQLite library's embedding width, and PostgreSQL status.
4. Double-click `MIGRATE_TO_POSTGRES.bat` once the embedding check shows 1,024 dimensions. The migration reads `data/sentinari.db`, copies stored vectors directly, and builds PostgreSQL full-text and HNSW indexes. It does not edit or delete the SQLite source.
5. Double-click `START_SENTINARI_POSTGRES.bat` to run the existing Windows model and app launcher with the PostgreSQL `DATABASE_URL` loaded from `.env`.

If PostgreSQL already contains a different vector schema, migration stops without changing it. Create a fresh target database/volume or make a deliberate backup and conversion plan before reusing that target.

## Retrieval behavior

Qwen3 document passages are embedded without an instruction prefix. Query embeddings use an explicit cross-disciplinary retrieval instruction. PostgreSQL retrieves lexical and dense candidates independently and merges them with reciprocal-rank fusion. Cross-sector retrieval queries several other Sentinari domains independently so the primary field cannot occupy the whole candidate set.

Do not delete the SQLite library until PostgreSQL row counts, vector coverage, and retrieval results have been checked against the evaluation questions you care about.
