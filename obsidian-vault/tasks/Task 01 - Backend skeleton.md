---
tags: [task]
task: 1
status: done
date: 2026-12-11
commits: [f987dc4]
tests: 8 passed
---
# Task 01 · Backend skeleton

> [[Task Log]] · ← [[Task 00 - Docs and repo bootstrap]] · next → [[Task 02 - Database schema]]

## Goal
A runnable, testable FastAPI app with configuration, logging, a health check, lint and tests, CI, and a local Postgres + pgvector in Docker. Nothing ML yet, but every later task plugs into this.

## What was built
| File | Purpose |
|---|---|
| `backend/pyproject.toml`, `uv.lock` | uv project `musicrec`; every transitive dependency pinned |
| `app/main.py` | `create_app(settings)` factory + `lifespan` (startup/shutdown hook) |
| `app/core/config.py` | `Settings` (pydantic-settings, env prefix `MUSICREC_`) |
| `app/core/logging.py` | JSON-lines formatter (stdlib, ~20 lines) |
| `app/api/routes/health.py` | `GET /api/health` → `{"status":"ok","version":…}` |
| `docker-compose.yml` | `pgvector/pgvector:pg16` on host port **5435**, volume + healthcheck |
| `.github/workflows/ci.yml` | ruff + pytest on every push, `uv sync --locked` |

## Concepts
- [[FastAPI Internals]]: Uvicorn (server) → ASGI → FastAPI (framework); the single-threaded event loop, and why CPU work must never run in `async def`.
- [[Configuration and Secrets]]: 12-factor config from the environment, validated at startup (fail fast).
- [[Structured Logging]]: an event name + context as one JSON line, so logs can be filtered by machines.
- [[Docker Compose for Local Dev]]: images vs containers, ports, volumes, healthchecks, dev/prod parity.
- [[CI with GitHub Actions]]: every push is linted and tested; `--locked` prevents dependency drift.

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| App factory `create_app(settings)` | a global `app = FastAPI()` | tests build isolated apps with their own settings |
| `health()` is a plain `def` | `async def` | builds the habit: FastAPI runs plain `def` in a thread pool, so CPU work there can't freeze the event loop (matters from Task 5 on) |
| Settings injected via `Depends(get_settings)` | importing a global | tests pass `Settings(_env_file=None, environment="test")`, so a developer's `.env` can't change test results |
| pydantic-settings validation | reading `os.environ` by hand | `MAX_UPLOAD_MB=abc` crashes at startup with a clear message (4 parameterised tests) |
| Logging = stdlib + own `JsonFormatter` | structlog / loguru | one less dependency to maintain forever |
| Postgres in Docker, same engine as production | SQLite locally | SQLite-in-dev, Postgres-in-prod is a classic source of "works on my machine" bugs |
| `uv.lock` + `uv sync --locked` in CI | `pip install` of ranges | reproducible installs; CI fails if the lock and `pyproject.toml` disagree |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | Port 5432/5433/5434 already taken | a local Postgres on 5432; Docker Desktop auto-started other projects' DBs (`mre-db`, `infra-db-1`) on 5433/5434 | ours on **5435**; the others left alone | check what's running before picking ports; don't touch other projects' containers |
| 2 | TOML parse error "at line 1, column 1" in `pyproject.toml` | Windows PowerShell 5.1 `Set-Content -Encoding utf8` writes a **BOM** (`EF BB BF`) | stripped the 3 bytes; CLAUDE.md rule: never write files with `Set-Content` | invisible bytes are real bytes; an error at 1:1 often means encoding |
| 3 | Deprecation warning from the TestClient | the newest Starlette wants `httpx2` as its test-client backend | checked FastAPI's docs, then added `httpx2` (dev group) | read current docs before "fixing" a warning |

## Verification
- 8 tests pass; ruff clean.
- The live server returned `{"status":"ok","version":"0.1.0","environment":"local"}`; `/docs` loads; startup logs as one JSON line.
- pgvector 0.8.7 in the container computed a cosine distance (0.00854) matching the hand calculation.

## Connects to
- [[Task Log]]
- [[FastAPI Internals]]
- [[Configuration and Secrets]]
- [[Structured Logging]]
- [[Docker Compose for Local Dev]]
- [[CI with GitHub Actions]]
