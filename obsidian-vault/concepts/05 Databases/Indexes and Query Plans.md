---
tags: [concept, track/database]
track: database
task: 2
status: written
---
# Indexes and Query Plans

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 2 (every PK/UNIQUE, `ix_tracks_search_trgm`)
> 📒 Learned in: [[Task 02 - Database schema]]

## Why indexes exist
Without an index, `WHERE itunes_track_id = 42` reads **every row** (a *sequential scan*, O(N)). An index is a separate data structure that finds rows in about O(log N).
Cost: extra disk space, and every INSERT/UPDATE must also update the index. **Index what you query, not everything.**

## Index types we use
| Type | Structure | Good for | Ours |
|---|---|---|---|
| **B-tree** (default) | balanced sorted tree | `=`, `<`, `>`, `ORDER BY`, uniqueness | every PK, `uq_tracks_itunes_track_id` |
| **GIN** | inverted index: *element → rows* | arrays, JSONB, full text, **trigrams** | `ix_tracks_search_trgm` ([[Fuzzy Search with pg_trgm]]) |
| HNSW / IVFFlat | ANN graph / clusters | vector similarity | *not used*: kNN is in numpy ([[pgvector]], [[kNN]]) |

A **UNIQUE constraint is implemented as a unique B-tree index**. That's why `ON CONFLICT (itunes_track_id)` is fast and atomic ([[Idempotency]]).

## Expression indexes
`ix_tracks_search_trgm` indexes `lower(title || ' ' || artist)`, not a column. A query only uses it if it uses **the same expression**.

## Reading a query plan
```sql
EXPLAIN ANALYZE
SELECT * FROM tracks WHERE itunes_track_id = 1440818839;
--  Index Scan using uq_tracks_itunes_track_id on tracks  (actual time=0.02..0.02 rows=1)
```
- `Seq Scan`: read everything (fine for tiny tables; Postgres *chooses* it when that's cheaper).
- `Index Scan` / `Bitmap Index Scan`: used the index.
- `EXPLAIN` estimates; `EXPLAIN ANALYZE` actually runs the query and reports real times.

With only a few rows, Postgres often prefers a sequential scan even when an index exists. The planner is cost-based, not rule-based.

## Exercise
After Task 7 seeds about 300 tracks, run `EXPLAIN ANALYZE` on a `similarity(...)` ORDER BY query, then on a `WHERE lower(title || ' ' || artist) % 'queen'` query. Which one uses the GIN index?

## Connects to
- [[Relational Modelling]]: constraints create indexes
- [[Fuzzy Search with pg_trgm]]: GIN + `gin_trgm_ops`
- [[pgvector]]: vector indexes (and why we skip them)
- [[Exact vs Approximate Nearest Neighbour Search]]: HNSW in depth, measured brute-force timings
- [[Alembic Migrations]]: indexes are created in migrations (`CREATE INDEX CONCURRENTLY` on big tables)
