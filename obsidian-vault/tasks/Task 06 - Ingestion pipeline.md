---
tags: [task]
task: 6
status: done
date: 2026-12-13
commits: [f942ec2]
tests: 133 passed + 10 slow
---
# Task 06 · Ingestion pipeline

> [[Task Log]] · ← [[Task 05 - CLAP embeddings and zero-shot genre]] · next → [[Task 07 - Worker and cron]]

## Goal
One code path that turns an iTunes track into a stored feature row and deletes the audio. It must be **idempotent**, **atomic**, **race-safe**, and **isolate failures** to the track that caused them.

## What was built
```
ItunesTrack ─► features at FEATURE_VERSION already stored? ── yes ─► SKIPPED
                 │ no
                 ▼
         download_preview ─► temp file ─► analyze_file ─► file deleted (finally)
                 ▼
         validate_features (6 groups, exact sizes, finite)
                 ▼
         ONE transaction: upsert track + upsert features ─► ADDED / REEXTRACTED
```
| File | Role |
|---|---|
| `app/ingest/pipeline.py` | `Ingestor` (`ingest_track`, `ingest_by_id`, `ingest_many`), `Outcome`, `validate_features`, `make_analyzer`, `EXPECTED_FAILURES` |
| `tests/conftest.py` | `db_session_factory`: a sessionmaker joined to the rolled-back test transaction |
| `tests/test_ingest_pipeline.py` | 16 tests with fakes against the real test DB |
| `tests/test_ingest_e2e.py` | real `download_preview` (HTTP mocked) + real ffmpeg/librosa; proves the file is deleted |
| `tests/test_ingest_live.py` | slow: the whole real chain |

## Concepts
- [[Upserts and ON CONFLICT]]: the arbiter index, `excluded`, DO NOTHING vs DO UPDATE + RETURNING, the `xmax = 0` trick.
- [[Transaction Design]]: one fact per transaction, short transactions, isolation levels, races, deadlocks, savepoints.
- [[Ingestion Pipelines and Failure Handling]]: skip-before-work, expected failures vs bugs, validate at the boundary, run logs.
- Builds on [[Idempotency]], [[Safe Downloads and SSRF]], [[Relational Modelling]].

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| Check "already stored at this version?" **and** upsert | only the check · only the upsert | the check is an optimisation (no download, no quota); the upsert is the guarantee (correct even when the check is stale). Alone, one races and the other wastes work |
| `ON CONFLICT … DO UPDATE … RETURNING id` | `DO NOTHING` | `DO NOTHING` returns **no row** on conflict, so we'd have no id for the features row; DO UPDATE also refreshes Apple's changing metadata |
| Keep `source` / `created_at` out of the `SET` | overwrite everything | first writer wins: an on-demand track stays "on_demand" |
| `RETURNING (xmax = 0)` to tell inserted from updated | a second query | one round trip; an MVCC implementation detail, so a test pins it down |
| Track + features in **one transaction** | two commits | the catalog can never hold a track without features (invisible to kNN, never retried) |
| No connection held during download + analysis | one transaction around everything | pool (5+5) and Supabase limits; locks; MVCC bloat |
| `EXPECTED_FAILURES = (ItunesError, AudioError, FeatureValidationError)` fail one track; anything else aborts the run (`failed` + error) and re-raises | `except Exception: continue` | a bug would otherwise "fail" every track while the run reports success |
| `validate_features` before writing | trust the analyser | `vector` columns are dimensionless; one NaN poisons kNN |
| Run row committed at start, counters at the end | counters only at the end | a run in progress is visible; a killed run stays `running` (detectable) |
| Inject `PreviewSource` (Protocol), `Analyzer` (callable), `sessionmaker` | import concrete classes | the same code runs with fakes, end to end, and live |

## Errors and problems faced
The code passed its tests on the first run. That is a reason to be *more* suspicious, not less:

| # | Symptom / risk | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | Do the upsert tests actually test the upsert? | tests that pass on the first run may pass for the wrong reason (compare [[Task 02 - Database schema]], error #2) | **mutation check:** removed the `ON CONFLICT` clause → 3 tests failed (race, version bump, metadata refresh); restored | delete the line a test is about; if it still passes, it tests nothing |
| 2 | First live ingest took 14.1 s | CLAP load + numba warm-up in a fresh process, plus the CDN download | documented; steady state ≈ download + ~0.9 s | separate cold-start cost from per-item cost |
| 3 | Open issue: a track that always fails (e.g. preview < 3 s) is retried on every crawl | no memory of failures | deferred to Task 7: a policy such as a `failed_ingests` table with retry-after | write down known gaps with the task that will own them |
| 4 | (docs tooling) a vault script crashed on `print("✅")` | Windows console encoding cp1252 | the file write had already happened; verified with grep | Windows consoles aren't UTF-8 by default |

## Verification
- 133 tests pass (16 pipeline + 2 e2e new); ruff clean; `alembic check` clean.
- E2E: the temp path existed during analysis and is **gone afterwards**, on both the success and the failure path.
- Live: Metallica "Master of Puppets" stored as Metal 0.62, E minor, 143.6 BPM; re-ingest **SKIPPED** with no lookup or download; 0 temp files left.

## Hand-offs to later tasks
- [[Task 07 - Worker and cron]]: parallel downloads; the always-failing-track policy; detecting stale `running` runs.
- [[Task 09 - API endpoints]]: `ingest_by_id` → `NOT_FOUND` = the UI's "Error".

## Connects to
- [[Task Log]]
- [[Upserts and ON CONFLICT]]
- [[Transaction Design]]
- [[Ingestion Pipelines and Failure Handling]]
- [[Idempotency]]
- [[Safe Downloads and SSRF]]
