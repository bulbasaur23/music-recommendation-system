---
tags: [task]
task: 7
status: done
date: 2026-12-13
commits: [c2fbf16]
tests: 156 passed + 10 slow
---
# Task 07 · Worker and cron

> [[Task Log]] · ← [[Task 06 - Ingestion pipeline]] · next → [[Task 08 - Similarity engine]]

## Goal
A `python -m app.worker crawl` CLI and a GitHub Actions cron that grow the catalog **unattended**:
- safe to run twice at once;
- safe to kill at any moment;
- polite to Apple;
- loud when something is really wrong.

Then seed a local catalog of about 300 tracks for Task 8.

## Inputs from earlier tasks (already known)
- Downloads take 2.5–10 s and aren't rate-limited; API calls go through the token bucket ([[Task 03 - iTunes client]]).
- Some tracks always fail, and they need a policy ([[Task 06 - Ingestion pipeline]]).
- A killed run stays `running` in `ingest_runs` ([[Task 06 - Ingestion pipeline]]).
- The CLAP model is 614 MB and took ~7 min to download ([[Task 05 - CLAP embeddings and zero-shot genre]]).

## What was built
```
crawl.yml (cron 17 */6 * * *, or manual)          python -m app.worker crawl --limit N
        │  gated: vars.CRAWL_ENABLED == 'true'                       │
        └──────────────► crawl() ◄─────────────────────────────────┘
   1. pg_try_advisory_lock (AUTOCOMMIT connection) ── taken? → "locked out", exit
   2. close stale runs  (running > 2 h → failed: stale…)
   3. read 18 genre Top-Song charts  (a broken chart is skipped; none readable = outage → raise)
   4. exclude: stored at FEATURE_VERSION ∪ failed_ingests still backing off
   5. round-robin across genres → up to --limit candidates
   6. batched lookup → no playable preview → record_failure (backoff)
   7. Ingestor.ingest_many(workers=4)
        ├─ thread pool: downloads overlap (network-bound, GIL released)
        ├─ serialized(analyze): one CLAP/librosa analysis at a time (CPU-bound)
        ├─ track's fault (404, too short…) → failed_ingests: 1, 2, 4 … 30 days
        ├─ iTunes unreachable (retries exhausted) → no backoff; 5 in a row → circuit breaker
        └─ success → upsert track + features, delete failed_ingests row (one transaction)
   8. JSON summary on stdout + a Markdown table in $GITHUB_STEP_SUMMARY
```

| File | Role |
|---|---|
| `app/worker/crawl.py` | `crawl`, `advisory_lock`, `close_stale_runs`, `excluded_ids`, `round_robin`, `CrawlReport`, `ChartSource` |
| `app/worker/__main__.py` | CLI (`--limit --workers --chart-size --genres --trigger --dry-run`), `summarise`, `write_github_summary` |
| `app/ingest/pipeline.py` | + `record_failure` (backoff in one SQL upsert), `serialized`, `ingest_many(workers=)`, `_ingest_parallel`, circuit breaker (`_record`, `max_consecutive_unavailable`) |
| `app/itunes/client.py` | + `ItunesUnavailableError`: raised when retries run out |
| `app/db/models.py` + `migrations/versions/0002_failed_ingests.py` | `failed_ingests` (attempts > 0 CHECK, `next_retry_at`) |
| `app/core/config.py`, `.env.example` | `worker_concurrency`, `crawl_chart_size`, `failure_backoff_days`, `failure_backoff_max_days`, `stale_run_hours` |
| `.github/workflows/crawl.yml` | the scheduled job (off until Task 11) |
| `tests/test_worker_crawl.py` | 20 tests: selection, backoff, outage handling, stale runs, lock, crawl end to end, parallel batches, CLI |
| `tests/ingest_fakes.py`, `tests/conftest.py` | shared fakes; `itunes`/`analyzer`/`ingestor` fixtures |

