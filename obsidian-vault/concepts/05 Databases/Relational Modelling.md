---
tags: [concept, track/database]
track: database
task: 2
status: written
---
# Relational Modelling

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 2 (`backend/app/db/models.py`, `migrations/versions/0001_initial_schema.py`)
> 📒 Learned in: [[Task 02 - Database schema]]

## Tables, rows, keys
A relational database stores **facts** in **tables** (relations). Each **row** is one fact, and each **column** has one type. The design questions are always: *what is one row?* and *what makes a row unique?*

| Table | One row = | Uniquely identified by |
|---|---|---|
| `tracks` | one song from iTunes | `id` (ours), and also `itunes_track_id` (Apple's) |
| `track_features` | one song's numbers for one extractor version | `(track_id, feature_version)` |
| `feature_stats` | catalog mean/std for one feature group and version | `(feature_version, group_name)` |
| `ingest_runs` | one crawl/ingest execution | `id` |

```
tracks ──1───────<── track_features
  id  (PK)           track_id (PK, FK → tracks.id, ON DELETE CASCADE)
  itunes_track_id    feature_version (PK)
  (UNIQUE)           timbre … clap  (vector), raw (jsonb)
```

## Primary keys: surrogate vs natural
- **Natural key**: a real-world identifier (`itunes_track_id`). Meaningful, but *we don't control it*. A second source (uploads, Spotify) wouldn't have one.
- **Surrogate key**: a meaningless number we generate (`id BIGINT GENERATED … AS IDENTITY`). Stable, compact, fast to join on.
- Senior pattern: **surrogate PK + UNIQUE constraint on the natural key**. You get stable joins *and* no duplicates.

`IDENTITY` is the modern SQL-standard replacement for `SERIAL`: the database hands out 1, 2, 3, … safely even under concurrent inserts.

## Composite primary keys
`track_features` has PK `(track_id, feature_version)`: a track can have version 1 *and* version 2 rows, but never two version-1 rows. When the extractor improves, we compute version 2 **alongside** version 1, then switch the app over. That's zero downtime and no ambiguity about which rows are stale.

## Constraints = rules the database enforces
| Constraint | Example | Protects against |
|---|---|---|
| `NOT NULL` | `title` | half-empty rows |
| `UNIQUE` | `itunes_track_id` | duplicate songs (two workers, a retried crash, two users at once) |
| `CHECK` | `source IN ('worker','on_demand')`, `cardinality(mean) = cardinality(std)` | nonsense values |
| `FOREIGN KEY … ON DELETE CASCADE` | `track_features.track_id → tracks.id` | orphan features; deleting a track deletes its features |

**Why put rules in the DB and not just in Python?** Every code path (the API, the worker, a manual `psql` session, a future bug) goes through the database. Python validation can be bypassed; constraints can't. *Defence in depth.*

## Idempotency via UNIQUE + `ON CONFLICT`
```sql
INSERT INTO tracks (...) VALUES (...)
ON CONFLICT (itunes_track_id) DO NOTHING
RETURNING id;      -- returns a row if inserted, nothing if it already existed
```
A worker can crash and re-run, and two users can trigger the same on-demand ingest at once. The result is always exactly one row. A "check first, then insert" in Python has a **race condition**: both checks see "missing", both insert. The database's unique index is **atomic**, so only one insert can win. Tested in `test_upsert_on_conflict_do_nothing_is_idempotent`.

## Normalisation (why `track_features` is a separate table)
**Normalisation** means storing each fact once, in the table where it belongs.
- `tracks` = what a song *is* (stable metadata).
- `track_features` = data *derived* from it, recomputable, versioned, with its own lifecycle.
Merging them would give a wide table full of NULLs while a song is being processed, and you couldn't keep two feature versions.

## Data types worth knowing
- `bigint`: 64-bit integers. Apple track IDs exceed 2³¹ (≈2.1 billion), so `integer` would overflow.
- `text`: unlimited strings. In Postgres, `varchar(n)` has no performance advantage.
- `timestamptz`: stored in UTC and converted on display. **Always** use it over `timestamp`.
- `jsonb`: binary JSON, queryable (`raw->>'tempo'`). Good for display data that doesn't need its own columns.
- `vector`: from pgvector, see [[pgvector]].
- `float8[]`: Postgres arrays (`feature_stats.mean`).

## Naming conventions
`base.py` sets a convention so every constraint gets a predictable name: `uq_tracks_itunes_track_id`, `fk_track_features_track_id_tracks`. Errors then name the rule that was broken (`IntegrityError … uq_tracks_itunes_track_id`), and migrations can drop constraints by name.

## Exercise
1. In `psql`, insert the same `itunes_track_id` twice and read the error message.
2. Delete a track that has features and check `track_features` afterwards.
3. Design question: uploads have no `itunes_track_id`. If we ever stored uploaded tracks, what would you change? (Hint: nullable natural key + a partial unique index `WHERE itunes_track_id IS NOT NULL`.)

## Connects to
- [[SQLAlchemy ORM]]
- [[Alembic Migrations]]
- [[Indexes and Query Plans]]
- [[Idempotency]]
- [[pgvector]]
- [[Feature Normalisation]]
- [[Upserts and ON CONFLICT]]
