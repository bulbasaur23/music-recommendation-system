# Music Recommendation System

A deployable music recommendation system that analyzes audio characteristics (timbre, harmony, dynamics, rhythm) using CLAP embeddings and recommends similar songs.

## Features

- **Audio upload analysis** — upload any audio file, get CLAP embeddings + characteristic analysis
- **Text-to-audio search** — type a description (e.g., "upbeat jazz") and find matching songs
- **Search by song** — search iTunes, analyze a preview, recommend similar tracks
- **On/Off filters** — toggle characteristic subcategories and genre as binary weights
- **Explainability** — see why each song was recommended (per-characteristic contribution)
- **Hybrid search** — vector (pgvector HNSW) + full-text search fusion
- **Scheduled ingestion** — Celery Beat polls iTunes for new music automatically
- **Audio fingerprinting** — deduplication to avoid storing duplicate tracks
- **Rate limiting** — Redis-backed sliding window per IP
- **Observability** — structured logging, Prometheus metrics, health checks

## Tech Stack

- **Backend:** FastAPI, Python 3.11
- **Embeddings:** CLAP (laion/larger_clap_general) via HuggingFace Transformers
- **Audio features:** librosa
- **Vector store:** PostgreSQL + pgvector with HNSW indexing
- **Task queue:** Celery + Redis
- **Frontend:** React (Vite)
- **Deployment:** Docker + docker-compose

## Quick Start

### 1. Clone & configure

```bash
git clone https://github.com/bulbasaur23/music-recommendation-system.git
cd music-recommendation-system
cp .env.template .env
# Edit .env if needed
```

### 2. Start with Docker

```bash
docker compose up --build
```

Services:
- **API:** http://localhost:8000 (Swagger docs at /docs)
- **PostgreSQL:** localhost:5432
- **Redis:** localhost:6379

### 3. Run the React frontend

```bash
cd frontend
npm install
npm run dev
```

### 4. Run tests

```bash
pytest
```

## Project Structure

```
music-recommendation-system/
├── api/                  # FastAPI routes
├── core/                 # Config, logging, observability
├── db/                   # SQLAlchemy models, Alembic migrations
├── embedding/            # CLAP service
├── features/             # librosa characteristics analyzer
├── filters/              # On/off filter + explainability engine
├── ingestion/            # iTunes client, catalog service
├── search/               # Hybrid search (vector + full-text)
├── worker/               # Celery app, tasks, beat schedule
├── frontend/             # React UI
├── obsidian-vault/       # HLD, LLD, pipeline, task docs
├── previews/             # Cached iTunes preview audio
├── tests/                # Pytest suite
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## Documentation

See `obsidian-vault/` for:
- `01-HLD/` — High-Level Design
- `02-LLD/` — Low-Level Design (per-task specs)
- `03-Pipeline/` — Embedding & feature pipeline math
- `04-Tasks/` — Task-by-task implementation notes
- `05-Research/` — External API & library references
- `06-Working-Notes/` — Engineering journal

## License

MIT