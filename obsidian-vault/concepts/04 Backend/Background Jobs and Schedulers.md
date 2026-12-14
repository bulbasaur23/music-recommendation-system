---
tags: [concept, track/backend]
track: backend
task: 7
status: written
---
# Background Jobs and Schedulers

> Track 4: Backend engineering · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 7 (`app/worker/`, `.github/workflows/crawl.yml`)
> 📒 Learned in: [[Task 07 - Worker and cron]]

## Intuition
A web request has a person waiting, so it must finish in seconds. Some work has **nobody waiting** and takes minutes: growing the catalog by 300 songs. That work goes to a **background job**, and a **scheduler** decides when it runs. Same codebase, different entry point:

| | Web app (Task 9) | Worker (Task 7) |
|---|---|---|
| Started by | an HTTP request | a schedule, or a person |
| Time budget | seconds | up to 60 min |
| On failure | an error response, now | logged, retried next run |
| Entry point | `uvicorn app.main:app` | `python -m app.worker crawl` |
| Shared core | `Ingestor` ([[Ingestion Pipelines and Failure Handling]]) | `Ingestor` |

## Cron syntax
```
┌ minute (0-59)  ┌ hour (0-23)  ┌ day of month  ┌ month  ┌ day of week
17               */6            *               *        *        → 00:17, 06:17, 12:17, 18:17 UTC
```
Why :17 and not :00? GitHub's scheduler is busiest at the top of the hour and may delay or drop runs then. An odd minute is a small courtesy that also gets you a more punctual start.

## Our scheduler: GitHub Actions
Each run gets a **fresh, throwaway Linux machine**: checkout → install → crawl → machine deleted. Consequences:
- **Nothing on its disk survives.** State lives in Postgres. Big *reusable* files (the 614 MB CLAP model, the uv package cache) go in `actions/cache`. The cache key is the model's pinned revision, so changing models starts a fresh cache automatically.
- **Offline on a cache hit:** `HF_HUB_OFFLINE=1` means no Hub calls at all, so no rate limits and no surprise downloads (see the Task 5 story in [[CLAP]]).
- **`concurrency: catalog-crawl`** queues a new run behind a running one instead of overlapping it.
- **Gated:** `if: vars.CRAWL_ENABLED == 'true'`. Until Task 11 provides a production database the job is skipped, not failing every 6 h.
- **Free:** public repositories get standard runners at no cost. (Private repos have a monthly minutes quota; 4 runs a day would eat most of it.)
- **Caveat:** GitHub disables scheduled workflows in public repos after about 60 days without repository activity. Re-enabling is one click.

## What makes a job safe to run unattended
| Property | How the crawl gets it |
|---|---|
| **Idempotent / resumable** | finished songs are excluded up front; writes are upserts ([[Idempotency]]) |
| **Mutually exclusive** | Postgres advisory lock + Actions concurrency group ([[Advisory Locks]]) |
| **Bounded** | `--limit`, `timeout-minutes: 60`, a 10 MB download cap |
| **Observable** | one `ingest_runs` row per run, JSON logs, a Job summary on the run page ([[Structured Logging]]) |
| **Self-healing** | runs left `running` by a dead process are closed as `failed: stale` by the next run; temp previews it left behind are deleted by the next run's sweep (`finally` never runs on a kill) |
| **Polite to dependencies** | the token bucket for Apple's API ([[Rate Limiting]]); failures back off 1, 2, 4 … 30 days |
| **Fails loudly on outages** | 5 "iTunes unreachable" results in a row trip a circuit breaker; the run goes red instead of "succeeding" with hundreds of false failures ([[Ingestion Pipelines and Failure Handling]]) |
| **Efficient** | parallel downloads, serialised analysis ([[Threads, the GIL and Parallel IO]]) |

## Retrying failures: exponential backoff, again
The same idea as HTTP retries in Task 3, but over **days** instead of seconds, and stored in the database instead of in memory:

$$ \text{next\_retry} = \text{now} + \min(30\text{ d},\; 1\text{ d} \cdot 2^{\,\text{attempts}-1}) $$

A track whose preview is always too short costs one attempt on day 0, then days 1, 3, 7, 15, 31 …, not 4 attempts a day forever. A success deletes its `failed_ingests` row, so the slate is clean.

Backoff is only for failures that are **the track's fault**. A network outage is not. Recording it would bench hundreds of perfectly good songs for a day, as the first real seed showed (230 tracks during a 2.5-minute DNS outage). "Couldn't reach iTunes" therefore leaves no `failed_ingests` row.

## Measured: the first local seed
Three runs; each failure mode the design anticipated actually happened:
- **Run 1** was killed mid-crawl. Its 53 committed tracks survived, and run 2 closed its `running` row as `failed: stale…`.
- **Run 2** hit a 2.5-minute DNS outage. That exposed a missing case, "the network is down" vs "the track is bad", and led to the circuit breaker.
- **Run 3** added 215 tracks with 0 failures before the PC ran low on memory.

Result: 288 tracks, 11–21 per seed genre thanks to the round-robin, a 10 MB database. Details in [[Task 07 - Worker and cron]].

## Exercise
1. A crawl is killed by the 60-minute timeout. Walk through exactly what the *next* run does with: its `ingest_runs` row, the songs it had already stored, and the song it was half-way through.
2. Why is the GitHub `concurrency` group not enough on its own? Name a way two crawls could still overlap.
3. Rewrite the schedule to run at 03:30 UTC every day. How many runs, and songs at `--limit 300`, per month?

## Connects to
- [[Idempotency]]
- [[Rate Limiting]]
- [[CI with GitHub Actions]]
- [[Structured Logging]]
- [[Safe Downloads and SSRF]]
- [[Ingestion Pipelines and Failure Handling]]
- [[Threads, the GIL and Parallel IO]]
- [[Advisory Locks]]
- [[CLAP]]
