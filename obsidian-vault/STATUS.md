---
tags: [hub]
---
# STATUS: single source of truth

> **Read this first in every session.** Updated after every task.
> Related: [[Home]] · [[Task Log]] (per-task story: decisions, errors, fixes) · [[PROJECT_IDEA]] · [[ENGINEERING_GUIDE]] · [[MENTOR]] · [[Concept Map]] · [[specs/2026-12-10-music-recsys-design|Design spec]]

**Last updated:** 2026-12-15
**Current task:** Task 9 (API endpoints) ✅ built 2026-12-16 on branch `task-9-api` (stacked on `task-8c-halfvec-clap`, both waiting for push/PR): search, analyse an iTunes song, upload, recommendations with switches, preview refresh; final whole-branch review done, its 1 Critical + 4 Important fixed test-first; 504 tests + 11 slow; live run passed (see `tasks/Task 09 - API endpoints.md`). **Next: Task 10 (Frontend)** after the user's go-ahead.
- **Task 8 built** `backend/app/similarity/`:
  - `feature_stats` (z-score stats for all 6 groups), refreshed at the end of every crawl if stale (even after a failed run) and by `python -m app.worker stats`;
  - `SimilarityIndex`: immutable; z-score → unit length; score = mean cosine over the enabled groups; breakdown of all 6; skips the query and its duplicate releases (`song_key`); ties ordered by id.
- **Measured on 308 songs:** query 0.10 ms; genre P@10 all six 0.146 vs CLAP alone 0.195 (chance 0.046), so weights/defaults are revisited in Task 12.
- **Story:** [[Task 08 - Similarity engine]].
- **Code review fixes (2026-12-15):** stricter `song_key`, and stats refreshed by state (stale?) at the end of every crawl. Errors 8–10 in the task note.
- **Task 8b built** (story: [[Task 08b - Catalog growth and retention]]; design [[2026-12-15-task-8b-catalog-growth-design]]; plan [[2026-12-15-task-8b-catalog-growth]]):
  - each crawl plans up to `limit` songs in priority order: **new releases** (artists due for a check: famous daily, others weekly, inactive monthly; newest original albums fetched whole) → **US + UK chart songs** (15 English-language genres, originals only) → **back catalog** (top 50 for the 150 curated famous artists, top 10 for others, rechecked every 30 days); a quarter of each run (`chart_share`, 0.25) is kept for chart songs, because they are offered only while they chart; a share the charts can't fill goes back to the others; one 60-request planning budget;
  - originals only (no live/remix/DJ-mix/karaoke, nothing under 60 s, no non-Latin-script titles, no duplicates by `song_key`); joint credits count for every credited artist; invisible characters stripped;
  - eviction above 95% of `catalog_cap` (50,000) down to 90%, least recently used first; protected: charted ≤14 d, released ≤90 d, user-added ≤30 d, famous artists' top 10; evicted ids get a 180-day back-catalog cooldown; `python -m app.worker evict --dry-run`;
  - stats refresh when the count changed **or** features are newer than the stats; the crawl reports `catalog_tracks`, `db_mb` and warns above 90% of 500 MB.
  - **Live on the dev DB:** see the task note's Verification.
**Working agreement:** one task at a time; explain before and after; stop for go-ahead; extra depth on ML/DB/backend.

## Task list
| # | Task | Status |
|---|---|---|
| 0 | Docs + repo bootstrap (git, .gitignore, CLAUDE.md, vault, spec) | ✅ done (pushed) |
| 1 | Backend skeleton: uv, FastAPI, config, logging, /api/health, pytest/ruff, docker-compose Postgres+pgvector | ✅ done |
| 2 | DB schema: SQLAlchemy 2.0 models + Alembic + pgvector | ✅ done |
| 3 | iTunes client: search/lookup/RSS/preview download, rate limiter, retries, respx tests | ✅ done |
| 4 | librosa features: timbre/rhythm/harmony/dynamics + windowing; synthetic-audio tests | ✅ done |
| 5 | CLAP embedder + zero-shot genre | ✅ done |
| 6 | Ingestion pipeline: fetch → extract → store → delete audio (idempotent) | ✅ done |
| 7 | Worker CLI + GitHub Actions cron; seed ~300 tracks locally | ✅ done |
| 8 | Similarity engine: normalisation stats, in-memory index, toggle-aware kNN | ✅ done |
| 8b | Catalog growth + retention: new releases → US/UK charts → back catalog under one budget; originals only; curated famous list; LRU eviction above 95% of a 50k cap; stronger stats staleness; DB size warning | ✅ done (branch `task-8b-catalog-growth`, not merged yet) |
| 8c | Half-precision CLAP storage: `track_features.clap` as `halfvec` (migration 0005), `scripts/precision_check.py` | ✅ 2026-12-16 |
| 9 | API endpoints: search (catalog → iTunes → Error), analyse iTunes song / upload, recommendations with switches, preview refresh; queue + per-visitor limits | ✅ 2026-12-16 |
| 10 | Frontend: search, upload, toggles, results, preview player, breakdown | ⬜ |
| 11 | Containerise + deploy: Dockerfile, HF Space, Supabase, secrets | ⬜ |
| 12 | Evaluation (precision@k by genre) + README | ⬜ |

