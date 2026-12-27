# Segue: find songs that sound alike

Search for a song or upload a file, and get the ten songs in the catalog that **sound** most like it, with the reasons why. The matching listens to the recording: it never uses the artist, the genre label or what other people played.

**[Try it live](https://purple-rock-0e72d1c00.5.azurestaticapps.net)** (after a quiet spell the server needs 1–3 minutes to wake up)

![The ten matches for Ludovico Einaudi's "Experience": solo piano pieces by Maxime Verdoni and Alexis Ffrench, each with a score](docs/images/matches.webp)

Every match can be opened to see why it's there, in plain words and in musical terms:

![The comparison sheet for two songs: which parts are closest, which are furthest, and the measured values behind them](docs/images/why-they-match.webp)

**Stack:** Python 3.11, FastAPI, PyTorch (CLAP), librosa, NumPy · PostgreSQL + pgvector (Supabase) · React 19, TypeScript, Vite, Tailwind · Docker, GitHub Actions, Azure Container Apps and Static Web Apps

## How it works
1. **Listen.** ffmpeg decodes the song to mono: Apple's 30-second preview, or up to four 30-second windows spread across an upload.
2. **Measure.** Each song becomes 652 numbers in six parts. [librosa](https://librosa.org/) measures timbre, rhythm, harmony and dynamics. [CLAP](https://huggingface.co/laion/clap-htsat-fused), a neural network trained on pairs of audio and text, gives a guess at the genre and a 512-number summary of the overall sound.
3. **Compare.** Each part is z-scored against the whole catalog and scaled to length 1, so a dot product is the cosine similarity. The score is a weighted average of the six cosines. A visitor can switch any part off.
4. **Rank.** An exact search over the whole catalog, in memory. Other releases of the same song are skipped.

## How good are the matches?
Nobody has labelled which songs "sound alike", so two stand-ins are used that the matching never sees: Apple's genre label and the artist's name. Measured on the live catalog on 23 December 2026, on 3,214 songs:

| Of a song's 10 matches | Equal weights | **Weighted (live)** | Gain in points (95% range) |
|---|---|---|---|
| same genre | 32.0% | **37.5%** | +5.5 (4.6 to 6.4) |
| same genre, leaving out the artist's own songs | 24.9% | **27.7%** | +2.9 (2.2 to 3.6) |
| at least one other song by the same artist | 55.5% | **63.5%** | +8.0 (6.4 to 9.7) |

Picking songs at random would score about 4.6%, 4.5% and 2.1% (over all 6,202 songs).

- **The weights were tested on artists they had never seen.** 72 sets of weights were compared on half the artists (2,988 songs); the table shows the other half. The pass mark was fixed before looking.
- **The result:** overall sound counts 8, timbre 2, and rhythm, harmony, dynamics and genre 1 each. The mix also beats the neural network's part on its own (36.3%, 27.1% and 61.8%).
- **It depends on the genre.** With equal weights and leaving out the artist's own songs, half of the matches for Classical (51%) and Metal (50%) songs share the genre, but only 12% for Pop.
- **What this doesn't show:** both stand-ins reward genre and artist, not the same tempo or key, so they can't say what rhythm or harmony are worth to a listener.

Measure it again with `python -m app.worker evaluate --weights` or the *Match quality* workflow, which now compare against the live weights. They only read the database.

## Architecture
```mermaid
flowchart TB
  C["CI, then deploy<br/>GitHub Actions"] --> S["React site<br/>Azure Static Web Apps"]
  V([Visitor]) --> S
  C -->|image, migration, rollback| A
  S -->|HTTPS| A["FastAPI + CLAP<br/>Azure Container Apps<br/>sleeps when idle"]
  A -->|search, 30 s previews| I[iTunes API]
  A <--> D[("Supabase<br/>Postgres + pgvector<br/>names and numbers,<br/>no audio")]
  I -->|charts, new releases, previews| W["Crawler<br/>GitHub Actions<br/>every 6 h"]
  D <-->|features, song map| W
```

- **The crawler** adds English-language originals and deletes each preview after measuring it. Near the storage limit, the songs that have gone unused the longest are removed first.
- **The API** keeps the catalog in memory as one read-only index, runs one analysis at a time, and turns extra requests away early instead of queueing them for minutes.
- **A deploy** runs only after the tests pass. It migrates the database, waits until the API names the new release, and otherwise puts the previous version back.

## What's on the site
- **Search** the catalog or iTunes. A song that isn't in the catalog is analysed when you press "Analyse this song".
- **Upload** an MP3, M4A / AAC, OGG / Opus, FLAC or WAV up to 25 MB. It is measured and deleted; nothing is stored, so an upload's page can't be shared.
- **Choose what should sound alike:** presets (Same vibe, Same groove, Same harmony, Everything) or six switches.
- **Compare two songs:** why they match, a radar of six traits, the 12-note pitch profile, the song map and the facts.
- **A glossary** explains every measure, first in plain words.

The site plays no audio; each match links to Apple Music.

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
uv run python -m app.worker crawl --limit 50  # grow the catalog: new releases → charts (US, UK, CA, AU, IE, NZ) → back catalog (audio deleted)
uv run python -m app.worker evict --dry-run   # preview which least recently used songs would go above the cap
uv run python -m app.worker stats             # recompute the normalisation stats (a crawl also does it)
uv run python -m app.worker clean             # list stored songs that aren't originals; --confirm CODE removes them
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

## Audio policy
This project never stores, serves or commits audio. iTunes previews are analysed in temporary files and deleted immediately; only numerical features are kept.
