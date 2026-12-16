---
tags: [spec]
task: 8c
status: approved
---
# Task 8c design: CLAP vectors at half precision

**Approved by the user 2026-12-16** ("do 8c now, then build task 9 natively"). Proposed in a side chat, which measured the effect on the dev catalog; relayed and checked here.

## Intent
Store `track_features.clap` as pgvector `halfvec` (16-bit floats) instead of `vector` (32-bit). CLAP is 2,048 of each song's 2,643 vector bytes, so this saves ~1 KB per song (~17% of the database): the 50k cap needs ~290 MB instead of ~350 MB of Supabase's 500 MB.

## Goals / non-goals / anti-goals
- Goal: smaller storage with recommendations that are, for practical purposes, unchanged.
- Non-goal: faster queries or less API RAM. `load_catalog` already builds float32 numpy matrices; that stays.
- Non-goal: the other five groups. timbre has values below float16's normal range (5.6e-6) and above 7,000 (step size 4 there); genre has values down to 4.4e-7. They stay 32-bit.
- Anti-goal: lossless compression. Measured 4–7% saving per row; pgvector columns are `STORAGE EXTERNAL` and never compressed by Postgres anyway.

## Approaches
| | Trade-off |
|---|---|
| **In-place type change in a new migration (chosen)** | One statement; rewrites the table (needs free space ≈ table size, ACCESS EXCLUSIVE lock), trivial at today's 11 MB and impossible to forget later |
| Parallel `clap_half` column, switch reads, drop the old one | Safe on a big live table; three migrations and a dual-write period for no benefit at this size |
| Wait until the catalog is ~60% of the budget | The side chat's original timing; the rewrite then costs real free space and a lock while crawls run |

## Decisions
- `ALTER TABLE track_features ALTER COLUMN clap TYPE halfvec USING clap::halfvec`; downgrade casts back to `vector`. No fixed dimension, like the existing `vector` columns (sizes are checked by `validate_features`).
- Model: `TrackFeatures.clap` = `pgvector.sqlalchemy.HALFVEC()`.
- **No loader change needed (checked):** I first expected `load_catalog` to crash, because `np.asarray(…, float32)` raises `TypeError` on a hand-made `HalfVector`. But the `HALFVEC` column type turns values into a plain `list[float]` on the way out (`HalfVector._from_db`), and numpy reads lists fine. A test pins that the catalog matrix is still float32 and carries the float16-rounded values.
- No `FEATURE_VERSION` bump: the feature maths and the CLAP model don't change, only storage precision.
- Stats recomputed explicitly afterwards (`python -m app.worker stats`): `stats_are_stale` won't notice (same song count, no new rows).
- Production (Supabase, Task 11) starts from an empty database, so it gets `halfvec` from migrations with nothing to convert.

## Pass mark (written before switching)
Over every catalog song × all 63 on/off combinations of the six groups:
- mean top-10 overlap **≥ 9.9 / 10** between the 32-bit snapshot and the real 16-bit database, and
- identical top-10 order **more often** than when one song is removed from the catalog (the side chat measured 86.2% for that baseline).

Side chat's simulation on 342 songs (21,546 searches): overlap 9.992/10, identical order 95.7% (all six groups: 9.997, 97.1%; worst, dynamics alone: 9.97, 88%), largest score change 0.0015. Re-run the check when the catalog is near its real size: more songs mean more near-ties and more order swaps.

## Verification
- `backend/scripts/precision_check.py`: `simulate` (32-bit vs simulated 16-bit), `snapshot` (save 32-bit top-10s), `compare` (database vs snapshot against the pass mark).
- `pg_total_relation_size('track_features')` before and after.
- Tests: the column is `halfvec`; `load_catalog` reads a halfvec row as float32; full suite, `alembic upgrade head && alembic check`, ruff.
