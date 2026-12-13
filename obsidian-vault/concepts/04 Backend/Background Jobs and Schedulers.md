---
tags: [concept, track/backend]
track: backend
task: 7
status: planned
---
# Background Jobs and Schedulers

> Track 4: Backend engineering · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 7**
> 📌 Planned for: [[Task 07 - Worker and cron]]

## In one paragraph
Work that shouldn't run inside a web request (slow, periodic, retryable) goes to a **background job**. A **scheduler** (cron) triggers it: `0 */6 * * *` = every 6 hours. Our worker is a CLI (`python -m app.worker crawl`) run by a **GitHub Actions cron workflow**, because the free HF Space sleeps and can't run reliable timers. Jobs must be **idempotent** and log every run (`ingest_runs`).

## Why it matters in this project
The catalog crawler: RSS → lookup → parallel downloads → features → DB → delete audio.

## Exercise
_Added when this note is written in depth in [[Task 07 - Worker and cron]]._

## Connects to
- [[Idempotency]]
- [[Rate Limiting]]
- [[CI with GitHub Actions]]
- [[Structured Logging]]
- [[Safe Downloads and SSRF]]
- [[Ingestion Pipelines and Failure Handling]]
