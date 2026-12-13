---
tags: [concept, track/backend]
track: backend
task: 3
status: written
---
# Idempotency

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Tasks 2–3, built into the Task 6 ingestion pipeline
> 📒 Learned in: [[Task 03 - iTunes client]]

**Idempotent operation**: doing it once or many times leaves the system in the same state.
`x = 5` is idempotent; `x += 1` is not.

## Why distributed systems need it
Networks lose *responses*, not just requests. When a call times out you **can't know** whether the server acted. The only safe way to retry is if repeating has no extra effect.

## Where it shows up in this project
| Layer | Mechanism | Note |
|---|---|---|
| HTTP | only GETs are auto-retried | [[HTTP and REST]], [[Rate Limiting]] |
| Database | `UNIQUE(itunes_track_id)` + `INSERT … ON CONFLICT DO UPDATE … RETURNING id` (Task 6) | [[Upserts and ON CONFLICT]], [[Relational Modelling]] |
| Pipeline | "already has features at `FEATURE_VERSION`?" → skip before any download (Task 6) | [[Ingestion Pipelines and Failure Handling]] |
| Downloads | `open(path, "wb")` truncates, so a retried download starts clean, never half-old/half-new | `client._stream_to` |
| Worker (Task 7) | a crashed run can simply re-run: finished tracks are skipped (counted in `ingest_runs.tracks_skipped`) | [[Background Jobs and Schedulers]] |

## Anti-pattern: check-then-act
```python
if not exists(track_id):   # two workers both see "missing"…
    insert(track_id)       # …and both insert → duplicate
```
Let the database decide atomically (unique constraint), or use an idempotency key.

Task 6 uses **both** layers on purpose. The check ("already stored?") is an *optimisation*: it avoids an expensive download. The upsert is the *guarantee*: it makes the write correct even when the check's answer is out of date, because another worker stored the same song in the meantime. A check alone is a race; an upsert alone does wasted work. Together they're cheap **and** correct (see [[Transaction Design]] §3).

## Exercise
Our upload endpoint (`POST /api/analyze`) isn't idempotent, but it doesn't change the catalog. Is retrying it on the client harmful? What would change if uploads were stored?

## Connects to
- [[HTTP and REST]]
- [[Relational Modelling]]
- [[Rate Limiting]]
- [[Background Jobs and Schedulers]]
- [[Indexes and Query Plans]]
- [[Upserts and ON CONFLICT]]
- [[Transaction Design]]
- [[Ingestion Pipelines and Failure Handling]]
