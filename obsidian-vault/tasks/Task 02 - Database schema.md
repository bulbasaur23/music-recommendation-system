---
tags: [task]
task: 2
status: done
date: 2026-12-12
commits: [9d6d911]
tests: 22 passed
---
# Task 02 · Database schema

> [[Task Log]] · ← [[Task 01 - Backend skeleton]] · next → [[Task 03 - iTunes client]]

## Goal
Design the tables, map them to Python with SQLAlchemy 2.0, create them with a reviewed Alembic migration, and prove the rules hold, all against a real Postgres.

## What was built
```
tracks (1) ───< track_features (one row per feature_version)
id PK identity               track_id FK → tracks ON DELETE CASCADE ┐ composite PK
itunes_track_id UNIQUE       feature_version CHECK > 0             ┘
title, artist NOT NULL       timbre · rhythm · harmony · dynamics · genre · clap   (vector)
source CHECK (worker|on_demand)   raw jsonb
GIN trigram index on lower(title || ' ' || artist)
feature_stats (version, group) PK · mean[]/std[] same length (CHECK)
ingest_runs   id · trigger · status · counts · error
```
Files: `app/db/{base,models,session}.py`, `migrations/versions/0001_initial_schema.py` (hand-written), `GET /api/ready` (readiness probe), `tests/test_db_schema.py`; CI gained a pgvector service container.

## Concepts
- [[Relational Modelling]]: surrogate vs natural keys, composite keys, constraints as defence in depth, normalisation.
- [[SQLAlchemy ORM]]: engine and pool, session (unit of work), ACID, the identity map, transaction-per-test.
- [[Alembic Migrations]]: version control for the schema; `op.f()` naming; drift checks.
- [[pgvector]]: float32 storage, distance operators, fixed vs flexible dimensions, exact vs ANN search.
- [[Fuzzy Search with pg_trgm]]: trigrams, Jaccard similarity, the GIN inverted index.
- [[Indexes and Query Plans]]: B-tree vs GIN vs ANN, expression indexes, EXPLAIN ANALYZE.

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| Surrogate `id` + UNIQUE `itunes_track_id` | Apple's id as the PK | future sources (uploads, other stores) have no Apple id; the unique constraint still prevents duplicates and enables idempotent ingest |
| `track_features` PK `(track_id, feature_version)` | overwrite features in place | version 2 can be computed *next to* version 1, with no downtime and no doubt about which rows are stale |
| Dimensionless `vector` columns; sizes validated in app code | `vector(55)` etc. | sizes weren't known until Tasks 4–5; kNN runs in numpy, so no ANN index (which needs a fixed dimension) is required |
| `pg_trgm` + GIN expression index | a search service (Elastic, …) | typo-tolerant catalog search with no extra infrastructure ("choose boring technology") |
| Sync SQLAlchemy 2.1 + psycopg 3 | async SQLAlchemy | ML endpoints run in a thread pool anyway; sync is simpler to reason about |
| Hand-written migration, names wrapped in `op.f()` | trusting autogenerate | autogenerate misses extensions and operator-class indexes; reviewing migrations is the habit |
| Separate `musicrec_test` DB, rollback per test; skip locally / fail in CI if no DB | mocking the DB | real constraints get tested; isolated and fast; CI can never go silently green |
| `/api/ready` runs `SELECT 1` → 200/503 | liveness only | a broken DB link shows up immediately on deploy |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | Constraint named `ck_track_features_ck_track_features_…` | the naming convention was applied a **second time** to an already-full name | wrap names in `op.f()` ("this name is final") | inspect what a migration actually created (`\d table`), not what you think you wrote |
| 2 | The vector round-trip test passed **for the wrong reason** | SQLAlchemy's **identity map** returned the same Python object that was inserted, so the database was never read | expire the session; assert the float32 rounding, which only happens if the value really went through Postgres | a test must exercise what it claims to test |
| 3 | Expected numpy arrays back from pgvector, got `list[float]` | an outdated assumption about the library | read the library source; docs corrected | check the source when memory and behaviour disagree |
| 4 | `alembic check` always reported a diff for the trigram index | Alembic can't compare expression indexes (DB text vs SQL expression) | `include_object` excludes it from autogenerate; a test checks it explicitly | when a tool can't verify something, verify it yourself, don't just silence it |

## Verification
- 22 tests pass against real Postgres. They cover: migrations match models; duplicate id rejected; `ON CONFLICT DO NOTHING` twice → 1 row; CHECK and NOT NULL hold; cascade delete; pgvector `<=>` equals numpy cosine; "blinding lihgts weekend" finds Blinding Lights (similarity 0.500 vs 0.021).
- Downgrade + upgrade both work; CI passed on GitHub with the service container.

## Connects to
- [[Task Log]]
- [[Relational Modelling]]
- [[SQLAlchemy ORM]]
- [[Alembic Migrations]]
- [[pgvector]]
- [[Fuzzy Search with pg_trgm]]
- [[Indexes and Query Plans]]
