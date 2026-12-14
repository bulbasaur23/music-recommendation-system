---
tags: [hub]
---
# Engineering Guide: how a senior engineer would build this

> The standards this codebase follows, and *why*. Related: [[Home]] · [[STATUS]] · [[MENTOR]] · [[Task Log]] (where each rule was learned the hard way)

## 1. Architecture principles
- **Layered design.** `api` (HTTP in and out) → `services` (business logic: ingest, recommend) → `adapters` (iTunes, DB, ML models). Each layer only talks to the one below it.
  *Why:* you can test the recommendation logic without HTTP and swap Supabase for local Postgres without touching logic.
- **Pure functions for ML.** Feature extraction takes `(samples, sample_rate)` and returns numpy arrays, with no I/O inside.
  *Why:* deterministic, easy to unit-test with synthetic audio.
- **Configuration from the environment** (pydantic-settings). There are no hard-coded URLs, keys or limits. One codebase runs locally, in CI and in prod.
- **Idempotency.** Ingesting the same iTunes track twice is a no-op (unique `itunes_track_id` + `INSERT … ON CONFLICT DO NOTHING`). Workers can crash and re-run safely. Never "check then insert" in Python: that's a race condition.
- **Rules live in the database too.** NOT NULL, UNIQUE, CHECK and FK constraints guard every code path, including bugs and manual SQL. See [[Relational Modelling]].
- **Heavy models behind a small interface, loaded lazily.** CLAP sits behind `ClapBackend` (`embed_audio`, `embed_text`, `logit_scale`); torch is imported only inside the factory, and the model loads once on first use behind a lock. Unit tests inject a fake backend, so the 0.6 GB model is needed only for `slow` tests.
  *Why:* fast imports and tests, one load per process, swappable models.
