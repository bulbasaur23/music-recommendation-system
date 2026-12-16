---
tags: [spec]
status: approved
date: 2026-12-10
---
# Music Recommendation System — Design & Build Plan

## Context
A learning + portfolio project. A user either **uploads a song (any length)** or **searches for one by name**. The system analyses the audio and recommends songs with a similar musical character (timbre, rhythm, harmony, dynamics, genre, plus an overall "vibe" embedding). On/off filters choose which characteristics count. The catalog grows in two ways. A **scheduled worker** pulls iTunes 30-second previews, turns them into numbers and **deletes the audio**, so no music is stored or streamed from our side. A search that misses the catalog falls back to iTunes on demand; if iTunes doesn't have the song either, the user sees "Error".

Success means: a **live, free demo link**; code a senior engineer would respect (layered, tested, documented); and notes that teach every concept along the way. User-mandated stack: **CLAP** (embeddings), **librosa** (features), **kNN** (similarity).

Repo: https://github.com/bulbasaur23/music-recommendation-system.git (empty). The local folder is empty apart from `.claude/skills`, and git isn't set up yet.
Tooling present: Python 3.11.9, uv 0.12, Node 24, Docker 29, ffmpeg 9.1, git. `gh` is not installed.
Obsidian: the vault `E:\Projects\music-recommendation-system\obsidian-vault` is already registered (and open) in Obsidian, but the folder doesn't exist yet. Writing markdown there is the "connection", so no plugin is needed.

User's process instructions: (1) split the project into tasks and do them one at a time; (2) explain every decision and concept before and after each task; (3) keep markdown files for status, the project idea, and a senior engineer / mentor; (4) connect them to Obsidian.

## User decisions
- **Pace**: Claude writes the code, explains before and after each task, then **stops and waits for the user's go-ahead** before starting the next task. **Extra depth on ML/DL, database and backend** explanations: the maths and intuition (e.g. what an MFCC is, how contrastive training makes CLAP embeddings, why cosine similarity, how pgvector stores vectors, how FastAPI handles requests), mirrored as Obsidian concept notes.
- **Catalog**: US iTunes store (`country=US`), a global mix across ~15 genres.

## Builder-check calls (mine, open to correction)
- **Slow requests**: on-demand ingest and upload analysis run synchronously, with a loading state in the UI. Upload windows are capped at 4 on the CPU host. If the measured latency on the HF Space goes above ~60 s, switch to a background job with polling.
- **On-demand ingests** become permanent catalog rows (per the spec), protected by a per-IP rate limit (~5 ingests/min) and a hard catalog cap.
- **Production catalog target** is ~10k tracks to start; the crawl adds ~300 tracks per 6-hour run.
  - **Updated 2026-12-15 (measured):** ≈ 6.1 KB per track including indexes. Supabase free limits **database size to 500 MB** (there is no row limit), so the ceiling is ~80k in theory and ~50–60k in practice.
  - A catalog cap + eviction and artist-based growth are planned as Task 8b.
  - If the catalog outgrows the free tier, the user will evaluate Oracle Cloud Always Free, Pinecone or Qdrant.
- **Account hand-offs**: GitHub push credentials (task 0), and Hugging Face + Supabase accounts and tokens (task 11), are steps the user does. I stop and give exact instructions at those points.

## Goals / non-goals / anti-goals
- Goals: search and upload → top-k similar tracks; per-characteristic toggles; a scheduled catalog crawl; on-demand ingestion; a free public deployment; teaching docs.
- Non-goals (v1): user accounts, weighted sliders (on/off only), playlists, mobile app, sub-second cold starts.
- Anti-goals: storing or serving audio files (a streaming violation); a black box nobody can explain; a "notebook demo" codebase.

## Approaches considered (user picked A)
- **A. FastAPI + React in one Hugging Face Space (chosen).** One deployment, a real API, a custom UI; the most portfolio value.
- B. A single Gradio/Streamlit app. Fastest to build, but weak UI control and a weaker portfolio signal.
- C. React on Vercel + API on an HF Space. Two deployments plus CORS setup, and the UI loads while the API is still asleep.

