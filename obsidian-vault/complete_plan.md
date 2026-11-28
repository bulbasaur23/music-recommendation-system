# Complete Project Plan

## Vision
A deployable music recommendation system where users upload audio files or search for songs. The system analyzes musical characteristics (timbre, harmony, dynamics, rhythm) using CLAP embeddings and recommends similar songs. Users can filter with on/off weights per characteristic subcategory and genre.

## Tech Stack
| Layer | Technology |
|-------|-----------|
| Backend API | FastAPI + Gunicorn |
| Embeddings | CLAP (`laion/larger_clap_general`) via PyTorch + Transformers |
| Audio features | librosa |
| Vector store | PostgreSQL + pgvector (HNSW index, `vector_cosine_ops`) |
| Full-text search | PostgreSQL GIN index (`to_tsvector`) |
| Task queue | Celery + Redis |
| Scheduler | Celery Beat |
| Cache | Redis |
| Frontend | React (Vite) |
| Deployment | Docker + docker-compose |
| Migrations | Alembic |
| Testing | pytest |

## Task List (18 Total)

### Phase 0 — Foundation
| # | Task | Status | Dependencies |
|---|------|--------|--------------|
| T0 | Project scaffolding, Docker, & Obsidian vault | ✅ Done | — |
| T1 | PostgreSQL + pgvector schema & HNSW index | ✅ Done | T0 |

### Phase 1 — Embedding Engine
| # | Task | Status | Dependencies |
|---|------|--------|--------------|
| T2 | CLAP embedding service (text + audio) | ⬜ Pending | T1 |
| T3 | librosa characteristics analyzer | ⬜ Pending | T1 |
| T4 | Audio fingerprinting & deduplication | ⬜ Pending | T1 |

### Phase 2 — Catalog, Similarity, & Filtering
| # | Task | Status | Dependencies |
|---|------|--------|--------------|
| T5 | iTunes Search API client | ⬜ Pending | T1 |
| T6 | Track catalog service | ⬜ Pending | T2, T3, T4, T5 |
| T7 | Hybrid search service (vector + full-text) | ⬜ Pending | T1, T6 |
| T8 | On/Off filter system + explainability | ⬜ Pending | T3, T6, T7 |

### Phase 3 — Background Workers & Scheduling
| # | Task | Status | Dependencies |
|---|------|--------|--------------|
| T9 | Celery app + Redis + Beat scheduler | ⬜ Pending | T1, T6 |
| T10 | Caching layer (Redis) | ⬜ Pending | T1, T5 |

### Phase 4 — API & User Paths
| # | Task | Status | Dependencies |
|---|------|--------|--------------|
| T11 | FastAPI routes: upload & search-by-song | ⬜ Pending | T2, T7, T8 |
| T12 | Rate limiting middleware | ⬜ Pending | T1, T11 |
| T13 | Observability: logging, metrics, health | ⬜ Pending | T11 |

### Phase 5 — Frontend
| # | Task | Status | Dependencies |
|---|------|--------|--------------|
| T14 | React UI (Vite) | ⬜ Pending | T11 |
| T15 | Frontend–API integration + error handling | ⬜ Pending | T12, T13, T14 |

### Phase 6 — CI/CD & Production
| # | Task | Status | Dependencies |
|---|------|--------|--------------|
| T16 | CI/CD pipeline (GitHub Actions) | ⬜ Pending | T0–T15 |
| T17 | Production hardening & final docs | ⬜ Pending | T16 |

## Key Features (Scope)
- [ ] Audio upload → CLAP embedding → recommendations
- [ ] Text-to-audio search (CLAP text encoder)
- [ ] Search by song (iTunes preview → analyze → recommend)
- [ ] On/Off filters: timbre, harmony, dynamics, rhythm subcategories + genre
- [ ] Explainability: per-characteristic contribution per recommendation
- [ ] Hybrid search: vector (HNSW) + full-text (GIN) fusion
- [ ] Audio fingerprinting: deduplication on ingest
- [ ] Scheduled ingestion: Celery Beat polls iTunes
- [ ] Rate limiting: Redis sliding window per IP
- [ ] Observability: structured logs, Prometheus metrics, `/health`
- [ ] Deployable: Docker Compose, CI/CD, env-based config

## Documentation Locations (Obsidian Vault)
| Area | Folder |
|------|--------|
| High-Level Design | `01-HLD/` |
| Low-Level Design (per task) | `02-LLD/` |
| Pipeline & Feature Math | `03-Pipeline/` |
| Task Notes (T0–T17) | `04-Tasks/` |
| Research & References | `05-Research/` |
| Working Notes / Daily Log | `06-Working-Notes/` |
| Templates | `Templates/` |

## Git & Deployment
- **Remote:** `https://github.com/bulbasaur23/music-recommendation-system.git`
- **Branch:** `main`
- **Local path:** `E:\Projects\music-recommendation-system`
- **Deploy command:** `docker compose up --build`

## Tracking Files
- `current_status.md` — What's done, in progress, blocked, next
- `complete_plan.md` — Full task list, dependencies, feature checklist (this file)

---
*Last updated: 2026-11-28*