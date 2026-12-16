# CLAUDE.md — Music Recommendation System

## Start here (every session, especially after context compaction)
1. Read `obsidian-vault/STATUS.md`: the current task, what's done, what's next, and the decisions log. The story of each finished task (decisions with alternatives, errors and fixes) is in `obsidian-vault/tasks/` (hub: `Task Log.md`).
2. The approved design is `obsidian-vault/specs/2026-12-10-music-recsys-design.md`.
3. Engineering standards are `obsidian-vault/ENGINEERING_GUIDE.md`. Follow them.

## Working agreement with the user
- One task at a time from the task list in STATUS.md.
- **Before** each task, explain what will be done and every decision and concept. **After** it, explain what was built and why, and what was learned.
- Extra depth on ML/DL, database and backend concepts (maths + intuition).
- After each task: update `STATUS.md`, fill in the task's note `obsidian-vault/tasks/Task NN - <name>.md` (Goal · What was built · Concepts · Decisions and their logic (with alternatives) · Errors and problems faced (symptom → root cause → fix → lesson, including errors hit while running code) · Verification) and its row in `Task Log.md`, add or extend notes in `obsidian-vault/concepts/`, commit, then **stop and wait for the user's go-ahead**.
- Concept notes (Obsidian graph): start from `obsidian-vault/templates/Concept Template.md`; put the note in its track folder (`concepts/00 Start here`, `01 Audio`, `02 Deep learning`, `03 Similarity`, `04 Backend`, `05 Databases`, `06 Shipping`); frontmatter `tags: [concept, track/<track>]`, `track`, `task`, `status: planned|written`; a header line linking its task note (`📒 Learned in:` / `📌 Planned for:`); sections end with `## Exercise` then `## Connects to` (always last). When a task lands, flip its planned notes to `written` (and the header to 📒) and deepen them; add new concepts to `obsidian-vault/Concept Map.md` (index table, diagram, counts). Tracks: foundations, audio, deep-learning, similarity, backend, database, shipping.

## Docs stay in sync (user rule, enforced by a hook)
Whenever anything in the project changes, update **every** affected markdown file in the same change: `STATUS.md` (always), `CLAUDE.md`, `README.md`, `PROJECT_IDEA.md`, `ENGINEERING_GUIDE.md`, `MENTOR.md`, `concepts/*.md`, `specs/*`.
`.claude/hooks/docs_sync_check.py` enforces it in two places. It blocks the end of a turn when code changed but no `.md` did, and it denies a `git commit` that stages code without any `.md`.

