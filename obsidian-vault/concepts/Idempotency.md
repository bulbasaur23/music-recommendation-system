---
tags: [concept, track/backend]
track: backend
task: 3
status: written
---
# Idempotency

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Tasks 2–3, central to Task 6

**Idempotent operation**: doing it once or many times leaves the system in the same state.
`x = 5` is idempotent; `x += 1` is not.

## Why distributed systems need it
Networks lose *responses*, not just requests. When a call times out you **can't know** whether the server acted. The only safe way to retry is if repeating has no extra effect.

## Where it shows up in this project
| Layer | Mechanism | Note |
|---|---|---|
| HTTP | only GETs are auto-retried | [[HTTP and REST]], [[Rate Limiting]] |
| Database | `UNIQUE(itunes_track_id)` + `INSERT … ON CONFLICT DO NOTHING` | [[Relational Modelling]] |
| Downloads | `open(path, "wb")` truncates, so a retried download starts clean, never half-old/half-new | `client._stream_to` |
| Worker (Task 7) | a crashed run can simply re-run: existing tracks are skipped | `ingest_runs.tracks_skipped` |

## Anti-pattern: check-then-act
```python
if not exists(track_id):   # two workers both see "missing"…
    insert(track_id)       # …and both insert → duplicate
```
Let the database decide atomically (unique constraint), or use an idempotency key.

## Connects to
- [[HTTP and REST]]
- [[Relational Modelling]]
- [[Rate Limiting]]
- [[Background Jobs and Schedulers]]
- [[Indexes and Query Plans]]

## Exercise
Our upload endpoint (`POST /api/analyze`) isn't idempotent, but it doesn't change the catalog. Is retrying it on the client harmful? What would change if uploads were stored?
