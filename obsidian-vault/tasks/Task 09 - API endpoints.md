---
tags: [task]
task: 9
status: done
date: 2026-12-16
commits: [d11df6f, bb1a352, 987706d, d9d410c, aee9513, ab5a4dc, 6f71b05, ebe03e9, 9df157a, d0202f9, c493138]
tests: 506 passed + 11 slow
---
# Task 09 · API endpoints

> [[Task Log]] · ← [[Task 08c - Half-precision CLAP storage]] · next → [[Task 10 - Frontend]]
> Design: `specs/2026-12-16-task-9-api-design.md` · Plan: `plans/2026-12-16-task-9-api.md` · built natively (one implementer, one fresh review at the end)

## Goal
The HTTP API the website (Task 10) calls. A visitor searches for a song or uploads one and gets similar songs back, with on/off switches for the six feature groups. A search the catalog can't answer falls back to iTunes; when neither has the song, the page shows "Error". It has to run on a small shared CPU, so the limits (queue, per-visitor allowance, upload size) are part of the design.

## What was built
| Endpoint | Does |
|---|---|
| `GET /api/search?q=` | pg_trgm fuzzy match on "title artist" (`word_similarity`, so typos and short queries work); asks iTunes only when the catalog has < 5 matches; an iTunes hit that's another release of a stored song comes back as the stored row; 404 `not_found` when nothing anywhere; 503 `itunes_unavailable` only if iTunes is down *and* the catalog had nothing |
| `POST /api/analyze/itunes/{id}` | in the catalog (or another release of a catalog song) → its `track_id` in ms; otherwise look up, download, analyse: passes the catalog rules → stored as `on_demand` and added to the live index at once; breaks them (K-Pop, live, too short, …) → features kept in memory, `analysis_id` |
| `POST /api/analyze/upload` | multipart ≤ 25 MB → copied to a `musicrec-*.m4a` temp file (deleted in `finally`) → analysed → `analysis_id`; never stored |
| `GET /api/recommendations` | `track_id` xor `analysis_id`, `groups=` switches (default all six), `k` 1–50; top k with the per-group breakdown; `last_used_at` set for the query and every result |
| `POST /api/tracks/{id}/preview` | checks the stored preview link (HEAD, or a 1-byte ranged GET); broken → one iTunes lookup, new link saved; gone → `preview_missing_at` set, `preview_url: null` |
| `GET /api/ready` | now also `services: loaded|loading|failed` |

