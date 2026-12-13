---
tags: [concept, track/database]
track: database
task: 2
status: written
---
# Alembic Migrations

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 2 (`backend/migrations/`, `backend/alembic.ini`)
> 📒 Learned in: [[Task 02 - Database schema]]

## The problem
Your code changes over time, and so must the database schema. But production has **data** in it: you can't drop and recreate tables. You need *repeatable, ordered, reviewable* schema changes.

## The idea: version control for the schema
Each change is a Python file with `upgrade()` and `downgrade()`:
```
0001_initial_schema  ──►  0002_...  ──►  0003_...      (each points to its parent: down_revision)
```
The database stores its current version in the table `alembic_version`. `alembic upgrade head` applies whatever's missing, **identically** on your laptop, in CI and on Supabase.

## Commands
```bash
uv run alembic upgrade head        # apply all pending migrations
uv run alembic downgrade -1        # undo the last one
uv run alembic current             # which version is this DB at?
uv run alembic history             # list migrations
uv run alembic check               # do models and DB differ? (CI runs this)
uv run alembic revision --autogenerate -m "add x"   # draft a migration from model changes
uv run alembic upgrade head --sql  # print the SQL without running it (review / DBA)
```

## Our setup
- **No URL in `alembic.ini`.** `migrations/env.py` reads `MUSICREC_DATABASE_URL` through our `Settings`, so there are no secrets in files and one source of truth ([[Configuration and Secrets]]).
- **Tests pass their own URL** via `config.attributes["database_url"]` and migrate a separate `musicrec_test` database.
- **0001 is hand-written.** Autogenerate doesn't emit `CREATE EXTENSION` or operator-class indexes, and reading a migration line by line is how you catch mistakes.

## Two bugs we hit (and what they teach)
1. **Doubled constraint names** (`ck_track_features_ck_track_features_version_positive`). Alembic applies the model's *naming convention* to names inside migrations too. I passed full names, so the prefix was added twice. Fix: `op.f("full_name")` marks a name as final. *Lesson: always inspect what a migration actually created* (`\d table` in psql).
2. **Expression indexes can't be auto-compared.** The DB reports `lower(title || ' ' || artist) gin_trgm_ops` as text, and the model holds a SQL expression, so Alembic sees "remove + add". Fix: exclude hand-managed indexes via `include_object` (`app/db/base.py`) and test them explicitly instead.

## Drift detection
"Drift" = the models say one thing, the database another. It's guarded twice:
- `tests/test_db_schema.py::test_migrations_match_orm_models` runs Alembic's diff and asserts it's empty.
- CI runs `alembic upgrade head && alembic check`.

## Rules of thumb (senior habits)
- Never edit a migration that has already run in production. Write a new one.
- Every `upgrade()` gets a working `downgrade()`. Our test fixture runs `downgrade base` then `upgrade head`, so both directions are exercised on every test run.
- Destructive changes (dropping or renaming columns) happen in steps: add the new column → backfill → switch the code → drop the old column later.
- Large tables: `CREATE INDEX CONCURRENTLY` avoids locking writes (not needed at our size).

## Exercise
Add a nullable column `explicit: bool | None` to `Track`, run `uv run alembic revision --autogenerate -m "add explicit flag"`, and read the generated file. Then `upgrade`, `downgrade`, delete the file. (Don't commit it.)

## Connects to
- [[Relational Modelling]]
- [[SQLAlchemy ORM]]
- [[Indexes and Query Plans]]
- [[CI with GitHub Actions]]
- [[Configuration and Secrets]]
