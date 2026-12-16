---
tags: [task]
task: 9
status: planned
---
# Task 09 · API endpoints

> [[Task Log]] · ← [[Task 08c - Half-precision CLAP storage]] · next → [[Task 10 - Frontend]]

## Goal
Search, ingest, recommendations and upload analysis, including the "Error" path.

## Inputs from earlier tasks (already known)
- `ingest_by_id` → `NOT_FOUND` becomes the UI's "Error" ([[Task 06 - Ingestion pipeline]]).
- Warm up librosa/numba and CLAP at startup ([[Task 04 - librosa feature extraction]], [[Task 05 - CLAP embeddings and zero-shot genre]]).
- CPU-heavy endpoints are plain `def` (thread pool), never `async def`.

## What was built
_Filled in when the task lands._

## Concepts
- [[FastAPI Internals]] (✅ written in Task 01; deepened here: thread pool, uploads, error mapping)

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
- [[FastAPI Internals]]
