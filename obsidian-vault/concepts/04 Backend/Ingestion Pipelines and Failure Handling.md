---
tags: [concept, track/backend]
track: backend
task: 6
status: written
---
# Ingestion Pipelines and Failure Handling

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 6 (`backend/app/ingest/pipeline.py`); driven by the worker in Task 7 and the API in Task 9
> 📒 Learned in: [[Task 06 - Ingestion pipeline]]

## What the pipeline does
```
ItunesTrack ─► already stored at FEATURE_VERSION? ── yes ─► SKIPPED   (no download, no quota)
                    │ no
                    ▼
            download_preview()  ──►  temp file  ──►  analyze_file()  ──►  file deleted (finally)
                    │
                    ▼
            validate: 6 groups, exact sizes, all finite
                    │
                    ▼
            ONE transaction: upsert track + upsert features ─► ADDED / REEXTRACTED
```
Two entry points share it:
- `ingest_track(track)` is the **worker** path (Task 7). The metadata is already known from RSS + lookup.
- `ingest_by_id(id)` is the **on-demand** path (Task 9). It checks the database *before* spending an iTunes API call, then looks the track up. `NOT_FOUND` becomes the UI's "Error".

## The five guarantees (and the test for each)
| Guarantee | How | Test |
|---|---|---|
| **No audio kept** | `with download_preview(url) as path:` deletes in `finally` | `test_audio_is_deleted_even_when_analysis_fails` (real download + ffmpeg) |
| **Idempotent** | version check first; both writes are upserts | `test_ingesting_again_is_skipped_without_downloading` |
| **Atomic** | track + features in one transaction | `test_a_failure_while_storing_leaves_no_half_written_track` |
| **Race-safe** | `ON CONFLICT` instead of check-then-act | `test_racing_workers_do_not_duplicate_or_crash` |
| **Failure-isolated** | expected errors fail one track; the batch continues | `test_batch_continues_past_failures_and_logs_the_run` |

## Expected failures vs bugs
The most important design decision in the file is a single tuple:

```python
EXPECTED_FAILURES = (ItunesError, AudioError, FeatureValidationError)
```

| Kind | Examples | What we do |
|---|---|---|
| **Expected, per item** | preview 404, corrupt AAC, 2-second clip, NaN in a vector | return `FAILED` with the error text, log a warning, **continue** |
| **Unexpected** | database down, `TypeError`, a bug in the extractor | mark the run `failed`, **re-raise**, stop |

Why not `except Exception: continue`? Because a bug would then "fail" all 300 tracks quietly, and the run would report `succeeded` with 300 failures. Crashing loudly on the unknown is what makes the system **debuggable**. The external world (Apple, the audio files) is unreliable, so we expect its failures and plan for them. Our own code being wrong is not something to tolerate silently.

## Skip before work
The cheapest work is work you don't do. The version check is one indexed `SELECT` (milliseconds); the work it avoids is an API call, a download and about 1 s of CPU. This is also what makes **re-running a crashed cron job** cheap: everything already finished is skipped. And when the extractor changes (`FEATURE_VERSION` bump), the same check makes every track "unfinished" again, so a crawl naturally re-extracts the catalog.

## Validate at the boundary
The `vector` columns have no fixed size ([[pgvector]], a Task 2 choice), so the database would happily store a 3-D "CLAP embedding". `validate_features` checks the version, the exact group set, each group's shape and finiteness **before** writing. One NaN in the catalog would poison every cosine similarity computed against it in Task 8 ([[Cosine Similarity]]).

## Observability: the run log
Each batch writes one `ingest_runs` row, so you can answer questions without reading logs:

```sql
SELECT trigger, status, tracks_added, tracks_skipped, tracks_failed, finished_at - started_at
FROM ingest_runs ORDER BY id DESC LIMIT 5;
```

Each track also logs a structured `ingest_track` event with outcome and seconds ([[Structured Logging]]). Together they give the aggregate view and the per-item detail.

## Dependency injection for testability
The `Ingestor` doesn't import `ItunesClient` or the CLAP model directly. It receives:
- a `PreviewSource` (a `Protocol`: anything with `lookup_one` and `download_preview`);
- an `Analyzer` (any `Path → AudioFeatures` function);
- a `sessionmaker`.

The 16 pipeline tests therefore run in about 1 s with fakes. The end-to-end tests swap in the *real* client (HTTP mocked by respx) and the *real* ffmpeg + librosa, faking only CLAP. A slow live test runs everything for real. Same code, three levels of realism ([[Testing with Mocks]]).

## The third kind: "the world is down" (added in Task 7)
The two-row table above missed a case, and the first real seed found it. For about 2.5 minutes this PC lost DNS. Each download failed **instantly** (`getaddrinfo failed`), used up its 4 retries in under a second, and was recorded as *that track's* fault, with a 1-day backoff. The run churned through 230 tracks in the outage and reported `succeeded`.

| Kind | Examples | What we do now |
|---|---|---|
| **The track is bad** | 404, too-short preview, corrupt AAC, NaN | `FAILED` + `failed_ingests` backoff (1, 2, 4 … 30 days) |
| **iTunes is unreachable** | DNS, connection refused or reset, timeout, 429/5xx after all retries → `ItunesUnavailableError` | `FAILED`, **no backoff** (still a candidate next run) |
| **…for 5 tracks in a row** | an outage | **circuit breaker** trips: run marked `failed`, exit code ≠ 0 (a red Actions run) |
| **No genre chart readable at all** | an outage at crawl start | raise instead of "nothing to do" |
| **Our bug** | `TypeError`, DB down | run `failed`, re-raised |

The classification rule needs no list of error codes: **the client retries only transient conditions, so running out of retries means "unreachable", not "bad request"**. A permanent error (404) is never retried, so it stays a plain `ItunesError`.

**Circuit breaker** (the pattern's name, from electrical fuses): when a dependency is clearly down, stop calling it. Hammering a dead service wastes time, pollutes your data with false failures and can slow the service's recovery. Ours counts consecutive "unavailable" results on the main thread; any success resets the count, so scattered network blips (4 in a row, then a success) never trip it.

## Exercise
1. Why is "5 *consecutive* unavailable results" a better trip condition than "more than 5 % of the run failed"? Think about a run of 300 where the network dies at track 290.
2. `AudioTooShortError` is "expected", but `RuntimeError` aborts the run. Where would you put a `MemoryError` (an out-of-memory error while analysing one huge file), and why?
3. The pipeline downloads one preview at a time. Task 7 wants parallel downloads. Which parts of `Ingestor` are already thread-safe, and which shared object must be checked? (Hint: the `sessionmaker` makes a new session per call; does `ClapEmbedder`'s lock cover inference too?)

## Connects to
- [[Idempotency]]
- [[Upserts and ON CONFLICT]]
- [[Transaction Design]]
- [[Safe Downloads and SSRF]]
- [[Structured Logging]]
- [[Testing with Mocks]]
- [[Background Jobs and Schedulers]]
- [[CLAP]]
