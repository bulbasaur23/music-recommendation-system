# High-Level Design: Architecture

## Overview

The Music Recommendation System is a deployable, containerized application that:
1. Accepts audio file uploads or text queries from users
2. Generates CLAP embeddings (audio-to-vector and text-to-vector)
3. Compares embeddings against a song catalog using pgvector HNSW approximate nearest-neighbor search
4. Applies on/off characteristic filters (timbre, harmony, dynamics, rhythm) + genre
5. Returns top-K similar songs with explainability scores

## System Components

| Component | Technology | Responsibility |
|-----------|-----------|----------------|
| API | FastAPI + Gunicorn | REST endpoints, request routing, rate limiting |
| Embedding Service | CLAP (HuggingFace Transformers) | Audio → 512-dim vector, Text → 512-dim vector |
| Feature Analyzer | librosa | Timbre/harmony/dynamics/rhythm statistics |
| Vector Store | PostgreSQL + pgvector | Embedding storage, HNSW index, hybrid search |
| Cache | Redis | iTunes API cache, rate-limit counters, query cache |
| Task Queue | Celery + Redis | Background ingestion, scheduled iTunes polling |
| Scheduler | Celery Beat | Periodic catalog refresh jobs |
| Frontend | React (Vite) | SPA with upload, search, filters, results gallery |

## Data Flow

```
User (React UI)
    │
    ├─ Upload audio ──┐
    ├─ Type text ─────┼──► FastAPI + Rate Limiter
    └─ Search song ───┘     │
                            ▼
                    CLAP Embedding (audio or text)
                            │
                            ▼
                    pgvector HNSW cosine search
                            │
                            ▼
                    On/Off filter masks
                            │
                            ▼
                    Top-K similar tracks
                            │
                            ▼
                    Explainability scores
                            │
                            ▼
                    React Results Gallery
```

## Deployment

- **Docker Compose:** api, worker, beat, postgres (pgvector), redis
- **Health checks:** `/health` endpoint (DB + Redis ping)
- **Metrics:** `/metrics` (Prometheus)
- **Docs:** `/docs` (Swagger UI)

## Obsidian Vault Structure

- `01-HLD/` — High-Level Design (this file, tech stack, deployment diagram)
- `02-LLD/` — Low-Level Design (API specs, DB schema, model architecture)
- `03-Pipeline/` — Feature→Embedding math, librosa mapping, HNSW tuning
- `04-Tasks/` — One note per task (T0–T17): objective, inputs, outputs, DoD
- `05-Research/` — CLAP/HuggingFace, pgvector HNSW, iTunes API, Celery beat
- `06-Working-Notes/` — Daily log, debugging, decisions
- `Templates/` — Task note template, decision record template