Behind them:
- `Services` (`app/api/services.py`), built in a **background thread** at startup: sessions, `ItunesClient`, `Ingestor`, the serialized analyser, `LiveIndex`, cache, gate, limiter, clock. A 5 s warm-up analysis loads CLAP before the first visitor.
- `LiveIndex` (`app/similarity/live.py`): `add_tracks` puts an on-demand song into the index at once (`SimilarityIndex.with_catalog`, same stats); a thread checks a cheap catalog version (feature row count + newest row) every 10 min and rebuilds after a crawl. Readers never lock: the current index is swapped with one assignment.
- `AnalysisGate` (1 running + 3 waiting → 503 `busy`), `VisitorLimiter` (5 analyses/min per IP → 429 `rate_limited`), `AnalysisCache` (1 h, 500 entries).
- `BodyLimitMiddleware`: 413 `too_large` before multipart parsing.
- One error shape everywhere: `{"error": code, "message": text}`, including FastAPI's own 404/405/413 and validation errors (`invalid`).
- `app/ingest/rules.py` `catalog_rejection` (the crawl's rules + non-English genres by name); `Ingestor.analyze_track` (analyse, store nothing, no backoff) and `Ingestor.save_preview`.
- `ItunesClient.preview_is_live`; migration **0006** `tracks.preview_missing_at`; seven API settings (`MUSICREC_SEARCH_MIN_CATALOG_MATCHES`, `…ANALYSIS_MAX_WAITING`, `…VISITOR_ANALYSES_PER_MINUTE`, `…ANALYSIS_CACHE_TTL_MINUTES`, `…ANALYSIS_CACHE_MAX`, `…UPLOAD_MAX_MB`, `…INDEX_CHECK_MINUTES`); `python-multipart`.

## Concepts
- [[Backpressure and Load Shedding]] (new): Little's law, bounded queues, shed early, gate-then-limiter order.
- [[Caching (TTL and LRU)]] (new): TTL, size bounds, FIFO vs LRU, unguessable keys.
- [[FastAPI Internals]] (deepened): thread pool vs event loop, background startup + readiness, uploads and body limits, exception handlers and middleware order.
- [[Rate Limiting]] (deepened): server-side per-visitor buckets, idle sweep, what counts toward a limit.

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| The request waits for its analysis, with a spinner (user) | background job + polling; WebSocket progress | least code, easiest to test; an analysis takes ~3 s measured |
| 1 running + 3 waiting, then 503 `busy` | unbounded queue; blocking admission | worst wait ≈ 4 × 3.5 s = 14 s; beyond that a fast "try again" beats a hang ([[Backpressure and Load Shedding]]) |
| Gate first, then the visitor's allowance; only analyses that run count | limiter first | a "busy" answer mustn't use up a visitor's 5 a minute |
| Rule-breaking songs are recommended from but not stored (user) | refuse them; store everything | visitors can search anything; the catalog stays English-only originals |
| Analyse once, then recommendations are a separate ms call | analyse per switch change | switches re-rank from memory: ~10 ms instead of ~3 s |
| Services load in a background thread; `ready` 503 until loaded | `await run_in_threadpool` in the lifespan (the plan's wording) | awaiting blocks all HTTP, including health checks, for the 20 s CLAP load |
| On-demand songs go into the index at once; crawl songs on a 10-min version check | rebuild per request; restart after crawls | instant for the visitor; a crawl in another process is noticed without a restart; a failed rebuild keeps the old index |
| Own `BodyLimitMiddleware` | FastAPI 0.167's `max_body_size`; check in the endpoint | the endpoint runs after parsing (too late); FastAPI's limiter answers an over-long Content-Length in plain text, outside our error shape |
| Preview refresh checks the stored link first (user) | always look up; re-download | one ~0.4 s request, no iTunes budget spent unless the link is broken |
| `word_similarity` + `<%` on the existing trigram index | `similarity` / `%` | a short query inside a long "title artist" still scores high; "helo adel" → 0.67 |
| iTunes calls on the request path: wait ≤ 3 s for the shared limit, 2 attempts, 10 per visitor a minute (final review) | the crawl's client (waits as long as needed) | a visitor shouldn't hang for minutes; one visitor shouldn't spend everyone's 20/min |
| `last_used_at` written inside the request, one UPDATE | background task after the response | a few ms; nothing to lose if the process dies |
| Error code `starting` (503) before services load | reuse `busy` | the page can say "waking up" instead of "busy" |
| Cache keeps the song's details with its features | look the song up again | a repeat answer matches the first without spending iTunes' 20/min |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | ruff N818 on `class Busy(Exception)` | project convention: exceptions end in `Error` | renamed `BusyError` (ledgered ruling) | lint rules encode conventions; follow them over the plan's names |
| 2 | the plan's `tracks.search_text` column didn't exist | the trigram index is on the *expression* `lower(title \|\| ' ' \|\| artist)` | the query uses that exact expression | an expression index is used only when the query repeats the expression |
| 3 | `CheckViolation ck_track_features_version_positive` in a test | test data used `feature_version=-1` | `FEATURE_VERSION + 1` | DB constraints catch bad test data too |
| 4 | a mutation (drop the "other release of a stored song" check) survived | every test's stored song also matched the fuzzy search, so the check never fired. Its real case, a stored song the fuzzy match *missed* but iTunes found, was dropped entirely | such a hit now returns the stored row; a test pins it | mutation testing found a behaviour gap, not just a missing test |
| 5 | upload test: 500, and 0-byte `musicrec-*.m4a` files left in Temp | `from fastapi import Path` shadowed `pathlib.Path`, so `Path(name)` built a FastAPI parameter and crashed *between* `mkstemp` and the `try`, so `finally` never ran | alias `PathParam`; `mkstemp` moved inside the `try`; the upload fixture asserts nothing is left behind | create a temp file inside the `try` that deletes it; watch name clashes in imports |
| 6 | over-limit upload answered `Content Too Large` as plain text | FastAPI's body limiter sits outside user middleware and replaces any response when Content-Length is over the cap | own middleware: JSON 413 before reading; chunked bodies counted while read | read the framework's source when its behaviour shapes your API contract |
| 7 | live run: `ready` after 4 s, log `warm_up_analysis_skipped` | the warm-up tone was 1 s; librosa needs ≥ 3 s per window, so analysis failed before CLAP loaded and the first visitor would pay the 15 s model load | 5 s tone; `_warm_up` returns success and logs failure at WARNING; test asserts CLAP ran | a swallowed warm-up error is a silent performance bug; the live run caught what fakes couldn't |
| 8 | ruff B008 (`Depends` as a default) in a test | old-style dependency default | `Annotated[..., Depends(...)]` | |
| 9 | live script: `UID: readonly variable` | `UID` is a bash built-in | renamed the variable | |
| 10 | reading the server log from Python with a `/c/...` path failed | Git Bash converts paths only in arguments, not inside `-c` code | used the Windows path | |
| 11 | **final review (Critical):** songs a crawl stored could stay out of the index for hours | `add_tracks` saved a catalog version read *after* the insert, which also counted the crawl's rows, so the next check said "unchanged" | `add_tracks` leaves the version alone (one extra rebuild per on-demand song) | a "version seen" must describe exactly what was loaded, nothing read later |
| 12 | **review:** search could offer a crawl song the index didn't have yet → 404 on click | search reads the DB; the index catches up every 10 min | recommendations adds a missing song on demand, then retries | two views of the same data drift; repair on the read path |
| 13 | **review:** iTunes could stall the whole server | the API used the crawl's client: unbounded wait for the 20/min token bucket, 4 attempts; searches held a DB connection while waiting; no per-visitor limit on iTunes calls; a "no preview" song was looked up on every click | request-path client (≤ 3 s wait then 503, 2 attempts); 10 iTunes calls/min per visitor (429); session closed before calling iTunes; 24 h re-check cooldown for missing previews | a shared, slow dependency needs bounded waits and per-user shares, not just the CPU-heavy part ([[Backpressure and Load Shedding]]) |
| 14 | **review:** one failed startup load (DB or model download hiccup) needed a manual restart | the loader tried once | retried with a doubling pause (30 s → 10 min); routes answer 503 `unavailable` meanwhile | startup is a network operation too: retry it |
| 15 | **review:** a visitor's pick from a live album or compilation could be stored | `catalog_rejection` reused the crawl's *track* rules but not its *album* rules | added the album rule | "the same rules as X": check you copied all of X |

## Verification
- **Final review** (fresh reviewer, whole branch): 1 Critical + 4 Important fixed test-first (errors 11–15), 10 Minor deferred (listed in STATUS). After the fixes: **504 passed + 11 slow**. Two minors then done at the user's request: the dead `max_upload_mb` setting deleted (`upload_max_mb` is the one; `le=100` kept), and `analyze_file` refuses files with more than 8 channels (`MAX_CHANNELS`) right after the probe, as `bad_audio`, before decoding anything: **506 passed**.
- **Tests before the review:** 489 passed + 11 slow; ruff clean; `alembic check` clean (migration 0006 applied to dev). Mutation checks: gate size, limiter idle sweep, `with_catalog` replace, key dedupe, stored-release swap, limiter-before-gate order, `add_tracks`, body counting, temp-file unlink, query `last_used`. Each mutant made a test fail.
- **Live run** (dev DB, real CLAP, real iTunes; 3.9 GB RAM free):

| Step | Result | Time |
|---|---|---|
| startup → `ready` (CLAP warm) | 200, `services: loaded` | 20.4 s |
| search a stored song ("American Pie") | 1 catalog + 3 iTunes | 0.79 s |
| nonsense search | 404 `not_found` | 0.45 s |
| search "mr blue sky electric light orchestra" | 3 iTunes candidates | 0.43 s |
| analyse ELO "Mr. Blue Sky" (new, English, Rock) | stored, `track_id` 389 | 2.52 s |
| same song again | `track_id` from the catalog | 0.007 s |
| analyse BTS "Dynamite (Live)" (K-Pop) | `analysis_id`, 0 rows stored | 2.81 s |
| recommendations, 4 switch settings | different top-3s each time, no new analysis | 10–20 ms |
| upload a 3.5-min, 3.4 MB MP3 (synthetic, deleted afterwards) | `analysis_id` | 3.57 s |
| upload 30 MB | 413 `too_large` before reading | 1.6 ms |
| preview check (live Apple link) | unchanged URL | 0.43 s |
| `musicrec-*` files in Temp afterwards | 0 | |

- Side effect: the dev catalog gained "Mr. Blue Sky" (ELO) as an `on_demand` song.

## Hand-offs
- **Task 10:** error codes to handle: `not_found`, `expired` (analyse again), `busy`, `rate_limited`, `too_large`, `bad_audio`, `itunes_unavailable`, `starting`, `unavailable` (startup load failing, retrying), `invalid`. Call `POST /api/tracks/{id}/preview` when the audio element errors; hide the player when `preview_url` is null.
- **Task 11:** run uvicorn with **one worker** (in-memory cache, gate and limits) and `--proxy-headers --forwarded-allow-ips=<HF proxy>` so the per-visitor limit sees visitors, not the proxy.
- Observation: the dev catalog still has some K-Pop artists (BTS, PSY appear in recommendations) whose songs are labelled with other genres; the genre rule only sees `primaryGenreName`.

## Connects to
- [[Task Log]]
- [[FastAPI Internals]]
- [[Backpressure and Load Shedding]]
- [[Caching (TTL and LRU)]]
- [[Rate Limiting]]
- [[Task 08c - Half-precision CLAP storage]]
