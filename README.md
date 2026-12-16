# Music Recommendation System

Upload a song or search for one, and get songs that **sound** similar: timbre, rhythm, harmony, dynamics, genre and overall vibe, with on/off filters for each.

**Stack:** FastAPI · React · PostgreSQL + pgvector · librosa · CLAP · kNN · Hugging Face Spaces · GitHub Actions

> 🚧 Work in progress. See [`obsidian-vault/STATUS.md`](obsidian-vault/STATUS.md) for current progress and [`obsidian-vault/PROJECT_IDEA.md`](obsidian-vault/PROJECT_IDEA.md) for the idea.

## API
| Endpoint | What it does |
|---|---|
| `GET /api/search?q=` | catalog matches (fuzzy), iTunes when the catalog has fewer than 5; 404 when neither has it |
| `POST /api/analyze/itunes/{id}` | analyse an iTunes song: stored if it fits the catalog (English originals), otherwise kept in memory for an hour |
| `POST /api/analyze/upload` | analyse an uploaded file (≤ 25 MB); never stored, deleted after analysis |
| `GET /api/recommendations` | `track_id` or `analysis_id`, `groups=` switches, `k` 1–50; scores with a per-group breakdown |
| `POST /api/tracks/{id}/preview` | repair a preview link that stopped playing |

Errors share one shape: `{"error": "<code>", "message": "<text>"}`. Analyses run one at a time (up to 3 waiting, then 503 `busy`), 5 per minute per visitor; iTunes searches and lookups are capped at 10 per minute per visitor (Apple allows the whole server about 20).

## Run locally
```bash
docker compose up -d --wait db                 # Postgres 16 + pgvector (localhost:5435)
cd backend && uv sync
uv run alembic upgrade head                    # create the schema
uv run uvicorn app.main:app --reload           # http://127.0.0.1:8000/api/health · API docs at /docs
uv run python -m app.worker crawl --limit 50  # grow the catalog: new releases → US/UK charts → back catalog (audio deleted)
uv run python -m app.worker evict --dry-run   # preview which least recently used songs would go above the cap
uv run python -m app.worker stats             # recompute the normalisation stats (a crawl also does it)
uv run pytest                                  # tests
```
Requires Docker Desktop, Python 3.11, [uv](https://docs.astral.sh/uv/) and [ffmpeg](https://ffmpeg.org/) on PATH (decodes iTunes AAC previews and uploads). Slow tests (real iTunes calls + the CLAP model): `uv run pytest -m slow`. The first run downloads the CLAP model (`laion/clap-htsat-fused`, ~0.6 GB) into the Hugging Face cache; PyTorch is installed CPU-only. Python is pinned to 3.11 (`backend/.python-version`).

**Audio policy:** this project never stores, serves or commits audio. iTunes previews are analysed in temporary files and deleted immediately; only numerical features are kept.