## Decisions log
| Date | Decision | Why |
|---|---|---|
| 2026-12-10 | Purpose: learning + portfolio, with a live free demo | user |
| 2026-12-10 | Approach A: FastAPI + React in one HF Space (Docker, free CPU) | most portfolio value; one deployment |
| 2026-12-10 | Supabase Postgres + pgvector for data; GitHub Actions cron as worker | HF free disk is wiped on restart; the Space sleeps, so it can't run cron |
| 2026-12-10 | Catalog: US iTunes store, global mix of ~15 genres | user |
| 2026-12-10 | CLAP model `laion/larger_clap_music` via transformers (confirm in Task 5) | music-specific CLAP. **Superseded 2026-12-13**: the checkpoint is broken, see below |
| 2026-12-10 | Uploads analysed in 30 s windows (≤4 on CPU), averaged | fair comparison with 30 s previews |
| 2026-12-10 | kNN = brute-force numpy cosine over enabled groups, in memory | exact; toggles change the vector each query; fast to ~100k |
| 2026-12-14 | Reconfirmed: no HNSW / FAISS (ANN) index; brute force stays | measured exact top-10 over 652 dims: 0.034 ms @ 308, 0.54 ms @ 10k, 7 ms @ 100k; ANN can't serve 63 toggle combinations or the per-group breakdown, and isn't exact. Switch at ~1M tracks to two-stage (HNSW on CLAP → exact re-rank). See [[Exact vs Approximate Nearest Neighbour Search]] |
| 2026-12-15 | Z-score **all six** groups (CLAP and genre too, not only librosa); stats in `feature_stats` (float64 μ, population σ), refreshed at the end of every crawl if stale (missing or `n_tracks` ≠ song count; also after a failed run, best effort; inside the advisory lock) and by `python -m app.worker stats`; missing stats → computed in memory + warning; σ ≈ 0 → ÷1; an exactly average song → zero vector | measured genre P@10: z-score ≥ raw/centred/clipped in every group (CLAP 0.180 → 0.200, genre 0.123 → 0.152); raw rhythm cosines were +1.000 for every pair (no signal) |
| 2026-12-15 | Late fusion = equal-weight mean of per-group cosines; breakdown always lists all 6 groups | every filter is a real, equal vote; early fusion measured P@10 0.194 vs 0.146 but only because CLAP takes 78.5% of the weight (filters would barely matter). Default weights/filter set → Task 12 |
| 2026-12-15 | Duplicate releases collapsed at ranking time by `song_key` (normalised "artist\|title"; a bracket/" - " suffix is dropped only if all of it names another release, so "Part II", "Reprise", remixes stay distinct; symbol-only names keep their text); the query's own releases are skipped. **Fixed after a code review (2026-12-15)**, which found different songs being merged | 3 near-identical pairs in the real catalog (cos > 0.995); keep every release searchable |
| 2026-12-16 | Remasters and re-issues stay, new releases included ("[Remastered 2026]", "(Original 1976 Masters)"); `song_key` still keeps one copy per song. En/em dashes count as " - " in both the originals filter and `song_key` ("Giant Steps (226 bpm – Live from The Tiberi Tapes)" got through the live filter) | user: remasters are different versions themselves; the dash fix enforces the agreed originals-only rule |
| 2026-12-16 | CodeRabbit review of the 8b code (31 files): 0 critical/major; 1 minor (an artist's release watermark moves on even if one of its new songs fails to ingest) left as is; 4 unverified findings checked and refuted or noted | user: leave it. All 251 real failures are "no playable preview" (permanent); the suggested fix would keep artists due every run |
| 2026-12-16 | Task 9 design approved ([[2026-12-16-task-9-api-design]]): the request waits (spinner) with 1 analysis running + 3 waiting, else 503 "busy"; ~5 analyses/min per IP; songs breaking the catalog rules are analysed and recommended from but not stored; search asks iTunes only under 5 catalog matches; preview refresh checks the stored link first, iTunes lookup only if broken | user; simplest option that fits a 5–10 s wait on a small free CPU |
| 2026-12-16 | **Task 8c:** `track_features.clap` stored as `halfvec` (16-bit), the other five groups stay `vector` (float32); in-place migration 0005, no `FEATURE_VERSION` bump, stats recomputed by hand; pass mark set before switching (top-10 overlap ≥ 9.9/10, same order more often than the one-song-removed baseline) | user (via a side chat that measured it); −1,024 B/song (~17%), rankings: overlap 10.000/10, same order 99.8% vs 86.2% baseline |
| 2026-12-16 | **Task 9 built:** services load in a background thread (`ready` 503 `loading` until CLAP + index are in); own `BodyLimitMiddleware` (FastAPI's `max_body_size` answers in plain text); gate before the per-visitor limit; `word_similarity` search on the existing trigram expression index; a stored song's other release is returned as the stored row; `last_used_at` written in the request; error codes `starting`/`invalid` added | built natively (user); live run: analysis 2.5–3.6 s, recommendations 10–20 ms, startup 20 s |
| 2026-12-15 | `SimilarityIndex` immutable (read-only arrays); refresh = build + swap (Task 9); ties by `lexsort((ids, -scores))` | lock-free reads from API threads; reproducible order. Full sort measured 8.3 ms @ 100k → argpartition first if the catalog ever gets that big |
| 2026-12-15 | Task 8b eviction = least-recently-used, not oldest-first (protect charts, recent releases, recent user adds; on-demand fallback brings evicted songs back); stats staleness = count changed **or** a song stored after `computed_at` (user agreed) | a classic that people still use stays; at the cap every run evicts and adds about the same number, so a count-only check would never fire. Optional: protect each artist's top N back-catalog songs (decide in 8b) |
| 2026-12-15 | **English-language catalog** (user, option A): charts from the US + UK stores, only the 15 English-language genres (`CHART_GENRES`; Latin, K-Pop, World dropped), non-Latin-script titles/artists rejected, instrumentals kept. `SEED_GENRES` unchanged (CLAP genre labels: no feature change). Famous list 150 artists. Alternatives rejected: audio language detection (Whisper, heavy), artist origin via MusicBrainz (drops Drake, The Weeknd, AC/DC). Joint credits count for every credited artist; features stay with the main artist (user asked to handle collaborations). |
| 2026-12-15 | One-off cleanup (user request, an explicit exception to "never bulk-delete by hand"): the 46 pre-8b songs from the old Latin, K-Pop and World charts (iTunes genres Worldwide, K-Pop, Latin, Urbano latino, Pop Latino, Música Mexicana, Música tropical, Flamenco, Europe) were deleted in one transaction, recorded in `evicted_tracks` (180-day back-catalog cooldown), with the 34 non-famous artists left with no songs (otherwise the crawl would re-fetch their releases and top 10); stats recomputed over 292 songs. Note: many "Worldwide"/K-Pop songs were English and may return via the English-genre charts. It overlapped a running `crawl --limit 50` (no lock taken): harmless (no FKs on tracks), checked after the run. |
| 2026-12-15 | Chart share (user, on my recommendation): 25% of each run is reserved for chart songs (`MUSICREC_CHART_SHARE`). Chart songs are perishable (offered only while charting) and bring in new artists; a new release cut by the limit just waits (its artist stays due). Unused share goes back to releases, then the back catalog. Rejected: releases-first (the charts would be starved for the first weeks) and charts-first (pushes out famous artists' releases). |
| 2026-12-15 | Scaling path (user): stay on Supabase free (500 MB size limit, **not** a row limit; ~6.1 KB/song measured → ~50–80k songs). If the catalog outgrows it, evaluate **Oracle Cloud Always Free** (self-hosted Postgres + pgvector, 200 GB disk), **Pinecone** or **Qdrant** | storage is cheap; crawl throughput (~1,200 songs/day) is the real limit. Pinecone/Qdrant hold vectors only: metadata stays in Postgres (two stores to keep in sync) and masked-query HNSW recall must be checked. A catalog cap + eviction is needed either way (proposed Task 8b) |
| 2026-12-10 | On-demand ingests are permanent; per-IP rate limit ~5/min; catalog cap | spec says "add to database"; protects iTunes quota |
| 2026-12-10 | Sync ingest/upload with loading UI; switch to background jobs if >60 s | simplest first; measure, then decide |
| 2026-12-11 | Audio file types git-ignored; LF line endings via .gitattributes | enforce the no-audio rule; Linux deployment targets |
| 2026-12-11 | Backend = uv project `musicrec` in `backend/`; app factory `create_app(settings)` + lifespan | test isolation; load model/DB once at startup |
| 2026-12-11 | Config via pydantic-settings, env prefix `MUSICREC_`, `.env` local only | 12-factor; fail fast on bad config |
| 2026-12-11 | Structured JSON logs (stdlib `logging` + custom `JsonFormatter`, no extra dependency) | machine-filterable logs in production |
| 2026-12-11 | Local Postgres = `pgvector/pgvector:pg16` on **host port 5435** | 5432 local Postgres, 5433/5434 other projects' containers |
| 2026-12-11 | TestClient backend = `httpx2` (Starlette now deprecates `httpx` for it) | removes deprecation warning; per FastAPI docs |
| 2026-12-11 | CI: GitHub Actions runs `ruff` + `pytest` with `uv sync --locked` | catch breakage on every push; reproducible installs |
| 2026-12-12 | Schema: `tracks` (surrogate `id` + UNIQUE `itunes_track_id`), `track_features` (PK `(track_id, feature_version)`, FK CASCADE, 6 `vector` cols + `raw jsonb`), `feature_stats`, `ingest_runs`; CHECK constraints | idempotent ingest via ON CONFLICT; versioned features; DB-enforced rules |
| 2026-12-12 | Dimensionless `vector` columns; dims validated in app code | sizes decided in Tasks 4–5; kNN in numpy so no ANN index needed |
| 2026-12-12 | `pg_trgm` + GIN expression index on `lower(title ' ' artist)` | typo-tolerant catalog search, no extra service |
| 2026-12-12 | Sync SQLAlchemy 2.1 + psycopg 3; engine/pool created in lifespan; one session per request (`get_db`) | ML endpoints run in a thread pool anyway; simpler than async |
| 2026-12-12 | Migration 0001 hand-written; names wrapped in `op.f()`; expression index excluded from autogenerate (`include_object`) and tested explicitly | autogenerate misses extensions/opclass indexes; avoid doubled names |
| 2026-12-12 | `/api/ready` readiness probe (SELECT 1 → 200 / 503) | detects broken DB link on deploy |
| 2026-12-12 | DB tests: separate `musicrec_test` DB, downgrade+upgrade once per run, transaction rollback per test; skip locally if no DB, FAIL in CI | isolated, fast, never silently green in CI |
| 2026-12-12 | CI: pgvector service container + `alembic upgrade head && alembic check` | migrations and drift verified on every push |
| 2026-12-12 | iTunes client = sync `httpx.Client` (pooled, timeouts 5 s connect / 15 s read) in `app/itunes/`; respx for mocks | worker + plain-`def` endpoints are sync; keep-alive reuse |
| 2026-12-12 | Token bucket 20/min, burst 3, thread-safe, injectable clock; applies to API calls only (not CDN downloads) | Apple Search API limit; CDN isn't subject to it |
| 2026-12-12 | Retries: max 4 attempts, backoff `uniform(0, min(30, 0.5·2ⁿ))`, honour Retry-After; retry 403/429/5xx/transport errors only | avoid thundering herd; don't retry permanent errors |
| 2026-12-12 | Seed source: per-genre Top Songs RSS (`/{cc}/rss/topsongs/limit=N/genre=G/json`) → IDs → batched `lookup` (150/call); 18 genres in `app/itunes/genres.py` (IDs verified via feed titles) | one parser, fewer API calls |
| 2026-12-12 | `search()` over-fetches ≥10 then trims | Apple quirk found by live test: `limit=1` can return 0 matches |
| 2026-12-12 | `download_preview()` context manager: mkstemp → stream with 10 MB cap → yield → unlink in `finally`; https Apple-host allowlist (SSRF) | never keep audio; resource and security limits |
| 2026-12-12 | Live smoke tests marked `slow` (`uv run pytest -m slow`) | catch Apple API drift that mocks can't |
| 2026-12-12 | Decode with **ffmpeg subprocess** (`-ss` seek, `f32le` to stdout), not `librosa.load` | AAC previews unsupported by libsndfile; audioread deprecated; seeking decodes only needed windows |
| 2026-12-12 | Downmix = numpy mean of channels (decode at native channel count from `ffprobe`) | ffmpeg's `-ac 1` mixes at -3 dB/channel: stereo measured +3 dB vs mono (caught by a test) |
| 2026-12-12 | 22,050 Hz, n_fft 2048, hop 512, 128 mels, 20 MFCC | librosa/MIR standard; features live below 11 kHz; half the compute of 44.1 kHz |
| 2026-12-12 | Windows: ≤30 s → whole clip; longer → up to 4 × 30 s evenly spaced in the middle 80%; features averaged | fair comparison with 30 s previews; bounded CPU; intros/outros unrepresentative |
| 2026-12-12 | Groups: timbre 55, rhythm 21, harmony 38, dynamics 8 (= 122), every dim named in `FEATURE_NAMES`; `FEATURE_VERSION = 1` | explainable similarity; versioned re-extraction |
| 2026-12-12 | Harmony is **key-invariant**: chroma rotated to the Krumhansl-Schmuckler tonic before stats/tonnetz; key name kept in `raw` | same progression in C and D should match (test: cosine > 0.99 rotated vs < 0.8 raw) |
| 2026-12-12 | Raw (un-normalised) features in Task 4; z-scoring needs catalog stats → Task 8 | extractor stays a pure function |
| 2026-12-12 | NaN/inf guard + -100 dB floors; `AudioTooShortError` < 3 s; `AudioDecodeError` for bad files | one NaN poisons kNN; errors map to clean 400s later |
| 2026-12-13 | **Replaced `laion/larger_clap_music` with `laion/clap-htsat-fused`** (user decision) | the music checkpoint on the Hub is effectively untrained: text cos 0.999 between any sentences, audio·text ≈ 0.018 for everything, temperature 1.03; identical under transformers 4.57 and 5.27; open model-page report since Dec 2023. clap-htsat-fused verified: temperature 27.85, tone/noise/clicks each match their own text |
| 2026-12-13 | CLAP via HF `transformers` (`ClapModel`/`ClapProcessor`), `laion/clap-htsat-fused` (Apache-2.0) pinned to commit `365dea6…`, loaded from safetensors; `Settings` rejects non-hash revisions | weights can't change under us; safetensors can't run code on load; reproducible |
| 2026-12-13 | `is_longer` forced all-False before the forward pass; `DISABLE_SAFETENSORS_CONVERSION=1` | fusion extractor flags a RANDOM clip as "longer" when none is (non-deterministic embeddings); transformers otherwise downloads a converter-bot PR copy of `.bin`-only models in a non-daemon thread |
| 2026-12-13 | Pin **Python 3.11** with `backend/.python-version` (user decision) | the venv had silently been 3.14.7 (uv picked the newest); CI and the design use 3.11. Note: under 3.11 the lock resolves librosa **0.11.0** (1.0.x needs newer Python); all tests pass on it |
| 2026-12-13 | CPU-only torch from the PyTorch CPU index (`[tool.uv.sources]`, explicit index) | PyPI Linux torch bundles ~3 GB CUDA; no GPU in CI/HF; lockfile has 0 NVIDIA packages |
| 2026-12-13 | Each 30 s window → exact 10 s chunks at 48 kHz (tail < 5 s dropped unless it's all), embedded in batches of 8 | checkpoint input = 10 s, longer input is RANDOMLY cropped (`rand_trunc`); exact chunks are deterministic and use all audio |
| 2026-12-13 | Song embedding = normalise chunks → mean → re-normalise | centre of mass on the unit sphere; cosine = dot product later |
| 2026-12-13 | Zero-shot genre over the 18 seed genres, 3 prompts each (ensembled), softmax with the checkpoint's learned temperature; the `genre` group = all 18 probabilities, top-3 in `raw` | works for uploads without metadata; same labels as iTunes → measurable in Task 12 |
| 2026-12-13 | `ClapBackend` protocol + lazy, thread-safe `ClapEmbedder` (double-checked lock); torch imported only in the factory | fast imports/tests; one model load per process; fake backend in unit tests |
| 2026-12-13 | `analyze_file(path, embedder=...)` returns all six DB groups (`GROUP_DIMS`); windows decoded at 22,050 Hz and at 48 kHz | Task 6 stores the result as-is |
| 2026-12-13 | `app/ingest/pipeline.py`: `Ingestor(session_factory, itunes: PreviewSource, analyze: Analyzer)`; worker path `ingest_track`/`ingest_many`, on-demand path `ingest_by_id` (DB check before the iTunes lookup; `NOT_FOUND` → UI "Error") | one pipeline for both callers; injectable deps → fakes, mocked-HTTP e2e and live tests run the same code |
| 2026-12-13 | Idempotency = skip if features exist at `FEATURE_VERSION` (optimisation) + upserts (guarantee): tracks `ON CONFLICT (itunes_track_id) DO UPDATE` metadata (not `source`/`created_at`) `RETURNING id, (xmax = 0)`; features `ON CONFLICT (track_id, feature_version) DO UPDATE` | re-runs are free; racing workers can't duplicate or crash; `DO NOTHING` would return no id on conflict; Apple changes preview URLs; version bump re-extracts naturally |
| 2026-12-13 | Track + features in ONE transaction; no connection/transaction held during download + analysis (read → close → compute → write) | never a track without features; small pool (5+5) and Supabase limits; no locks/MVCC bloat across 1–10 s of work |
| 2026-12-13 | `EXPECTED_FAILURES = (ItunesError, AudioError, FeatureValidationError)` fail one track (outcome `failed`, batch continues); anything else aborts the run → `ingest_runs.status='failed'` + error text, re-raised | bugs/outages must be loud; bad previews are normal |
| 2026-12-13 | `validate_features` before writing: version, exact 6 groups, sizes from `GROUP_DIMS`, all finite | `vector` columns are dimensionless; one NaN poisons kNN |
| 2026-12-13 | `ingest_runs`: row committed at run start, counters + status written at the end (`added` = ADDED + REEXTRACTED) | runs in progress are visible; a killed run stays `running` (stale, detectable) |
| 2026-12-13 | Tests: `db_session_factory` fixture (sessionmaker on the test connection, `join_transaction_mode="create_savepoint"`); 16 pipeline tests with fakes, 2 e2e (real download path + ffmpeg + librosa, mocked HTTP, fake CLAP), 1 slow live; upsert tests mutation-checked | production code opens/commits its own sessions, tests still roll back; proves the tests catch a missing `ON CONFLICT` |
| 2026-12-13 | Worker = CLI `python -m app.worker crawl --limit N [--workers 4] [--genres …] [--dry-run] [--trigger cron]` in `app/worker/`; same `Ingestor` as the API | one pipeline, two entry points; easy to run by hand, from cron, or in tests |
| 2026-12-13 | Crawl order: advisory lock → close stale runs (> 2 h `running` → `failed: stale…`) → 18 genre charts (a failing chart is logged and skipped) → exclude stored-at-version + backing-off ids → **round-robin** across genres up to `--limit` → batched lookup → `ingest_many` | resumable and fair: each run takes rank 1 of every genre before rank 2 of any, so the catalog stays genre-balanced at any size |
| 2026-12-13 | `failed_ingests` table (migration 0002): attempts, last_error, `next_retry_at = now() + min(30 d, 1 d · 2^(attempts-1))`, computed in ONE upsert (`attempts = failed_ingests.attempts + 1`); a success deletes the row in the same transaction as the write; ids without a playable preview are recorded too | stops re-trying hopeless tracks every 6 h without giving up forever; SQL increment avoids a lost update between concurrent crawls |
| 2026-12-13 | Parallelism: `ingest_many(workers=4)` = ThreadPoolExecutor; downloads overlap, analysis wrapped in `serialized()` (a lock); results recorded only on the main thread; unexpected error → cancel pending futures, run marked `failed` | downloads are network-bound (GIL released), analysis is CPU-bound and already multi-core (two at once = oversubscription); time/track ≈ max(D/N, A) |
| 2026-12-13 | **Outage ≠ bad track:** retries exhausted → `ItunesUnavailableError(ItunesError)` → outcome `failed` but NO `failed_ingests` row; 5 such results in a row (`max_consecutive_unavailable`) trip a circuit breaker that fails the run (non-zero exit); zero readable genre charts raises instead of "nothing to do" | found by the real seed: a 2.5-min DNS outage failed 230 tracks in seconds and put them all on a 1-day backoff, while the run reported `succeeded`. The client only retries transient conditions, so "out of retries" = "unreachable" |
| 2026-12-14 | Every crawl starts with `sweep_orphaned_previews()` (in `app/itunes/client.py`): deletes `musicrec-*.m4a` in the temp dir older than 1 h; count reported as `orphaned_previews_deleted`; `crawl(temp_dir=)` injectable for tests | found after Task 7: 8 preview files left in `%TEMP%`, 4 per hard-killed seed run (in-flight downloads; `finally` never runs on a kill). A real download lives seconds, so > 1 h = orphan |
| 2026-12-13 | One crawl at a time: `pg_try_advisory_lock` on a dedicated AUTOCOMMIT connection (key = "musicrec" bytes) + Actions `concurrency: catalog-crawl` | lock dies with its connection (no stuck locks), no idle-in-transaction for the whole crawl; correctness still rests on upserts |
| 2026-12-13 | `.github/workflows/crawl.yml`: cron `17 */6 * * *` + manual (`limit` input), gated by repo variable `CRAWL_ENABLED == 'true'` (off until Task 11), `timeout-minutes: 60`, ffmpeg via apt, `uv sync --locked --no-dev`, `actions/cache` of `~/.cache/huggingface/hub` keyed by the CLAP revision (read via `Settings`), `HF_HUB_OFFLINE=1` on cache hit, `alembic upgrade head` before crawling; inputs passed via `env:` | free on a public repo; no failing runs before a production DB exists; model downloaded once; no script injection |
| 2026-12-13 | Worker tests: `tests/ingest_fakes.py` (shared fakes) + fixtures in `conftest.py`; threaded tests use `committing_sessions` (real commits on separate connections + TRUNCATE), never the single rolled-back connection; backoff and analysis lock mutation-checked | threads must not share a connection; proves the tests catch a missing doubling or a missing lock |
| 2026-12-13 | Vault restructured (user: "load all concepts, decision logic and errors into Obsidian task-wise; make all notes structured"): `tasks/` with one note per task (00–12; Goal · Built · Concepts · Decisions + alternatives · Errors as symptom → cause → fix → lesson · Verification) and a [[Task Log]] hub; concepts moved into track folders `concepts/00 Start here` … `06 Shipping`; every concept header links its task note; every concept ends Exercise → Connects to; `templates/` (Task, Concept); [[Home]] entry note | one place per question: STATUS = where we are, Task Log = what happened and why, Concept Map = what to learn; wikilinks resolve by name, so moving files broke nothing |
| 2026-12-12 | Obsidian knowledge graph: all 41 concepts have notes (17 written, 24 planned stubs with summary + links); frontmatter `tags/track/task/status`; every note ends with "Connects to"; hub note `Concept Map` (Mermaid diagrams + generated index); graph colour groups per track in `obsidian-vault/.obsidian/graph.json` (local, git-ignored) | user: "add graph in Obsidian to show connections and note down all the concepts" |
| 2026-12-11 | Docs-sync hook (`.claude/hooks/docs_sync_check.py`, wired in `.claude/settings.json`): blocks turn end / commits that change code without updating `.md` docs | user: "update every md file on any future change" |

## Environment
Windows 11 · Python 3.11.9 (pinned in `backend/.python-version`; 3.14 is also installed and was picked by uv before the pin) · uv 0.12 · Node 24 · Docker 29 (Docker Desktop, start it manually) · ffmpeg 9.1 · git (no `gh` CLI)

**Gotchas on this machine**
- Windows PowerShell 5.1 `Set-Content -Encoding utf8` writes a **BOM**, which breaks `pyproject.toml`. Edit files with the editor tools or bash `sed`, not PowerShell `Set-Content`.
- Docker Desktop does not stay running between sessions: start it (`"$LOCALAPPDATA/Programs/DockerDesktop/Docker Desktop.exe"`), then `docker compose up -d --wait db`.
- Apple's CDN downloads a 1 MB preview in ~2.5–10 s here (network-bound). The Task 7 worker should download in parallel (downloads aren't rate-limited; API calls are).
- pgvector-python returns `list[float]` (not numpy) from SQLAlchemy; values are float32-rounded.
- librosa uses numba JIT: the **first** feature extraction in a fresh process takes ~3.5 s (≈30 s the very first time ever, while numba builds its cache); afterwards ≈0.35 s per 30 s window. Task 9 should warm up at app startup.
- ffmpeg/ffprobe must be on PATH (installed here; CI installs it via apt; the Task 11 Docker image must include it).
- The CLAP model (614 MB safetensors) downloads on first use into `~/.cache/huggingface` (resumable); it took ~7 min here (network ~0.4–2 MB/s). Loaded: ~1.0 GB RAM, ~2–9 s; 30 s window ≈ 0.45 s; one preview end to end ≈ 0.9 s. Every load still calls the Hub API → production uses `HF_HUB_OFFLINE=1`. **Task 7** (GitHub Actions cron) must cache the HF directory (`actions/cache`), and **Task 11** must bake the model into the Docker image, never download it on Space start.
- torch defaults to all cores (8 here); the HF Space has 2 vCPU → set `MUSICREC_CLAP_NUM_THREADS=2` there.
- Live ingest (Task 6): Metallica "Master of Puppets" stored as Metal 0.62, E minor, 143.6 BPM in 14.1 s for the FIRST track of a fresh process (includes CLAP load + numba warm-up); steady state should be ≈ download (2.5–10 s) + ~0.9 s analysis. The re-ingest was SKIPPED with no lookup or download.
- Tracks that keep failing are kept in `failed_ingests` and retried after 1, 2, 4 … 30 days (Task 7). Inspect: `SELECT * FROM failed_ingests ORDER BY next_retry_at;`.
- **Advisory lock + Supabase (Task 11):** the worker's `MUSICREC_DATABASE_URL` must be the **direct** or **session-mode** connection (port 5432), never the transaction-mode pooler (6543), or the session-level crawl lock breaks.
- **Scheduled workflows** in a public repo are disabled by GitHub after ~60 days without repository activity; re-enable in the Actions tab. The crawl workflow does nothing until the repo variable `CRAWL_ENABLED=true` and the secret `MUSICREC_DATABASE_URL` are set (Task 11).
- A crawl killed mid-run leaves its `ingest_runs` row `running` with zero counters (counters are written at the end); the next crawl closes it as `failed: stale…` once it is > 2 h old. Stored tracks are safe (each committed on its own).
- Editor "Import 'fastapi' could not be resolved": the editor picked an empty root `.venv/` (made by the user with `python -m venv`; deleted 2026-12-13 at the user's request). Don't create a venv at the repo root. The project environment is **`backend/.venv`**. In VS Code: Ctrl+Shift+P → "Python: Select Interpreter" → `backend\.venv\Scripts\python.exe`. A local, git-ignored `.vscode/settings.json` sets it as the default and adds `backend` to `python.analysis.extraPaths` so `from app...` resolves.
- Tempo octave errors are normal: the live test read "Bohemian Rhapsody" (ballad ≈72 BPM) as 143.6 BPM.
- **Local catalog:** 308 tracks in the dev DB `musicrec` (288 from the Task 7 seed + 20 from a verification crawl on 2026-12-14, which also closed the stale run 3 and deleted 8 orphaned previews). Throughput on an idle PC: 5.3 s/track with 4 workers. The `raw` JSON keys are `key`, `mode`, `tempo_bpm`, `genre_top3`, `key_clarity`, `dynamic_range_db`, `n_windows`, `clap_chunks`, … Long crawls started from a Claude Code session die with the session: run big seeds from your own terminal. `feature_stats` holds the stats for these 308 songs (2026-12-15).
- **pgAdmin / DB tools:** this project's DB is the Docker container on **port 5435**, database **`musicrec`** (user/password `musicrec`, local only). Port 5432 is a separate Postgres installed on Windows; it has an unrelated, empty `music_rec` database that this project never uses.
- Docker Desktop auto-starts other projects' containers on ports 5433/5434 (`mre-db`, `infra-db-1`). Leave them alone; ours is 5435.

## How to run
```bash
# 1. Database (Docker Desktop must be running)
docker compose up -d --wait db            # Postgres 16 + pgvector on localhost:5435

# 2. Backend
cd backend
cp .env.example .env                      # optional; defaults work locally
uv sync                                   # install exact locked deps into backend/.venv
uv run alembic upgrade head               # create/upgrade the schema in the dev DB
uv run python -m app.worker stats         # after 0005 on a DB with songs: recompute stats (halfvec CLAP)
uv run python scripts/precision_check.py simulate   # would 16-bit storage change rankings? (Task 8c)
uv run uvicorn app.main:app --reload      # http://127.0.0.1:8000/api/health  ·  /api/ready  ·  docs: /docs
# API (Task 9): GET /api/search?q=  ·  POST /api/analyze/itunes/{id}  ·  POST /api/analyze/upload (file)
#               GET /api/recommendations?track_id=|analysis_id=&groups=timbre,clap&k=10  ·  POST /api/tracks/{id}/preview
# Production (Task 11): ONE uvicorn worker (in-memory cache/limits) + --proxy-headers
uv run python -m app.worker crawl --limit 50 --dry-run   # which songs would be fetched
uv run python -m app.worker crawl --limit 50             # grow the local catalog (4 parallel downloads)
uv run python -m app.worker stats                        # recompute z-score stats (feature_stats); a crawl that adds songs does it too
uv run python -m app.worker evict --dry-run              # which least recently used songs would go above the cap (MUSICREC_CATALOG_CAP)

# 3. Quality checks (same as CI)
uv run pytest -m slow                     # live tests: iTunes, CLAP model, full ingest (real network)
uv run pytest                             # unit + DB tests (DB tests auto-create musicrec_test; skipped if no Postgres)
uv run alembic check                      # models vs DB drift check
uv run ruff check . && uv run ruff format --check .
```

## Hand-offs waiting on the user
- [x] `git push -u origin main` (done 2026-12-11)
- [ ] **Deferred minors from the Task 9 final review** (decide which to do, maybe with Task 10/11):
  - JSON 413 has no CORS headers (BodyLimitMiddleware wraps CORS; dev only, production is same-origin)
  - unhandled exceptions → plain-text 500; ffmpeg/ffprobe `TimeoutExpired` not mapped to `bad_audio`
  - dead duplicate setting `max_upload_mb` (the API uses `upload_max_mb`; `.env.example` sets the dead one)
  - `catalog_version` ignores `feature_stats.computed_at` (a manual `stats` run isn't picked up until the next crawl)
  - stale `analyze_upload` docstring (mentions `max_body_size`)
  - two concurrent requests for the same new song both analyse it (single-flight would save one)
  - uploads with many channels can use ~1.5 GB per window (reject > 8 channels)
  - warm-up temp file isn't matched by the orphan sweep; the sweep never runs on the API host
  - `preview_is_live` treats 403 as gone, the client treats Apple 403 as throttling
  - `_stored()` 500 if a song is evicted mid-request; `rules._fold` duplicates `originals._fold`
- [ ] **Deferred minors from the 8b final review** (decide which to do, maybe with Task 9):
  1. a charting song stored under another release id isn't marked charted (match by `song_key` too);
  2. ~~`python -m app.worker evict` doesn't refresh stats~~ **done 2026-12-15 (user):** it now refreshes them when stale, after a real run only (`evict_now`);
  3. ~~`register_artists` keeps a joint-credit name~~ **won't do (user, 2026-12-15):** keep joint names as Apple gives them;
  4. ~~"(Original Mix)" rejected~~ **done 2026-12-15 (user):** the exact label "Original Mix" is no longer a marker ("Original Club Mix" and "Original Mix Instrumental" still are);
  5. ~~cooldown checked by id only~~ **done 2026-12-15 (user):** a back-catalog song is skipped if *any* of its release ids is evicted or backing off;
  6. ~~backfill error aborts the crawl~~ **done 2026-12-15 (user):** it is logged (`backfill_failed`) and the crawl carries on; old rows are retried next crawl;
  7. backing-off release ids use up run slots before `_merge` drops them: **won't do (user, 2026-12-15)**;
  8. ~~artists of rejected chart songs registered~~ **done 2026-12-15 (user):** only artists of chart songs that pass the originals filter are registered.
  1. ~~charting song stored under another release id not marked~~ **done 2026-12-15 (user):** `mark_charted` also marks stored songs whose `song_key` matches a chart song (the album copy is protected while the single charts).
- [x] Task 8b merged into `main` via PR #1 (merge commit `faaf158`, 2026-12-15); CI green on the PR; local `main` synced, 385 tests pass. From now on, commits and PRs carry no Claude co-author line (user). `main`'s history was rewritten the same day to strip the line from all 41 old commits (messages only: files, authors and dates unchanged) and force-pushed: the merge is now `90f7c8d`; pre-rewrite copy in local branch `backup/main-before-rewrite`. The merged branch was deleted on GitHub; PR #1 keeps its original commits (GitHub doesn't allow editing them), left as is (user).
- [ ] (Task 11) Create Hugging Face + Supabase accounts and tokens
- [ ] (Task 11) Repo secret `MUSICREC_DATABASE_URL` (Supabase direct/session connection) + repo variable `CRAWL_ENABLED=true` to switch on the 6-hourly crawl
