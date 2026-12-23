# Music Recommendation System

Upload a song or search for one, and get songs that **sound** similar: timbre, rhythm, harmony, dynamics, genre and overall vibe, with on/off filters for each.

**Stack:** FastAPI · React · PostgreSQL + pgvector (Supabase) · librosa · CLAP · kNN · Docker · Azure Container Apps · Azure Static Web Apps · GitHub Actions

> 🚧 Work in progress.

## The site (Segue)
- **The home page** shows the product working on a real catalog song: one of its ten closest matches at a time, all ten as notes on a staff (higher = more alike), then how it works as a five-step pipeline with that song's real values, the six parts in plain words, why a match matches (with both songs' pitch profiles round the circle of fifths), the song map, what's in the catalog, uploads and the limits.
- **Search**: pick a song and the box shows it; a song that isn't in the catalog yet is analysed only when you press "Analyse this song". Presets (Same vibe, Same groove, Same harmony, Everything) choose what should sound alike.
- **Search** the catalog by title or artist, or a song from iTunes, which is analysed when you pick it.
- **Upload** a file: MP3, M4A / AAC, OGG / Opus, FLAC or WAV, up to 25 MB (a WAV longer than about 2 minutes is over the limit). It is analysed and then deleted; nothing is stored, so an upload's page can't be shared.
- **Six switches** choose which parts of the sound count: timbre, rhythm, harmony, dynamics, genre and overall sound.
- **Ten matches**, closest first, each with its score and a link to the song on Apple Music. The site plays no audio.
- **The comparison sheet** opens from a match: *Why they match* (the most and least alike parts, in simple words and in musical terms), a radar of six measured traits, the 12-note pitch profile, the six part scores, the song map and a table of facts.
- **Three colour themes** (olive, cinnamon, violet), chosen in Settings.

## API
| Endpoint | What it does |
|---|---|
| `GET /api/search?q=` | catalog matches (fuzzy), iTunes when the catalog has fewer than 5; 404 when neither has it |
| `POST /api/analyze/itunes/{id}` | analyse an iTunes song: stored if it fits the catalog (English originals), otherwise kept in memory for an hour |
| `POST /api/analyze/upload` | analyse an uploaded file (≤ 25 MB); never stored, deleted after analysis |
| `GET /api/recommendations` | `track_id` or `analysis_id`, `groups=` switches, `k` 1–50; scores with a per-group breakdown, plus `query` (the catalog song asked about); every song, and the song asked about (`query_profile`), carries a `profile`: six measured traits with catalog percentiles, the 12-note pitch profile, key, top 3 genres |
| `GET /api/map` | the song map: each song's 2D position (t-SNE over all six feature groups) and its closest match, up to 3,000 songs |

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
uv run python -m app.worker map               # lay the catalog out as a 2D song map (a crawl or eviction also does it)
uv run python -m app.worker evaluate          # measure match quality on the catalog (reads only)
uv run pytest                                  # tests
```
Requires Docker Desktop, Python 3.11, [uv](https://docs.astral.sh/uv/) and [ffmpeg](https://ffmpeg.org/) on PATH (decodes iTunes AAC previews and uploads). Slow tests (real iTunes calls + the CLAP model): `uv run pytest -m slow`. The first run downloads the CLAP model (`laion/clap-htsat-fused`, ~0.6 GB) into the Hugging Face cache; PyTorch is installed CPU-only. Python is pinned to 3.11 (`backend/.python-version`).

### Frontend
```bash
cd frontend && npm install
npm run dev        # http://localhost:5173 (calls the API on :8000 through Vite's proxy)
npm test           # Vitest + Testing Library; API calls mocked with MSW
npm run lint && npm run typecheck && npm run build
npm run gen:api    # regenerate src/api/schema.d.ts after changing the API (CI fails if it's stale)
```
Requires Node 24 (`.nvmrc`). React 19 + TypeScript + Vite, Tailwind CSS v4 and shadcn/ui. The site is called Segue. Its look comes from three Sanzo Wada colours (olive buff, pinkish cinnamon, blue violet): the navbar switches which one leads (Violet by default, remembered per browser, or `?theme=olive|cinnamon|violet`), and `/settings` offers the same choice followed by a style guide: every colour role, the fonts and the real song map. `/glossary` explains every measure the site shows, first in plain words.

## Deployment
The API runs from one Docker image (root `Dockerfile`: the API, ffmpeg and the pinned CLAP model) as an Azure Container App that sleeps when nobody visits (0–1 copies) and wakes on the next request. The React site is a separate Azure Static Web App (Free plan) that opens at once and shows "Waking up the server" until the API answers `/api/ready`; it reaches the API at `VITE_API_BASE`, set at build time. The data lives in Supabase. Both run on an Azure for Students subscription (no card; it is switched off, never billed, when the credit runs out). When CI passes on `main`, `.github/workflows/deploy.yml` builds the image, pushes it to GitHub's container registry, migrates the database with the new image (`deploy/migrate.sh`; a rollback never downgrades), updates the Container App, waits until it is ready (or puts the previous image back), then builds and publishes the site. GitHub logs into Azure with OIDC: no Azure password is stored. The catalog crawl runs every 6 hours on GitHub Actions, with a manual backfill mode. Setup, secrets, rollback, logs and costs: [`deploy/README.md`](deploy/README.md).

```bash
docker build -t segue:local .   # the production API image, for this machine's platform (no site inside)
docker run --rm -p 8001:8000 -e MUSICREC_DATABASE_URL=postgresql+psycopg://musicrec:musicrec@host.docker.internal:5435/musicrec segue:local
```

**Audio policy:** this project never stores, serves or commits audio. iTunes previews are analysed in temporary files and deleted immediately; only numerical features are kept.
