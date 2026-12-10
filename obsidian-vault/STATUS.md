# STATUS: single source of truth

> **Read this first in every session.** Updated after every task.
> Related: [[PROJECT_IDEA]] · [[ENGINEERING_GUIDE]] · [[MENTOR]] · [[specs/2026-12-10-music-recsys-design|Design spec]]

**Last updated:** 2026-12-11
**Current task:** Task 0 done. Waiting for the user to push, then for their go-ahead on Task 1.
**Working agreement:** one task at a time; explain before and after; stop for go-ahead; extra depth on ML/DB/backend.

## Task list
| # | Task | Status |
|---|---|---|
| 0 | Docs + repo bootstrap (git, .gitignore, CLAUDE.md, vault, spec) | ✅ done (push pending: user) |
| 1 | Backend skeleton: uv, FastAPI, config, logging, /api/health, pytest/ruff, docker-compose Postgres+pgvector | ⏭ next |
| 2 | DB schema: SQLAlchemy 2.0 models + Alembic + pgvector | ⬜ |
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
| 2026-12-11 | Docs-sync hook (`.claude/hooks/docs_sync_check.py`, wired in `.claude/settings.json`): blocks turn end / commits that change code without updating `.md` docs | user: "update every md file on any future change" |

## Environment
Windows 11 · Python 3.11.9 · uv 0.12 · Node 24 · Docker 29 · ffmpeg 9.1 · git (no `gh` CLI)

## How to run
_Nothing runnable yet. Filled in from Task 1._

## Hand-offs waiting on the user
- [ ] `git push -u origin main` (needs GitHub login)
- [ ] (Task 11) Create Hugging Face + Supabase accounts and tokens
