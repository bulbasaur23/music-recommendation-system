---
tags: [task]
task: 7
status: planned
---
# Task 07 · Worker and cron

> [[Task Log]] · ← [[Task 06 - Ingestion pipeline]] · next → [[Task 08 - Similarity engine]]

## Goal
A `python -m app.worker crawl` CLI and a GitHub Actions cron that grows the catalog (seed ~300 tracks locally).

## Inputs from earlier tasks (already known)
- Parallel preview downloads; API calls stay behind the shared token bucket ([[Task 03 - iTunes client]]: 2.5–10 s per download).
- A policy for tracks that always fail ([[Task 06 - Ingestion pipeline]]).
- Detect stale `running` rows in `ingest_runs`.
- Cache the Hugging Face model directory in Actions ([[Task 05 - CLAP embeddings and zero-shot genre]]: 614 MB, ~7 min to download).

## What was built
_Filled in when the task lands._

## Concepts
- [[Background Jobs and Schedulers]] (📌 planned note, written when this task lands)

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|

## Verification
_Filled in when the task lands._

## Connects to
- [[Task Log]]
- [[Background Jobs and Schedulers]]
