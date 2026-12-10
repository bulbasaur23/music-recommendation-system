# STATUS: single source of truth

> **Read this first in every session.** Updated after every task.
> Related: [[PROJECT_IDEA]] · [[ENGINEERING_GUIDE]] · [[MENTOR]] · [[specs/2026-12-10-music-recsys-design|Design spec]]

**Last updated:** 2026-12-11
**Current task:** Task 1 done (backend skeleton). Waiting for the user's go-ahead on Task 2 (DB schema).
**Working agreement:** one task at a time; explain before and after; stop for go-ahead; extra depth on ML/DB/backend.

## Task list
| # | Task | Status |
|---|---|---|
| 0 | Docs + repo bootstrap (git, .gitignore, CLAUDE.md, vault, spec) | ✅ done (pushed) |
| 1 | Backend skeleton: uv, FastAPI, config, logging, /api/health, pytest/ruff, docker-compose Postgres+pgvector | ✅ done |
| 2 | DB schema: SQLAlchemy 2.0 models + Alembic + pgvector | ⏭ next |
| 3 | iTunes client: search/lookup/RSS/preview download, rate limiter, retries, respx tests | ⬜ |
| 4 | librosa features: timbre/rhythm/harmony/dynamics + windowing; synthetic-audio tests | ⬜ |
| 5 | CLAP embedder + zero-shot genre | ⬜ |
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
| 2026-12-11 | Docs-sync hook (`.claude/hooks/docs_sync_check.py`, wired in `.claude/settings.json`): blocks turn end / commits that change code without updating `.md` docs | user: "update every md file on any future change" |

## Environment
Windows 11 · Python 3.11.9 · uv 0.12 · Node 24 · Docker 29 (Docker Desktop, start it manually) · ffmpeg 9.1 · git (no `gh` CLI)

**Gotchas on this machine**
- Windows PowerShell 5.1 `Set-Content -Encoding utf8` writes a **BOM**, which breaks `pyproject.toml`. Edit files with the editor tools or bash `sed`, not PowerShell `Set-Content`.
- Docker Desktop auto-starts other projects' containers on ports 5433/5434 (`mre-db`, `infra-db-1`). Leave them alone; ours is 5435.

## How to run
```bash
# 1. Database (Docker Desktop must be running)
docker compose up -d --wait db            # Postgres 16 + pgvector on localhost:5435

# 2. Backend
cd backend
cp .env.example .env                      # optional; defaults work locally
uv sync                                   # install exact locked deps into backend/.venv
uv run uvicorn app.main:app --reload      # http://127.0.0.1:8000/api/health  ·  docs: /docs

# 3. Quality checks (same as CI)
uv run pytest                             # fast tests (slow ones: uv run pytest -m slow)
uv run ruff check . && uv run ruff format --check .
```

## Hand-offs waiting on the user
- [x] `git push -u origin main` (done 2026-12-11)
- [ ] (Task 11) Create Hugging Face + Supabase accounts and tokens