## Hard rules
- Never store or commit audio. Previews and uploads go to temp files (`musicrec-*.m4a`) that are deleted in `finally`; a hard-killed process can't run `finally`, so every crawl first runs `sweep_orphaned_previews()` (deletes ours older than 1 h).
- Secrets live only in `.env` (git-ignored) or in host secret stores.
- The iTunes API is rate-limited (~20 req/min); always go through `ItunesClient` (token bucket + retries). Audio only via `with client.download_preview(url) as path:`.
- Anything time/random/network-dependent takes injectable `clock`/`sleep`/`rand`/`http` so tests stay fast and deterministic.
- CPU-heavy work (librosa, CLAP, numpy) never runs inside `async def`; use plain `def` endpoints or `run_in_threadpool`.
- Audio is decoded only through `app/audio/loading.py` (ffmpeg, which must be on PATH). Downmix by averaging channels, never ffmpeg `-ac 1` (+3 dB bug). Changing any feature maths (or the CLAP model/revision) means bumping `FEATURE_VERSION`.
- CLAP: never import torch/transformers at module level outside `app/audio/clap_hf.py`; the model (`laion/clap-htsat-fused`, safetensors) revision stays a pinned commit hash; never use `laion/larger_clap_music` (broken on the Hub); before adopting any new checkpoint, run the semantic sanity test (`test_text_and_audio_share_one_space`); torch comes only from the PyTorch CPU index (`[tool.uv.sources]` in `pyproject.toml`).
- Catalog writes go through `Ingestor` (`app/ingest/pipeline.py`): upserts (`ON CONFLICT`), track + features in one transaction, no DB connection held during download/analysis. Only `EXPECTED_FAILURES` may be swallowed per track. `ItunesUnavailableError` (retries exhausted = unreachable) never creates a `failed_ingests` backoff, and 5 in a row abort the run (circuit breaker).
- The catalog's size changes only through the crawl (`app/worker/crawl.py`: new releases → charts → back catalog under one `limit`, with `chart_share` of it kept for chart songs) and eviction (`app/worker/evict.py`: least recently used above 95% of `catalog_cap`, down to 90%). Never bulk-delete tracks by hand: eviction records `evicted_tracks` (180-day back-catalog cooldown) and keeps protected songs (charted ≤14 d, released ≤90 d, user-added ≤30 d, famous artists' top 10). Only English-language music: US + UK store charts, `CHART_GENRES`, non-Latin-script titles rejected.
- Threads never share a DB connection or session (one session per call via `sessionmaker`); CPU-bound analysis is wrapped in `serialized()` (one at a time), only downloads run in parallel. The crawl takes the Postgres advisory lock (`advisory_lock()`) on a dedicated AUTOCOMMIT connection; the worker needs a direct/session-mode DB connection, never a transaction-mode pooler.
- GitHub Actions: pass workflow inputs to scripts through `env:` variables, never `${{ }}` inside `run:`.
- Schema changes only via new Alembic migrations (never edit an applied one); wrap constraint names in `op.f()`.
- `track_features.clap` is `halfvec` (16-bit, Task 8c); the other five groups stay `vector` (float32: their values fall outside float16's range). Before changing any vector's storage precision, run `scripts/precision_check.py` (`simulate`, or `snapshot` + `compare`) against the written pass mark, and recompute stats afterwards.
- Don't write files with PowerShell 5.1 `Set-Content` (it adds a BOM that breaks TOML). Use the editor tools or bash.

## Commands
`docker compose up -d --wait db` · `cd backend && uv run alembic upgrade head` · `uv run uvicorn app.main:app --reload` · `uv run python -m app.worker crawl --limit 50` · `uv run python -m app.worker stats` · `uv run python -m app.worker evict --dry-run` · `uv run pytest` · `uv run ruff check . && uv run ruff format --check .`

## Layout (grows as tasks land)
- `backend/`: FastAPI app, ML pipeline, worker (Python 3.11 pinned in `.python-version`, uv project `musicrec`)
  - `app/main.py`: `create_app(settings)` factory + lifespan; `app/core/config.py`: `Settings` (env prefix `MUSICREC_`)
  - `app/core/logging.py`: JSON logs; `app/api/routes/`: one router per area (`/api/health`, `/api/ready`); `app/api/deps.py`: `get_db`, `get_engine`
  - `app/db/`: `base.py` (Base + naming convention + `include_object`), `models.py` (Track, TrackFeatures, FeatureStats, IngestRun, FailedIngest), `session.py` (engine, `session_scope`)
  - `app/itunes/`: `client.py` (ItunesClient: search, lookup, top_song_ids, download_preview), `rate_limiter.py` (TokenBucket), `retry.py` (RetryPolicy), `models.py` (ItunesTrack, ItunesAlbum, `clean_text`), `genres.py` (SEED_GENRES = CLAP genre labels, never change without a FEATURE_VERSION bump; CHART_GENRES = the 15 English-language genres the crawl reads), `famous_artists.py` (curated FAMOUS_ARTISTS, 150)
  - `migrations/`: Alembic (`env.py` reads URL from Settings; hand-written `versions/0001_initial_schema.py`)
  - `tests/`: pytest. `conftest.py`: isolated app per test; `db_engine`/`db` fixtures (test DB `musicrec_test`, rollback per test); `audio_signals.py`: synthetic tones/chords/click tracks with known answers; `-m slow` = live network tests
  - `app/audio/`: `loading.py` (ffmpeg `probe`/`decode`, mono 22,050 Hz), `windowing.py` (`plan_windows`), `features.py` (`extract_features`, `FEATURE_NAMES`, `FEATURE_DIMS`, `FEATURE_VERSION`), `keys.py` (Krumhansl-Schmuckler), `analyze.py` (`analyze_file(path, embedder=)`, `GROUP_DIMS`), `errors.py`, `clap.py` (`ClapEmbedder`, `ClapBackend` protocol, `chunk_audio`), `clap_hf.py` (real torch backend, imported lazily), `genre_prompts.py` (18 genres × 3 prompts)
  - `app/ingest/pipeline.py`: `Ingestor` (`ingest_track`, `ingest_by_id`, `ingest_many`), `Outcome`, `validate_features`, `make_analyzer(embedder)` (wrapped in `serialized`), `record_failure` (backoff in `failed_ingests`), `ingest_many(workers=N)`, `EXPECTED_FAILURES`; tests: `test_ingest_pipeline.py` (fakes + test DB), `test_ingest_e2e.py` (real download/ffmpeg, mocked HTTP), `test_ingest_live.py` (slow); `conftest.db_session_factory` = sessionmaker joined to the rolled-back test transaction
  - `app/worker/`: `__main__.py` (CLI `python -m app.worker crawl --limit N [--workers] [--genres] [--dry-run] [--trigger cron]`, `python -m app.worker stats`, `python -m app.worker evict [--dry-run]`), `crawl.py` (`crawl`, `advisory_lock`, `close_stale_runs`, `excluded_ids`, `round_robin`, `catalog_keys`, `blocked_ids`, `database_size_bytes`), `planner.py` (`CatalogSource`, `PlanSettings`, `RequestBudget`, `plan_releases`, `plan_catalog`, `TopSong`, `apply_ranks`), `originals.py` (originals-only filter: `track_rejection`, `pick_originals`, `album_is_original`, `is_by_artist`, `is_latin_script`), `artists.py` (`sync_famous`, `register_artists`, `backfill_track_artists`, `mark_charted`), `evict.py` (`evict`, `EvictSettings`, `EvictionReport`); tests `test_worker_crawl.py` (`committing_sessions` fixture for threaded tests: real commits + TRUNCATE); shared fakes in `tests/ingest_fakes.py`, fixtures `itunes`/`analyzer`/`ingestor` in `conftest.py`
  - `app/similarity/`:
    - `stats.py`: `GroupStats`, `compute_stats`, `recompute_stats` → `feature_stats` upsert, `stats_are_stale`/`refresh_stats_if_stale` (every crawl ends with it, even a failed one);
    - `catalog.py`: `load_catalog` (current `FEATURE_VERSION` only), `song_key` (drops a bracket/" - " suffix only if all of it is a release marker);
    - `index.py`: `SimilarityIndex` (immutable; z-score → unit length per group; score = mean cosine over the enabled groups; breakdown of all 6 groups; skips the query and its duplicate releases), `build_index(sessions)`, `TrackNotIndexedError`;
    - tests: `test_similarity_index.py` (no DB), `test_similarity_store.py`.
  - `migrations/versions/0002_failed_ingests.py`: `failed_ingests` (attempts, `next_retry_at`); `0003`/`0004`: artists, eviction, rank owner (8b); `0005_clap_halfvec.py`: CLAP as `halfvec` (8c)
  - `scripts/precision_check.py`: does lower storage precision change top-10 rankings? (`simulate` / `snapshot` / `compare`)
- `.github/workflows/crawl.yml`: catalog crawl every 6 h + manual; runs only if repo variable `CRAWL_ENABLED=true` and secret `MUSICREC_DATABASE_URL` exist (Task 11); caches the HF model by revision; `HF_HUB_OFFLINE=1` on cache hit
- `docker-compose.yml`: local Postgres 16 + pgvector on **localhost:5435**
- `.github/workflows/ci.yml`: ruff, `alembic upgrade head && alembic check`, pytest (pgvector service container) on push
- `frontend/`: React + Vite + TS
- `obsidian-vault/`: project notes (an Obsidian vault). Hubs at the top (`Home`, `STATUS`, `Task Log`, `Concept Map`, `MENTOR`, `PROJECT_IDEA`, `ENGINEERING_GUIDE`); `tasks/` (Task 00–12); `concepts/<NN track>/`; `specs/`; `templates/` (Task, Concept). Wikilinks resolve by note name, so keep note names unique.
