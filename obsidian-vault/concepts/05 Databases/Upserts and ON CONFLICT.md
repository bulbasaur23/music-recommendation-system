---
tags: [concept, track/database]
track: database
task: 6
status: written
---
# Upserts and ON CONFLICT

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 6 (`backend/app/ingest/pipeline.py`, `Ingestor._store`)
> 📒 Learned in: [[Task 06 - Ingestion pipeline]]

## The problem
"Insert this track, or if it already exists, update it." The naive version is two statements:

```python
row = select(...)            # 1. does it exist?
if row: update(...)          # 2a.
else:   insert(...)          # 2b.
```

Between step 1 and step 2, **another worker can insert the same song**. Both see "missing", both insert, and one of them crashes on the `UNIQUE` constraint (or, without the constraint, you get a duplicate). This is the *check-then-act* race from [[Idempotency]].

## The fix: let the database decide, in one statement
An **upsert** (update + insert) is a single atomic statement:

```sql
INSERT INTO tracks (itunes_track_id, title, artist, preview_url, source, ...)
VALUES (1440818839, 'Blinding Lights', 'The Weeknd', 'https://…', 'worker', ...)
ON CONFLICT (itunes_track_id) DO UPDATE
   SET title       = excluded.title,
       preview_url = excluded.preview_url          -- (and the other metadata columns)
RETURNING id, (xmax = 0) AS inserted;
```

- **`ON CONFLICT (itunes_track_id)`** names the *conflict target*. Postgres needs a unique index or constraint on exactly those columns (here `uq_tracks_itunes_track_id`, from Task 2). That index is called the **arbiter index**: it is what detects the clash.
- **`excluded`** is a pseudo-table holding *the row you tried to insert*. `SET title = excluded.title` means "take the new value".
- Columns you leave out of `SET` keep their old value. We deliberately leave out `source` and `created_at`: **the first writer wins** those, because a track first found on demand stays "on_demand".

Postgres's documentation guarantees an **atomic insert-or-update outcome** even under heavy concurrency. If another transaction is inserting the same key right now and hasn't committed yet, our statement **waits** on the arbiter index. Once the other transaction commits, ours takes the `DO UPDATE` branch; if it rolled back instead, ours inserts. No error, no duplicate.

## DO NOTHING vs DO UPDATE: the RETURNING gotcha
| | `DO NOTHING` | `DO UPDATE` |
|---|---|---|
| On conflict | row untouched | row updated |
| `RETURNING` on conflict | **returns no row** | returns the row |
| Use when | you don't need the id back (Task 2's test) | you need the id for a child row (Task 6) |

`ON CONFLICT DO NOTHING RETURNING id` gives back **nothing** for a row that already existed, so you can't write its `track_features` row without a second query. That is why the pipeline uses `DO UPDATE`. It also refreshes metadata Apple changes over time, such as preview URLs.

## "Was it inserted or updated?": the `xmax` trick
Postgres uses **MVCC** (multi-version concurrency control): an `UPDATE` writes a *new version* of the row, and every row version carries hidden system columns. `xmin` is the transaction that created it. `xmax` is the transaction that deleted or locked it, and is 0 if none has.

- A freshly **inserted** row: `xmax = 0`.
- A row produced by the **`DO UPDATE`** branch carries the id of the transaction that locked it to update it, so `xmax ≠ 0`.

So `RETURNING (xmax = 0) AS inserted` tells `ADDED` apart from `REEXTRACTED` in the same round trip. **Caveat:** this relies on an implementation detail of MVCC, not a documented API. It is very widely used, and our tests pin it down: `test_racing_workers_do_not_duplicate_or_crash` asserts `REEXTRACTED`, so a Postgres change would fail loudly rather than silently.

## Upserting the child row too
`track_features` has a **composite** primary key `(track_id, feature_version)`, and that key is its conflict target:

```sql
INSERT INTO track_features (track_id, feature_version, timbre, ..., clap, raw)
VALUES (...)
ON CONFLICT (track_id, feature_version) DO UPDATE
   SET timbre = excluded.timbre, ..., raw = excluded.raw, created_at = now();
```

A version bump (`FEATURE_VERSION = 2`) **adds** a second row next to version 1, because the key differs. Re-running the same version **replaces** the row, because the key is the same. Both are tested.

## In SQLAlchemy
```python
from sqlalchemy.dialects.postgresql import insert   # the Postgres-specific insert

stmt = insert(Track).values(**row)
stmt = stmt.on_conflict_do_update(
    index_elements=[Track.itunes_track_id],
    set_={col: stmt.excluded[col] for col in METADATA_COLUMNS},
).returning(Track.id, text("(xmax = 0) AS inserted"))
track_id, inserted = session.execute(stmt).one()
```

## How we proved the tests matter (mutation check)
We temporarily deleted the `on_conflict_do_update(...)` clause and re-ran the tests: **3 failed** (the race, the version bump and the metadata refresh). A test that still passes when the feature is removed tests nothing. This one doesn't.

## Exercise
1. Our upsert always rewrites the metadata columns, even when nothing changed. That creates a new row version (MVCC) and dead tuples for VACUUM. Add a `WHERE` clause to `DO UPDATE` so it only updates when something differs (hint: `ON CONFLICT ... DO UPDATE SET ... WHERE tracks.title IS DISTINCT FROM excluded.title OR ...`). What does `RETURNING` give back when the `WHERE` is false?
2. Why can't `ON CONFLICT` use the trigram GIN index as its arbiter?

## Connects to
- [[Idempotency]]
- [[Relational Modelling]]
- [[Indexes and Query Plans]]
- [[Transaction Design]]
- [[SQLAlchemy ORM]]
- [[Ingestion Pipelines and Failure Handling]]
