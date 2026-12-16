---
tags: [task]
task: 8c
status: done
date: 2026-12-16
tests: 396 passed + 11 slow
---
# Task 08c · Half-precision CLAP storage

> [[Task Log]] · ← [[Task 08b - Catalog growth and retention]] · next → [[Task 09 - API endpoints]]
> Design: `specs/2026-12-16-task-8c-halfvec-clap-design.md` · proposed in a side chat that measured the effect; relayed to this session and approved by the user ("do 8c now, then build task 9 natively")

## Goal
Make each song smaller in the database without changing recommendations, so the 50,000-song cap fits more comfortably in Supabase's free 500 MB.

## What was built
- **Migration 0005** (`0005_clap_halfvec.py`): `track_features.clap` changes type from `vector` to `halfvec` in place (`USING clap::halfvec`); the downgrade casts back.
- **Model:** `TrackFeatures.clap` is `pgvector.sqlalchemy.HALFVEC()`. The other five groups stay `VECTOR()` (float32).
- **`backend/scripts/precision_check.py`:** `simulate` (32-bit vs simulated 16-bit CLAP), `snapshot` (save every song's top-10 for all 63 switch combinations), `compare` (database vs snapshot, against the pass mark; exit code 1 on fail).
- **Tests:** the column types (`clap` = `halfvec`, the rest `vector`); `load_catalog` reads half-precision CLAP into a float32 matrix carrying float16's rounding; the ingest test now expects CLAP back as exactly float16's rounding of what was analysed.
- **Dev database converted** and its stats recomputed (342 songs).

## Concepts
- [[Floating-Point Precision]] (new): float16 vs float32, rounding error and spacing, why cosine similarity barely notices.
- [[pgvector]] (deepened): `halfvec`.

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| Only CLAP goes 16-bit | all six groups | CLAP is 2,048 of 2,643 vector bytes (~80% of the possible saving). timbre (up to 7,924; down to 5.6e-6) and genre (down to 4.4e-7) fall outside float16's comfortable range |
| In-place `ALTER COLUMN … TYPE` in one migration | parallel column + dual writes + drop; waiting until ~60% of the budget | the table is 1.6 MB now, so the rewrite and its lock are instant; later it would need free space ≈ the table and a lock while crawls run. Production starts empty, so it never converts anything |
| No fixed dimension (`halfvec`, not `halfvec(512)`) | `halfvec(512)` | matches the existing dimension-free `vector` columns; sizes are checked by `validate_features`; the schema tests store 3-dimensional vectors |
| No `FEATURE_VERSION` bump | bump and re-extract | the feature maths and CLAP model don't change, only storage precision; a bump would force re-analysing every song for nothing |
| Recompute stats by hand after converting | rely on `stats_are_stale` | it can't see this change (same count, no new rows) |
| Pass mark written down before switching: mean top-10 overlap ≥ 9.9/10 and same order more often than the one-song-removed baseline | "looks fine" | a bar set after seeing the result proves nothing |
| No lossless compression | zlib / lzma / byte-shuffle per row | measured 4–7% saving; pgvector columns are `STORAGE EXTERNAL`, never compressed by Postgres |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | I warned the user that `load_catalog` would crash with `TypeError` after the switch | I tested `np.asarray` on a hand-made `pgvector.HalfVector`; the `HALFVEC` column type actually returns a plain `list[float]` (`HalfVector._from_db`), which numpy reads fine | no loader change; the loader test pins the real behaviour; the design doc and the user were corrected | test the value the real code path returns, not a look-alike built by hand |
| 2 | `test_new_track_is_added_with_all_six_feature_groups` failed: 508 of 512 CLAP values off by ~1e-4 | the test expected every stored group back within `rtol=1e-6`; CLAP is now float16 (relative precision 4.9e-4) | CLAP is compared with `astype(np.float16)` exactly (Postgres rounds the same way); the other groups keep `rtol=1e-6` | a deliberate precision change must show up as changed test expectations, stated exactly, not as a looser tolerance everywhere |
| 3 | `ruff` E501 in the new script | one long dict line | split the line | |

## Verification
- **Before:** CLAP 2,052 B/row, all six vectors 2,643 B/row; `track_features` 1,622,016 B; database 11,901,975 B.
- **After:** CLAP 1,028 B/row, all six 1,619 B/row (**−1,024 B per song**, ~17% of a song's ~6 KB); `track_features` 974,848 B (this drop also includes space freed by the earlier old-genre cleanup, which the table rewrite reclaimed; the per-row numbers are the clean measure); database 11,279,383 B (mostly Postgres's fixed overhead at this size).
- **Rankings, simulated before** (CLAP only at float16): 21,546 searches (342 songs × 63 switch combinations), mean top-10 overlap 10.000/10, same order 99.8% (worst: timbre+harmony+clap, 9.994 and 98.8%). One-song-removed baseline: 86.2%. **PASS.**
- **Rankings, real database after** vs the 32-bit snapshot: identical figures. **PASS.**
- Migration round trip on the test DB (downgrade → `vector`, upgrade → `halfvec`); `alembic check` clean on the dev and test DBs.
- 396 tests passed, 11 slow passed; ruff clean.

## Hand-offs
- Re-run `scripts/precision_check.py simulate` when the catalog nears its real size (more near-ties → more order swaps).
- Task 9's plan now uses migration **0006** for `preview_missing_at`.

## Connects to
- [[Task Log]]
- [[Floating-Point Precision]]
- [[pgvector]]
- [[Task 08b - Catalog growth and retention]]
