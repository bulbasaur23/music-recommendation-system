# Task: T1 - PostgreSQL + pgvector Schema & HNSW Index

## Objective
Create the database layer: SQLAlchemy models, Alembic migrations, pgvector extension, HNSW vector index, and full-text GIN index.

## Why It Matters
All embedding storage, similarity search, and hybrid search depend on this schema. Without it, T2 (CLAP) and T6 (catalog) have nowhere to persist data.

## Inputs
- `.env.template` DATABASE_URL (from T0)
- Docker Compose postgres service (pgvector image)

## Outputs
- `db/database.py`
- `db/models.py`
- `core/config.py`
- `alembic.ini`, `alembic/env.py`, `alembic/script.py.mako`
- `alembic/versions/001_initial_schema.py`
- Obsidian LLD note: `obsidian-vault/02-LLD/T1-Database-Schema.md`

## Definition of Done
- [ ] All database files created
- [ ] Alembic migration creates pgvector extension, all 5 tables, HNSW index, GIN index
- [ ] `alembic upgrade head` runs successfully (test against Docker postgres)
- [ ] Committed and pushed to GitHub

## Code Files
- `db/database.py` — engine + session + get_db()
- `db/models.py` — Track, TrackEmbedding, AudioFingerprint, SearchQuery, RateLimit
- `core/config.py` — Settings with DATABASE_URL
- `alembic/versions/001_initial_schema.py` — migration SQL

## Related Obsidian Notes
- [[02-LLD/T1-Database-Schema]]
- [[01-HLD/Architecture]]

## Notes
- HNSW index created via raw SQL in Alembic (SQLAlchemy lacks native HNSW support)
- Full-text GIN index enables hybrid search (T7) on title + artist + genre
- Next task: T2 — CLAP embedding service