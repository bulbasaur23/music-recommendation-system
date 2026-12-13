---
tags: [concept, track/backend]
track: backend
task: 1
status: written
---
# Structured Logging

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 1 (`backend/app/core/logging.py`)
> 📒 Learned in: [[Task 01 - Backend skeleton]]

## Prose logs vs structured logs
```
print("Ingested Blinding Lights in 830ms")                       ← prose: hard to search
{"ts": "...", "level": "INFO", "event": "track_ingested",
 "track_id": 42, "duration_ms": 830}                             ← structured: one JSON object per line
```
On a server you can't attach a debugger to, logs are your only eyes. Structured logs can be **filtered and aggregated** by machines: "all `itunes_retry` events in the last hour", "average `duration_ms` of `track_ingested`".

## How ours works
```python
logger = logging.getLogger(__name__)
logger.info("track_ingested", extra={"track_id": 42, "duration_ms": 830})
```
- The **message is an event name** (snake_case, stable), not a sentence.
- **Context goes in `extra=`**. `JsonFormatter` copies any non-standard `LogRecord` attribute into the JSON.
- `MUSICREC_LOG_JSON=false` gives readable text locally; production uses JSON.
- Stdlib only (~20 lines), no extra dependency.

Real examples already emitted: `app_startup`, `readiness_failed` (Task 2), `itunes_retry` with `attempt`, `delay_s`, `reason` (Task 3).

## Rules
- Never log secrets or whole settings objects ([[Configuration and Secrets]]).
- Log at **boundaries** (requests, external calls, retries), not inside tight loops.
- Levels: DEBUG (dev detail), INFO (normal events), WARNING (recovered problems, e.g. a retry), ERROR (failed operation).

## Exercise
Run the API with `MUSICREC_LOG_JSON=true`, call `/api/ready` with Docker stopped, and find the `readiness_failed` line. Which field tells you *why*?

## Connects to
- [[FastAPI Internals]]: lifespan logs startup/shutdown
- [[Rate Limiting]]: every retry is logged with its delay
- [[Background Jobs and Schedulers]]: worker runs are only observable through logs
- [[Configuration and Secrets]]: log level and format come from settings
