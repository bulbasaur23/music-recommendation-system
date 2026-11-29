# Task: T6 - Track Catalog Service

## Objective
Build the catalog ingestion pipeline that takes iTunes data, runs fingerprint dedup, generates CLAP embeddings, extracts characteristics, and stores everything in PostgreSQL.

## Why It Matters
After T6, music data actually exists in your database. You can query it in pgAdmin and build search on top of it (T7).

## Inputs
- iTunesTrack objects (from T5)
- Local preview audio file paths (from T5)
- All services from T2, T3, T4

## Outputs
- `catalog/service.py` — CatalogService class
- `catalog/__init__.py`
- `tests/test_catalog_service.py` — Unit tests
- Obsidian LLD: `obsidian-vault/02-LLD/T6-Catalog-Service.md`
- Obsidian Pipeline: `obsidian-vault/03-Pipeline/catalog-ingestion.md`

## Definition of Done
- [ ] CatalogService class created
- [ ] `ingest_itunes_track()` handles full pipeline
- [ ] Duplicate detection by source_id and fingerprint
- [ ] CLAP embedding stored as JSONB
- [ ] Characteristics stored as JSONB
- [ ] Fingerprint stored in audio_fingerprints table
- [ ] `get_tracks_with_embeddings()` returns track data + vectors
- [ ] Unit tests pass with mocked dependencies
- [ ] Committed and pushed to GitHub

## Code Files
- `catalog/service.py` — main implementation
- `tests/test_catalog_service.py` — unit tests

## Related Obsidian Notes
- [[02-LLD/T6-Catalog-Service]]
- [[03-Pipeline/catalog-ingestion]]
- [[01-HLD/Architecture]]

## Notes
- Uses dependency injection pattern (db session passed in)
- Embedding stored as `.tolist()` for JSONB compatibility
- Next task: T7 — Hybrid search service