## Architecture (free tier)
```
Browser (React+Vite+TS)  ──>  HF Space (Docker, free CPU ~2vCPU/16GB)
                                FastAPI: /api/*  + serves built React
                                ├─ iTunes client (search + preview download → temp file → deleted)
                                ├─ Feature extractor (librosa) + CLAP embedder
                                └─ Similarity engine (in-memory numpy kNN)
                                         │
                                Supabase Postgres (+pgvector) — tracks + feature vectors
                                         ▲
GitHub Actions cron (free, public repo) ── worker: crawl iTunes → extract → store → delete audio
```
- Local dev: docker-compose with the `pgvector/pgvector:pg16` image. In production, Supabase (same schema, Alembic migrations).
- Free-tier limits (HF RAM and sleep, Supabase 500 MB, Actions minutes) get re-checked before deploying.

## ML design
- **Audio input**: decode to mono and resample (22.05 kHz for librosa, 48 kHz for CLAP). Catalog = 30-second previews. **Uploads of any length are cut into 30-second windows** (at most 4, evenly spaced inside the middle 80% of the track) and their features averaged, so a full track is compared fairly against previews. Decoding is done by ffmpeg (seeking straight to each window); stereo is downmixed by averaging channels.
- **Feature groups** (each its own vector):
  - timbre (55): MFCC(20) mean/std, spectral centroid/bandwidth/rolloff mean/std, contrast (7 bands), ZCR mean/std
  - rhythm (21): tempo, onset-strength mean/std, onset rate, beat-interval CV, tempogram pooled into 16 log-spaced BPM bands (30–300)
  - harmony (38): chroma_cqt rotated to the estimated tonic (key-invariant) mean/std, tonnetz (6) mean/std, mode, key clarity (Krumhansl-Schmuckler)
  - dynamics (8): RMS-dB mean/std/p10/p50/p90, dynamic range (p95-p5), loudness-change std, crest factor
  - Implemented in `backend/app/audio/` (Task 4); raw values, every dimension named; `raw` JSON holds tempo, key, chroma, window offsets.
  - genre (18): CLAP zero-shot probabilities over the 18 iTunes seed genres, 3 prompts per genre (ensembled), softmax with the checkpoint's learned temperature (this works for uploads, which have no iTunes metadata). The iTunes `primaryGenreName` is stored and shown as metadata.
  - clap ("overall sound", 512): CLAP audio embedding, model `laion/clap-htsat-fused` via HF `transformers`, safetensors, pinned to a commit hash (the originally planned `laion/larger_clap_music` is broken on the Hub: near-identical output for any input); 48 kHz, every window cut into exact 10 s chunks (the model's input length; longer input would be randomly cropped), chunk embeddings averaged and re-normalised. Implemented in `backend/app/audio/clap.py` + `clap_hf.py` (Task 5).
- **Normalisation** (built in Task 8, `app/similarity/`):
  - z-score **every** dimension of **all six groups** (the original plan said librosa only, but measurement showed z-scoring also helps CLAP and genre: genre P@10 0.180 → 0.200 and 0.123 → 0.152), using catalog statistics;
  - the statistics live in `feature_stats` (float64 μ, population σ) and are refreshed at the end of every crawl if stale (missing, or a different song count, even after a failed run), or by `python -m app.worker stats`;
  - then L2-normalise each group;
  - σ ≈ 0 → divide by 1; an exactly average song stays the zero vector (cosine 0, never NaN).
- **kNN**: score = mean cosine similarity over the *enabled* groups. Brute-force numpy over an in-memory matrix loaded from the DB (refreshed after ingests). This is exact, simple, and fast for ≤ ~100k tracks; pgvector is used for storage. Results show the per-group similarity breakdown for all six groups (for explainability).
  - The query song is never returned, and neither are its other releases. Duplicate releases (single/album/remaster/"Long Version") are collapsed by a normalised `song_key` ("artist|title"; a bracket or " - " suffix is dropped only if all of it names another release, so "Part II", "Reprise" and remixes stay distinct); the best copy is shown.
  - Ties are ordered by track id.
  - The index is immutable; a refresh builds a new one and swaps it in (Task 9).
  - Measured on 308 songs: genre P@10 is 0.146 with all six groups and 0.195 with CLAP alone (chance 0.046). Default weights or filter sets are revisited in Task 12.
- **`feature_version`** column, so features can be re-extracted when the extractor changes.

## Data model
- `tracks`: id, itunes_track_id (unique), title, artist, album, itunes_genre, duration_ms, artwork_url, preview_url, track_view_url, source (`worker` or `on_demand`, CHECK), created_at; pg_trgm GIN index on lower(title || ' ' || artist) for fuzzy search
- `track_features`: PK (track_id, feature_version), FK → tracks ON DELETE CASCADE; timbre/rhythm/harmony/dynamics/genre/clap `vector` (dimensionless; dims validated in app code, decided in Tasks 4–5), raw JSONB (key, tempo, …)
- `feature_stats`: feature_version, group, mean[], std[]
- `ingest_runs`: worker run log (trigger, status, started, finished, added, skipped, failed, error)
- Readiness probe `GET /api/ready` (DB ping → 200/503)

## API
- `GET /api/search?q=` → catalog matches + iTunes candidates (or a 404 "Error" when neither has it)
- `POST /api/tracks/ingest {itunes_track_id}` → on-demand fetch, extract, store, delete audio
- `GET /api/recommendations/{track_id}?groups=timbre,rhythm,...&k=10`
- `POST /api/analyze` (multipart upload, size limit ~25 MB) → recommendations; the uploaded audio is deleted after analysis
- `GET /api/health`
- The UI plays previews straight from Apple's `previewUrl` and links to Apple Music (attribution). We never re-host audio.

## Ingestion pipeline (Task 6, `app/ingest/pipeline.py`)
`Ingestor(session_factory, itunes, analyze)`, used by the worker (`ingest_track` / `ingest_many`) and by the on-demand API (`ingest_by_id`):
1. Skip if the track already has features at `FEATURE_VERSION` (one indexed SELECT; no download, no API call).
2. `download_preview` → temp file → `analyze_file` (librosa + CLAP) → file deleted on block exit, success or failure.
3. Validate: exactly the 6 groups, each the size in `GROUP_DIMS`, all finite.
4. One transaction: `INSERT … ON CONFLICT (itunes_track_id) DO UPDATE` (metadata refreshed, `source`/`created_at` kept) `RETURNING id, (xmax = 0)`, then `INSERT … ON CONFLICT (track_id, feature_version) DO UPDATE` for the features.
Outcomes: `added`, `reextracted` (known track, new version), `skipped`, `failed` (iTunes/audio/validation error; the batch continues), `not_found` (on-demand only → the UI's "Error"). Unexpected errors abort the batch; its `ingest_runs` row is marked `failed` with the error.

## Worker
**Built in Task 7** (`app/worker/`): advisory lock (one crawl at a time) → close stale `running` runs (> 2 h) → read 18 genre charts → exclude ids stored at `FEATURE_VERSION` or in failure backoff (`failed_ingests`: 1, 2, 4 … 30 days) → round-robin across genres up to `--limit` → batched lookup (ids without a playable preview are recorded as failures) → `Ingestor.ingest_many(workers=4)`: parallel downloads, serialised analysis. `crawl.yml` runs it at :17 every 6 h and on demand, gated by `CRAWL_ENABLED` until Task 11.

`python -m app.worker crawl --limit N`. Seeds come from Apple's per-genre Top Songs RSS (18 genres, `app/itunes/genres.py`) → track IDs → batched `lookup` (150 IDs/call), plus optional search terms. Preview downloads are network-bound (~2.5–10 s each), so they run in parallel; API calls stay behind the shared token bucket. It dedupes on itunes_track_id, respects the iTunes rate limit (~20 req/min, token bucket + retry/backoff), and uses temp files deleted in `finally`. GitHub Actions cron runs it every 6 hours (with the CLAP model cached) and writes to Supabase via a repo secret.

## Docs / Obsidian (the user's instruction 3 and 4)
- `obsidian-vault/` (in the repo, already registered in Obsidian):
  - `PROJECT_IDEA.md`: the idea, goals and scope
  - `STATUS.md`: done, in progress, next, decisions log, how to run. **Updated after every task** so nothing is lost after context compaction.
  - `ENGINEERING_GUIDE.md`: senior-engineer standards (layering, testing, error handling, commit rules, review checklist)
  - `MENTOR.md`: learning roadmap and an index of concept notes
  - `concepts/<NN track>/*.md`: one note per concept, in one folder per learning track (MFCC, chroma, tempogram, CLAP/contrastive learning, cosine similarity, kNN, z-score normalisation, rate limiting, …), linked with `[[wikilinks]]` for Obsidian's graph view
  - `tasks/Task NN - <name>.md` + `Task Log.md` hub: per task, what was built, the concepts, the decisions with alternatives, and every error faced (symptom → root cause → fix → lesson)
  - `Home.md` (entry note) and `templates/` (Task, Concept)
  - `specs/2026-12-10-music-recsys-design.md`: this design
- Root `CLAUDE.md` tells future sessions to read `STATUS.md` first, and points to the other notes.

## Repo layout
```
backend/app/{api,core(config,logging),db(models,session,migrations),itunes,audio(features,clap,windowing),similarity,ingest,worker}
backend/tests/
frontend/ (React+Vite+TS+Tailwind)
.github/workflows/{ci.yml,crawl.yml}
Dockerfile (multi-stage: build frontend → Python image), docker-compose.yml
obsidian-vault/, CLAUDE.md, README.md
```

## Tasks (done one at a time; each one is explained before and after, then STATUS.md and concept notes are updated, then committed)
0. **Docs + repo bootstrap**: git init, remote, .gitignore, CLAUDE.md, the obsidian-vault files and design spec, first commit and push.
1. **Backend skeleton**: uv project, FastAPI app, pydantic-settings config, logging, `/api/health`, pytest and ruff, docker-compose Postgres+pgvector.
2. **DB schema**: SQLAlchemy 2.0 models and Alembic migration with pgvector.
3. **iTunes client**: search, lookup, RSS charts, preview download to a temp file; rate limiter and retries; tests with mocked HTTP (respx).
4. **librosa feature extraction**: the four groups plus windowing for long audio; tests on synthetic audio (a 120 BPM click track, an A440 tone peaking on chroma A).
5. **CLAP embedder + zero-shot genre**: lazy model load, batching; tests (mark slow).
6. **Ingestion pipeline**: fetch → extract → store → delete audio, idempotent, with a test that the audio file is gone afterwards.
7. **Worker + GitHub Actions cron**: seed a small local catalog (~300 tracks).
8. **Similarity engine**: normalisation stats, in-memory index, toggle-aware kNN; tests (identical track ranks first, toggles change the ranking). ✅
8b. **Catalog growth and retention** (proposed 2026-12-15, to be designed before Task 11):
    - artist-based growth: new releases from known artists, genre charts, and back catalog capped per artist (~20); a new `artists` table with the iTunes `artistId` and `next_check_at`;
    - a catalog cap (~50k) with eviction: least-recently-used first, not oldest first; charts, recent releases and recent user adds protected; an evicted song returns on demand via the iTunes fallback;
    - stats staleness also checks for songs stored after `feature_stats.computed_at` (at the cap, the count stays the same);
    - DB-size monitoring;
    - a `halfvec` evaluation (done as **Task 8c**, 2026-12-16: `track_features.clap` is `halfvec`; see `specs/2026-12-16-task-8c-halfvec-clap-design.md`).
9. **API endpoints**: search, ingest, recommendations, analyze/upload; the "Error" path; upload limits; API tests.
10. **Frontend**: search, upload drop-zone, filter toggles, results with artwork, preview player, similarity breakdown.
11. **Containerise + deploy**: Dockerfile, HF Space, Supabase, secrets, crawl workflow against production.
12. **Evaluation + README**: genre-consistency precision@k by iTunes genre, architecture diagram, screenshots and demo.

## Verification
- `uv run pytest` and `ruff` green on every task; CI workflow runs on each push.
- Local end-to-end: `docker compose up` → crawl ~300 tracks → search a known song → recommendations come back → toggles change the results → upload a full-length mp3 → results come back → confirm no audio files are left in the temp dir.
- Search for a nonsense string → "Error" is shown.
- After deploying: open the HF Space URL, repeat the checks above, and trigger the crawl workflow manually and confirm new rows appear in Supabase.
