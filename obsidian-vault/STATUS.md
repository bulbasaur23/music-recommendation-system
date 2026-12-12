---
tags: [hub]
---
# STATUS: single source of truth

> **Read this first in every session.** Updated after every task.
> Related: [[PROJECT_IDEA]] · [[ENGINEERING_GUIDE]] · [[MENTOR]] · [[Concept Map]] · [[specs/2026-12-10-music-recsys-design|Design spec]]

**Last updated:** 2026-12-12
**Current task:** Task 4 done (librosa features). Waiting for the user's go-ahead on Task 5 (CLAP embedder + zero-shot genre).
**Working agreement:** one task at a time; explain before and after; stop for go-ahead; extra depth on ML/DB/backend.

## Task list
| # | Task | Status |
|---|---|---|
| 0 | Docs + repo bootstrap (git, .gitignore, CLAUDE.md, vault, spec) | ✅ done (pushed) |
| 1 | Backend skeleton: uv, FastAPI, config, logging, /api/health, pytest/ruff, docker-compose Postgres+pgvector | ✅ done |
| 2 | DB schema: SQLAlchemy 2.0 models + Alembic + pgvector | ✅ done |
| 3 | iTunes client: search/lookup/RSS/preview download, rate limiter, retries, respx tests | ✅ done |
| 4 | librosa features: timbre/rhythm/harmony/dynamics + windowing; synthetic-audio tests | ✅ done |
| 5 | CLAP embedder + zero-shot genre | ⏭ next |
| 6 | Ingestion pipeline: fetch → extract → store → delete audio (idempotent) | ⬜ |
| 7 | Worker CLI + GitHub Actions cron; seed ~300 tracks locally | ⬜ |
| 8 | Similarity engine: normalisation stats, in-memory index, toggle-aware kNN | ⬜ |
| 9 | API endpoints: search, ingest, recommendations, analyze/upload, Error path | ⬜ |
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
| 2026-12-10 | CLAP model `laion/larger_clap_music` via transformers (confirm in Task 5) | music-specific CLAP |
| 2026-12-10 | Uploads analysed in 30 s windows (≤4 on CPU), averaged | fair comparison with 30 s previews |
| 2026-12-10 | kNN = brute-force numpy cosine over enabled groups, in memory | exact; toggles change the vector each query; fast to ~100k |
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
| 2026-12-12 | Obsidian knowledge graph: all 41 concepts have notes (17 written, 24 planned stubs with summary + links); frontmatter `tags/track/task/status`; every note ends with "Connects to"; hub note `Concept Map` (Mermaid diagrams + generated index); graph colour groups per track in `obsidian-vault/.obsidian/graph.json` (local, git-ignored) | user: "add graph in Obsidian to show connections and note down all the concepts" |
| 2026-12-11 | Docs-sync hook (`.claude/hooks/docs_sync_check.py`, wired in `.claude/settings.json`): blocks turn end / commits that change code without updating `.md` docs | user: "update every md file on any future change" |

## Environment
Windows 11 · Python 3.11.9 · uv 0.12 · Node 24 · Docker 29 (Docker Desktop, start it manually) · ffmpeg 9.1 · git (no `gh` CLI)

**Gotchas on this machine**
- Windows PowerShell 5.1 `Set-Content -Encoding utf8` writes a **BOM**, which breaks `pyproject.toml`. Edit files with the editor tools or bash `sed`, not PowerShell `Set-Content`.
- Docker Desktop does not stay running between sessions: start it (`"$LOCALAPPDATA/Programs/DockerDesktop/Docker Desktop.exe"`), then `docker compose up -d --wait db`.
- Apple's CDN downloads a 1 MB preview in ~2.5–10 s here (network-bound). The Task 7 worker should download in parallel (downloads aren't rate-limited; API calls are).
- pgvector-python returns `list[float]` (not numpy) from SQLAlchemy; values are float32-rounded.
- librosa uses numba JIT: the **first** feature extraction in a fresh process takes ~3.5 s (≈30 s the very first time ever, while numba builds its cache); afterwards ≈0.35 s per 30 s window. Task 9 should warm up at app startup.
- ffmpeg/ffprobe must be on PATH (installed here; CI installs it via apt; the Task 11 Docker image must include it).
- Tempo octave errors are normal: the live test read "Bohemian Rhapsody" (ballad ≈72 BPM) as 143.6 BPM.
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
uv run uvicorn app.main:app --reload      # http://127.0.0.1:8000/api/health  ·  /api/ready  ·  docs: /docs

# 3. Quality checks (same as CI)
uv run pytest -m slow                     # live iTunes smoke tests (real network)
uv run pytest                             # unit + DB tests (DB tests auto-create musicrec_test; skipped if no Postgres)
uv run alembic check                      # models vs DB drift check
uv run ruff check . && uv run ruff format --check .
```

## Hand-offs waiting on the user
- [x] `git push -u origin main` (done 2026-12-11)
- [ ] (Task 11) Create Hugging Face + Supabase accounts and tokens
