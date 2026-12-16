---
tags: [concept, track/backend]
track: backend
task: 1
status: written
---
# Configuration and Secrets

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 1 (`backend/app/core/config.py`)
> 📒 Learned in: [[Task 01 - Backend skeleton]]

## The 12-factor rule
> Store config in the **environment**, not in code. (12factor.net, factor III)

Config = anything that differs between deployments: the DB URL, API keys, log level, limits.
The same code runs locally, in CI and in production. Only the environment variables change.

## How it works here
```
defaults in Settings class  <  .env file (local only)  <  real environment variables
```
(later sources win). Every variable is prefixed `MUSICREC_` so it can't collide with other tools' variables.

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MUSICREC_", env_file=".env")
    upload_max_mb: int = Field(default=25, gt=0, le=100)
```
`MUSICREC_UPLOAD_MAX_MB="10"` (env vars are *always strings*) is **parsed** to `int 10` and **validated** (`0 < x ≤ 100`).

## Fail fast
`MUSICREC_UPLOAD_MAX_MB=abc` raises a `ValidationError` **at startup**. Compare that with a plain `os.getenv`: you'd get the string `"abc"` and a crash an hour later in the middle of an upload. Tested in `tests/test_config.py`.

**One name per setting.** Task 1 added `max_upload_mb` for uploads; Task 9 added `upload_max_mb` and used that one, so for a while `.env.example` set a setting nothing read: changing it did nothing, silently. The Task 9 review caught it, the old name was deleted, and a test checks it stays gone. A dead setting is worse than none, because it looks like it works.

## Secrets
- Locally: `backend/.env` (git-ignored). `.env.example` documents every variable with no real values, and *is* committed.
- Production: the HF Space "Secrets" settings and GitHub Actions secrets. They're injected as env vars, so the code doesn't change.
- Never log settings objects wholesale; they may contain passwords.

## `@lru_cache` on `get_settings()`
Parsing env vars and `.env` on every request would be wasteful, so the result is cached once per process. Tests bypass the cache by building `Settings(...)` directly.

## Exercise
Run `MUSICREC_ENVIRONMENT=staging uv run uvicorn app.main:app` and read the error. Then add a new setting `default_k: int = 10` with a validator `ge=1, le=50`.

## Connects to
- [[FastAPI Internals]]
- [[Alembic Migrations]]
- [[CI with GitHub Actions]]
- [[Deploying on Hugging Face Spaces]]
- [[Structured Logging]]
