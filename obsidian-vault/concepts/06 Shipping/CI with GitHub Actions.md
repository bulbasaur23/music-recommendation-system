---
tags: [concept, track/shipping]
track: shipping
task: 1
status: written
---
# CI with GitHub Actions

> Track 6: Shipping · Back to [[MENTOR]] · [[Concept Map]] · Used since Task 1 (`.github/workflows/ci.yml`), extended in Task 2
> 📒 Learned in: [[Task 01 - Backend skeleton]]

## What CI is
**Continuous Integration**: every push is automatically built and tested on a clean machine. It answers "does `main` still work?" *before* anyone finds out the hard way, and it removes "works on my machine".

## Our workflow, step by step
```yaml
on: push (main) / pull_request
services: postgres (pgvector/pgvector:pg16)   ← a real DB for integration tests
steps:
  checkout → setup-uv (cached) → uv sync --locked
  ruff check + ruff format --check            ← style and likely bugs
  alembic upgrade head && alembic check       ← migrations apply + no model/DB drift
  pytest                                      ← unit + DB tests (live tests excluded)
```
- `uv sync --locked` **fails** if `uv.lock` disagrees with `pyproject.toml`, so CI installs exactly what you tested locally.
- **Service containers** give each run its own throwaway Postgres, the same image as local dev ([[Docker Compose for Local Dev]]).
- `CI=true` makes DB tests **fail instead of skip** if Postgres is unreachable ([[Testing with Mocks]]).
- Live iTunes tests stay **out** of CI: they depend on Apple and the network, and CI must be deterministic.

## Results so far
Commits `f987dc4` and `9d6d911` both passed on GitHub (checked via the Actions API).

## Coming later
- Task 7: a second workflow on a **cron schedule** runs the crawl worker ([[Background Jobs and Schedulers]]).
- Task 11: build the Docker image and deploy ([[Docker and Multi-stage Builds]], [[Deploying on Hugging Face Spaces]]).

## Exercise
Open the repo's **Actions** tab, open the latest run and expand each step. How long does `uv sync` take with and without the cache?

## Connects to
- [[Alembic Migrations]] · [[Relational Modelling]] (drift check)
- [[Testing with Mocks]] (the test pyramid CI runs)
- [[Docker Compose for Local Dev]] (same Postgres image)
- [[Configuration and Secrets]] (env vars in the workflow; repo secrets later)
