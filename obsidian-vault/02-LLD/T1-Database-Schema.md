# T1 - Database Schema (LLD) — Option B (No pgvector)

## Objective
Define PostgreSQL tables with embeddings stored as JSONB, full-text GIN index for the music recommendation catalog. No pgvector extension required.

## Why It Matters
This is the persistent storage layer. Every other component (CLAP embeddings, catalog service, hybrid search, filters) depends on this schema. Similarity search is computed in Python (numpy/scikit-learn) instead of pgvector HNSW.

## Tables

| Table | Purpose |
|-------|---------|
| `tracks` | Core metadata: title, artist, genre, artwork, preview URL, source |
| `track_embeddings` | CLAP 512-dim embedding vector (JSONB) + characteristic JSON stats |
| `audio_fingerprints` | Deduplication fingerprint hash per track |
| `search_queries` | Query log for analytics |
| `rate_limits` | Fallback/audit storage for rate-limit counters |

## Indexes

| Index | Table | Type | Purpose |
|-------|-------|------|---------|
| `ix_tracks_title` | tracks | B-tree | Title lookups |
| `ix_tracks_artist` | tracks | B-tree | Artist lookups |
| `ix_tracks_genre` | tracks | B-tree | Genre filtering |
| `ix_tracks_search_vector` | tracks | GIN | Full-text hybrid search on title+artist+genre |
| `ix_track_embeddings_track_id` | track_embeddings | B-tree | Join to tracks |
| `ix_audio_fingerprints_fingerprint_hash` | audio_fingerprints | B-tree (unique) | Deduplication check |

## Embedding Storage

- **Column type:** `JSONB` (512-dim CLAP vector stored as JSON array)
- **Similarity search:** Computed in Python (numpy/scikit-learn cosine similarity) after fetching candidates from PostgreSQL
- **No pgvector extension required**
- **No HNSW index** — linear scan over fetched embeddings (suitable for small/medium catalogs; can migrate to pgvector HNSW later)

## Characteristic JSON Structure

Stored in `track_embeddings.characteristic_json`:

```json
{
  "timbre": {
    "mfcc_mean": [0.1, -0.2, ...],
    "spectral_centroid": 2500.0,
    "spectral_bandwidth": 1200.0,
    "zero_crossing_rate": 0.05
  },
  "harmony": {
    "chroma_mean": [0.1, 0.05, ...],
    "key_estimate": "C major"
  },
  "dynamics": {
    "rms_mean": 0.15,
    "peak_to_rms_ratio": 8.5
  },
  "rhythm": {
    "tempo_bpm": 124.0,
    "onset_strength_mean": 0.3,
    "beat_strength": 0.7
  }
}
```

## Code Files

- `db/database.py` — Engine, session factory, `get_db()` dependency
- `db/models.py` — SQLAlchemy declarative models
- `core/config.py` — Pydantic settings (DATABASE_URL)
- `alembic.ini` — Alembic configuration
- `alembic/env.py` — Migration environment (loads settings, imports Base.metadata)
- `alembic/versions/001_initial_schema.py` — Initial migration: pgvector extension, all tables, HNSW + GIN indexes

## Definition of Done

- [ ] `db/database.py` created with engine + session
- [ ] `db/models.py` created with all 5 tables
- [ ] `core/config.py` created with DATABASE_URL
- [ ] Alembic initialized (`alembic.ini`, `env.py`, `script.py.mako`)
- [ ] Migration `001_initial_schema.py` creates all tables + GIN index (no pgvector)
- [ ] `alembic upgrade head` runs successfully against a test PostgreSQL instance
- [ ] Committed and pushed to GitHub

## Related Obsidian Notes

- [[01-HLD/Architecture]]
- [[03-Pipeline/T2-CLAP-Embeddings]] (embeddings stored here as JSONB)
- [[04-Tasks/T0-Scaffolding]] (project setup)

## Notes
- Embeddings stored as JSONB arrays — no pgvector extension needed
- Similarity search done in Python (numpy dot product after normalizing)
- Full-text search GIN index uses `to_tsvector('english', ...)` for hybrid search in T7
- Docker Compose uses `postgres:15-alpine` (standard PostgreSQL, no pgvector)
- Can migrate to pgvector HNSW later if catalog grows large