## Concepts
- [[Background Jobs and Schedulers]]: web app vs worker, cron, ephemeral runners, caches, gating, what makes a job safe unattended.
- [[Threads, the GIL and Parallel IO]]: concurrency vs parallelism, the GIL, max(D/N, A), oversubscription, futures, thread-safety audit.
- [[Advisory Locks]]: a mutex inside Postgres, session vs transaction scope, AUTOCOMMIT, poolers, defence in depth.
- [[Ingestion Pipelines and Failure Handling]] (extended): the third kind of failure, "the world is down", and the circuit breaker.
- Revisited: [[Idempotency]] (resumable crawl), [[Upserts and ON CONFLICT]] (atomic `attempts + 1`), [[Rate Limiting]], [[CI with GitHub Actions]].

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| Worker = a CLI over the **same** `Ingestor` | a separate script; Celery/RQ with a broker | one pipeline, two entry points; a queue needs an always-on broker, and nothing here needs one |
| Scheduler = GitHub Actions cron | HF Space background thread; a cloud cron service; Supabase `pg_cron` | free for public repos; the Space sleeps; `pg_cron` can't run Python, ffmpeg or CLAP |
| Cron `17 */6 * * *` | `0 */6 * * *` | the top of the hour is GitHub's busiest moment (delays, dropped runs) |
| Workflow gated by `vars.CRAWL_ENABLED == 'true'` | leave it on; delete the schedule until Task 11 | no red runs every 6 h before a production DB exists; switching on is one repo variable |
| Inputs via `env:` (`--limit "$CRAWL_LIMIT"`) | `${{ inputs.limit }}` inside `run:` | expression text is pasted into the script before the shell runs: script injection |
| Model cache key = pinned CLAP revision, read via `Settings` | a hard-coded key; `grep -P` on config.py | the cache invalidates exactly when the model changes; one source of truth (and `grep -P` failed on Windows Git Bash) |
| `HF_HUB_OFFLINE=1` only on a cache hit | always offline; never offline | a hit needs no network; a miss must download |
| Round-robin across 18 genre charts | take the first N of one combined list; random sample | rank 1 of every genre before rank 2 of any → the catalog stays balanced at every size; deterministic |
| Exclude stored + backing-off ids **before** selecting | select then skip in the pipeline | `--limit 300` means 300 *new* songs, not 300 checks that mostly skip |
| `failed_ingests` with exponential backoff (1 d · 2ⁿ, max 30 d), computed in SQL | retry every run; give up after N; a `failed` flag on `tracks` | hopeless tracks stop costing quota, but nothing is banned forever; one atomic upsert (no lost update); `tracks` stays clean (only songs with features) |
| A success deletes the failure row **in the same transaction** as the write | a separate cleanup | can't have a stored track that still looks failed |
| Parallel downloads (4 threads), analysis serialised with a lock | all sequential; processes; async httpx | time/track ≈ max(D/N, A); torch already uses all cores, so two analyses at once is oversubscription; processes would each load a 1 GB model |
| `httpx.Client` shared across threads | one client per thread | documented thread-safe (Context7); one connection pool, one token bucket |
| One crawl at a time = `pg_try_advisory_lock` on an AUTOCOMMIT connection + Actions `concurrency` | a lock row; `pg_advisory_xact_lock` | dies with its connection (no stuck locks); no idle transaction held for the whole crawl |
| Stale runs (> 2 h `running`) closed by the next crawl | a separate janitor job; heartbeats | the 60-min job timeout bounds a real run, so 2 h means dead; no extra moving parts |
| **Outage ≠ bad track**: retries exhausted → `ItunesUnavailableError`, no backoff; 5 in a row → circuit breaker fails the run | treat every `ItunesError` alike (the first version); an error-rate threshold | found by the real seed (error 9); "out of retries" = "unreachable" needs no error-code list; *consecutive* reacts fast at any point in a run and ignores scattered blips |
| Zero readable charts → raise | return "nothing to do" | an outage at crawl start would otherwise be a green run |
| Threaded tests on a committing engine (`committing_sessions` + TRUNCATE) | the rolled-back single-connection fixture | threads must never share a connection |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | Worker tests couldn't find the `itunes`/`ingestor` fixtures | fixtures defined in a test module aren't visible to other modules | moved the fakes to `tests/ingest_fakes.py` and the fixtures to `conftest.py` | shared test helpers belong in `conftest.py` or a helper module, not in another test file |
| 2 | `round_robin` test failed: `[1, 2, 4, 5] != [1, 2, 5, 4]` | **my expected value** was wrong: round 2 visits chart B (4) before chart C (5) | corrected the test | work the example by hand, slot by slot, before writing the expected value |
| 3 | ruff E501 on the CLI help text and a test line; SIM117 on nested `with` | lines > 100 chars; two context managers nested | a `choices` variable; a parenthesised multi-`with` | keep `ruff check` in the loop, not only at the end |
| 4 | `grep -P` → "supports only unibyte and UTF-8 locales"; empty cache key | Git Bash on Windows runs grep in a non-UTF-8 locale | read the revision with `python -c "…Settings().clap_model_revision"` | ask the code for a value instead of scraping its source |
| 5 | Validating the workflow YAML: `No module named 'yaml'` | system Python has no PyYAML | ran it with `uv run` (project environment) | always run tooling in the project environment |
| 6 | The Advisory Locks note quoted a made-up lock key | wrote a number from memory instead of computing it | computed `int.from_bytes(b"musicrec") >> 1` = 3943668609443246769 and corrected the note | compute numbers that appear in docs; never recall them |
| 7 | Seed run 1 stopped after 55 tracks; its `ingest_runs` row was stuck `running` with 0 counts | the Claude Code session ended and killed the background process | the next crawl closed it automatically: `failed: stale: still running after 02:00:00`; the 53 stored tracks were intact | the crash-safety design worked live: per-track commits + a stale-run reaper |
| 8 | In seed run 1, many downloads were cut off ("peer closed connection … received 786432 of 1000331 bytes") and 2 tracks failed after 4 attempts | **investigated:** hypothesis "CPU/GIL starvation from analysis slows socket reads" was **rejected** by experiment (40 parallel downloads with CLAP + librosa looping beside them: 0 failures, median 0.23 s, same as idle). The truncations were spread evenly over the whole run, and the same URLs later took 0.2 s. Cause: the network path to Apple's CDN was degraded at the time | none needed for the code: retries saved 53 of 55; under the new rules (error 9) such tracks are not penalised | test a hypothesis with a minimal experiment before "fixing"; "environmental" is a valid conclusion only after the evidence rules out your code |
| 9 | Seed run 2 "succeeded" with **230 of 250 failed** (`[Errno 11001] getaddrinfo failed`), and all 230 were put on a 1-day backoff | DNS on this PC failed for ~2.5 min (18:12:39–18:15:10 UTC). **Design flaw:** every `ItunesError` was treated as the track's fault. DNS fails instantly and the retry backoff is sub-second, so each track used up its retries at once and the run raced through its whole queue in the outage | `ItunesUnavailableError` (retries exhausted → no backoff) + circuit breaker (5 in a row → run `failed`, non-zero exit) + "no readable chart = outage"; tests written first and mutation-checked; the 232 wrongly benched rows deleted from the dev DB | **blame the right party**; fakes only test the failures you imagined, so a real run in a real environment is part of the test plan |
| 10 | Repro script: `ModuleNotFoundError: No module named 'app'` | ran from the scratchpad, outside the project's import path | `PYTHONPATH=backend` | scripts outside the package need the path set explicitly |
| 11 | After the task: **8 `musicrec-*.m4a` files left in `%TEMP%`** (found while checking before a verification crawl) | each hard-killed seed run left its 4 in-flight downloads; timestamps match the kills to the second. `finally` runs on exceptions and Ctrl-C, **not on a process kill** | `sweep_orphaned_previews()` at crawl start deletes our temp previews older than 1 h; tests (unit + crawl-level, temp dir injected) written first | cleanup in `finally` covers errors, not deaths; anything that must never persist needs a sweep by the next run too (same idea as the stale-run reaper) |