- **"It loads" ≠ "it works": sanity-check pretrained weights.** A published checkpoint (`laion/larger_clap_music`) loaded with zero missing keys yet was effectively untrained. Before building on a model, feed it inputs with known answers (a tone vs noise vs clicks against matching text) and check that the outputs actually differ and match. Keep that check as a slow test.
- **Determinism is a feature.** If a library samples randomly (CLAP's `rand_trunc` crop), feed it inputs that never trigger the random path, and assert bit-identical repeats in a test.
- **Version your derived data.** `feature_version` on every feature row. When the extractor changes, you can re-compute without guessing which rows are stale.

## 2. Reliability
- **External calls fail.** Every iTunes call has a timeout, retries with exponential backoff + jitter, and passes through a rate limiter ([[Rate Limiting]]).
- **Cleanup in `finally`.** Temp audio files are deleted even when extraction throws, because that is a legal requirement here, not tidiness.
- **Fail loudly at boundaries, gracefully for users.** Validate input at the API edge (size, type); return clear errors (`404 "Error: song not found"`) instead of stack traces.
- **Structured logging.** Log events with context (`track_id`, `duration_ms`), not prose. Never log secrets.
  In code: `logger.info("track_ingested", extra={"track_id": 42})` produces one JSON line (`app/core/logging.py`).
- **Expected failures stay local; bugs stop the line.** Name the exceptions that belong to one item (`EXPECTED_FAILURES` in `app/ingest/pipeline.py`: iTunes errors, bad audio, invalid features); count and log them, and carry on with the batch. Anything else (DB down, `TypeError`) aborts the run, records it as `failed`, and re-raises. `except Exception: continue` turns bugs into silent "failures". See [[Ingestion Pipelines and Failure Handling]].
- **Transactions are short and wrap one fact.** Never hold a DB connection or transaction across network or CPU work: read, close; compute; open, write, commit. Writes that must be true together (track + its features) share one transaction. See [[Transaction Design]].
- **Check, then upsert.** A "does it exist?" check is an optimisation (skip expensive work); the `INSERT … ON CONFLICT` is the guarantee (correct even when the check is stale). See [[Upserts and ON CONFLICT]].
- **Match the parallelism to the bottleneck.** Parallelise what *waits* (network, disk), serialise what *computes* when it already uses every core. Steady-state time per item ≈ max(wait ÷ N, compute). More threads than that only add contention. See [[Threads, the GIL and Parallel IO]].
- **Threads never share a connection.** One DB session per call, made by the `sessionmaker`; shared objects get a thread-safety audit (documented safe? own lock? or only touched by one thread?) before any pool is added.
- **Blame the right party.** Separate "this item is bad" (record it, back off) from "the dependency is down" (don't punish the item; stop after N in a row with a circuit breaker and fail the run loudly). Rule of thumb: if it was worth retrying, it wasn't the item's fault.
- **Locks for efficiency, constraints for correctness.** "Only one crawl at a time" is an advisory lock plus a CI `concurrency` group; correctness still rests on upserts, so a lock failure costs quota, never data. See [[Advisory Locks]].
- **Never block the event loop.** CPU-bound work (librosa, CLAP, numpy) goes in plain `def` endpoints or `run_in_threadpool`, never directly in `async def`. See [[FastAPI Internals]].

## 3. Testing strategy (test pyramid)
- **Unit tests (most):** feature extractors on synthetic signals with known answers (a 120 BPM click track → tempo ≈ 120; a 440 Hz sine → chroma peak at A).
- **Integration tests:** DB code against real Postgres (docker-compose; test DB `musicrec_test`, one transaction per test, rolled back); iTunes client against mocked HTTP (respx).
- **Test what you claim.** A persistence test must read from the DB, not from the ORM's identity map (`session.expire_all()`). Task 2's first round-trip test passed for the wrong reason. See [[SQLAlchemy ORM]].
- **Infra tests fail in CI, skip locally.** Missing Postgres skips DB tests on a laptop but fails the CI run, so it can never go silently green.
- **API tests:** FastAPI `TestClient` with dependencies overridden.
- **Slow tests** (real network, CLAP model download) are marked `@pytest.mark.slow` and skipped by default (`uv run pytest -m slow` runs them).
- **External APIs get a live smoke test.** Mocks encode our assumptions; a live test found that Apple returns 0 results for `limit=1`. Pattern: live test discovers → fix → mocked regression test. See [[Testing with Mocks]].
- **Inject non-determinism** (clock, sleep, randomness, HTTP client) so time-based logic is tested in microseconds.
- **Mutation-check important tests.** Delete the line the test is about and re-run it: if it still passes, it tests nothing. (Task 6: removing the `ON CONFLICT` clause failed 3 tests, as it should.)
- **One code path, three levels of realism.** Inject dependencies (`Protocol`s, callables, `sessionmaker`) so the same `Ingestor` runs with fakes (fast logic tests), with real ffmpeg + mocked HTTP (end to end), and fully live (`-m slow`).
- **Untrusted text never becomes code.** Workflow inputs reach scripts through `env:` variables (`--limit "$CRAWL_LIMIT"`), never via `${{ inputs.x }}` pasted into `run:` (script injection).
- Rule: **a bug fix starts with a failing test.**

## 4. Code quality
- Type hints everywhere; `ruff` for lint + format; small functions with one job.
- Names say *what*, comments say *why*. No commented-out code.
- No premature abstraction: three similar lines beat a wrong framework.

## 5. Git workflow
- Small commits, one logical change each, with messages written as `type: summary` (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
- Never commit secrets or audio (enforced by `.gitignore`).
- CI (GitHub Actions) runs lint + tests on every push.

## 6. Security and compliance
- Audio is never persisted, served or committed. Previews in the UI play from Apple's own `previewUrl`, with a link back to Apple Music.
- Uploads: size limit, content-type check, decoded in a temp dir, deleted after analysis.
- **Pin third-party model weights to a commit hash** (`MUSICREC_CLAP_MODEL_REVISION`, validated as 40 hex chars) **and prefer safetensors.** A branch like `main` can change under us; pickle-based `.bin` weights can execute code on load.
- Outbound fetches of data-derived URLs use an **allowlist** of parsed hostnames + https only (SSRF). See [[Safe Downloads and SSRF]].
- Public endpoints that cost money or quota (on-demand ingest) get per-IP rate limits.
- Secrets live only in `.env` (local) or host secret stores (HF Space secrets, GitHub Actions secrets).

## 7. Review checklist (run before every commit)
- [ ] Tests added/updated and passing; lint clean
- [ ] Errors handled at boundaries; temp files cleaned in `finally`
- [ ] No secrets, no audio, no debug prints
- [ ] Config via settings, not constants
- [ ] [[STATUS]] updated; concept notes written for new ideas
- [ ] Every affected doc updated (CLAUDE.md, README, idea, guide, mentor, specs). A hook blocks commits that change code without touching any `.md`.

## 8. Docs as code
Docs drift the moment they're optional. Here they're part of every change, and automation enforces it: a Claude Code hook (`.claude/hooks/docs_sync_check.py`) refuses commits that change code without a doc update. This is the same idea as CI refusing to merge without passing tests. *Make the right thing the default thing.*

**Write down the errors, not just the outcome.** Every task note in `tasks/` records each problem as *symptom → root cause → fix → lesson*. A postmortem table is cheap to write while the details are fresh, and it's the most reusable thing a project produces: most of this guide's rules come from those tables ([[Task Log]]).