## Verification
- **Tests:** 156 passed + 10 slow deselected; ruff clean; `alembic upgrade head` (0001 → 0002) and `alembic check` clean.
- **Mutation checks**, each restored afterwards:
  - removing the backoff doubling → 2 tests fail;
  - removing the analysis lock → the parallel test fails;
  - removing the circuit breaker → the outage test fails (37 instant failures and a "succeeded" run, the real incident in miniature);
  - removing the unavailable classification → 2 tests fail.
- **Parallel test:** 8 tracks with 4 workers: `max_active` downloads = 4 while analysis concurrency = 1, faster than sequential.
- **Dry run against real iTunes:** 18/18 charts, 300 candidates, 47 s (the token bucket paces chart reads at ~3 s each).
- **Workflow:** YAML parses; 8 steps; trigger + `if:` gate + 60-min timeout as designed.
- **Seed:** 288 tracks over 3 runs; see below.

### Seed results
| Run | Candidates | Added | Failed | What happened |
|---|---|---|---|---|
| 1 | 300 | 53 | 2 | network to Apple's CDN degraded (many truncated downloads, retries saved most); process killed when the session ended → closed as **stale** by run 2 |
| 2 | 250 (55 excluded) | 20 | 230 | 2.5-min DNS outage → found the "outage ≠ bad track" flaw (error 9); 232 wrongly benched rows removed after the fix |
| 3 | 230 (73 excluded) | 215 | 0 | 0 retries; stopped at 215/230 by Claude Code because the PC was low on memory (2 GB free of 15.7 GB); left `running` → closed by run 4 |
| 4 (2026-12-14, verification on request) | 20 | 20 | 0 | closed run 3 as stale, **deleted the 8 orphaned previews**, 3 retries, 5.3 s/track on an otherwise idle PC; DB checked directly: 308 tracks = 308 feature rows, all 6 vector sizes correct |

- **Catalog:** 308 tracks after run 4 (288 after the seed), 10 MB database (≈ 35 KB/track including indexes).
- **Genre balance** (round-robin): every seed genre has 11–21 tracks (Pop 21; Jazz, Metal, R&B/Soul, Electronic, Country 16; … Rock, K-Pop, Classical 11). iTunes' own `primaryGenreName` adds sub-genres (Hard Rock, Pop Latino, House …), 38 distinct values in all.
- **Throughput:** run 3 managed 10.0 s/track (215 tracks in 36 min) with 4 workers. Per-track wall time (queue + download + analysis) was ~37 s, so throughput was far below the max(D/N, A) ≈ 1–2.5 s estimate. The machine was memory-starved, so this is **not** a clean measurement. Re-measure on the first production (Actions) run, and check the worker's own memory use then.
- **No audio left behind:** every download is a temp file deleted in `finally` (asserted by the Task 6 e2e tests).

## Hand-offs to later tasks
- **Task 8:** the local catalog (288 tracks, genre-balanced) is ready for normalisation stats and kNN.
- **Next crawl run:** throughput was not measured cleanly (memory-starved PC). Measure seconds/track and the worker's peak RSS on a healthy machine or the first Actions run.
- **Task 11:**
  - set the repo secret `MUSICREC_DATABASE_URL` (Supabase **direct or session-mode** connection, not the 6543 transaction pooler) and the variable `CRAWL_ENABLED=true`;
  - after the first production run, compare its mean seconds per track with the local figure. torch defaults to one thread per core it sees, so `MUSICREC_CLAP_NUM_THREADS` only needs setting if the runner's core count is misreported (e.g. in a container).
- **Task 12:** genre balance from the round-robin makes precision@k by genre meaningful.

## Connects to
- [[Task Log]]
- [[Background Jobs and Schedulers]]
- [[Threads, the GIL and Parallel IO]]
- [[Advisory Locks]]
- [[Ingestion Pipelines and Failure Handling]]
- [[Idempotency]]
