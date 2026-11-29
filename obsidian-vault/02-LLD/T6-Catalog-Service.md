# T6 - Track Catalog Service (LLD)

## Objective
Build the catalog ingestion pipeline that takes iTunes data, runs fingerprint dedup, generates CLAP embeddings, extracts characteristics, and stores everything in PostgreSQL.

## Why It Matters
This is where music data actually enters your catalog. After T6, you can query the database and see tracks in pgAdmin.

## Class: CatalogService

### Methods

| Method | Input | Output | Description |
|--------|-------|--------|-------------|
| `ingest_itunes_track(track, local_preview_path)` | ItunesTrack, Optional[str] | Dict | Ingest single track through full pipeline |
| `ingest_itunes_search_results(term, limit)` | str, int | List[Dict] | Search iTunes + ingest all results |
| `get_all_tracks(limit, offset)` | int, int | List[Track] | List all tracks |
| `get_track_by_id(track_id)` | str | Optional[Track] | Get track by UUID |
| `get_tracks_with_embeddings(limit)` | int | List[Dict] | Get tracks with embeddings + characteristics |

### Ingestion Pipeline

```
1. Check if track exists by source_id (itunes_{trackId})
   → If yes → skip ("already_exists")

2. Fingerprint deduplication (T4)
   → Generate SHA-256 hash from preview audio
   → If hash exists → skip ("duplicate_fingerprint")

3. CLAP embedding (T2)
   → embed_audio(preview_path) → 512-dim vector
   → Stored as JSONB array in track_embeddings.embedding

4. librosa characteristics (T3)
   → analyze(preview_path) → timbre/harmony/dynamics/rhythm stats
   → Stored as JSONB in track_embeddings.characteristic_json

5. Store in PostgreSQL (T1)
   → tracks table: title, artist, genre, artwork_url, preview_url, source_id
   → track_embeddings table: track_id, embedding (JSONB), characteristic_json
   → audio_fingerprints table: track_id, fingerprint_hash
```

### Return Values

| Status | Meaning |
|--------|---------|
| `{"status": "skipped", "reason": "already_exists"}` | Track already in catalog |
| `{"status": "skipped", "reason": "duplicate_fingerprint"}` | Same audio already ingested |
| `{"status": "ingested", "track_id": "...", "title": "...", "artist": "..."}` | Successfully stored |

### Code Files

- `catalog/service.py` — CatalogService class + get_catalog_service dependency
- `catalog/__init__.py` — Package init
- `tests/test_catalog_service.py` — Unit tests

### Definition of Done

- [ ] `catalog/service.py` created with all methods
- [ ] `ingest_itunes_track()` handles existing tracks, duplicate fingerprints, and new inserts
- [ ] `ingest_itunes_search_results()` calls iTunes + ingests all results
- [ ] CLAP embedding stored as JSONB (embedding.tolist())
- [ ] Characteristics stored as JSONB
- [ ] Fingerprint stored for dedup
- [ ] Unit tests pass with mocked dependencies
- [ ] Committed and pushed to GitHub

### Related Obsidian Notes

- [[01-HLD/Architecture]]
- [[02-LLD/T1-Database-Schema]] (tables where data is stored)
- [[02-LLD/T2-CLAP-Embeddings]] (embedding generation)
- [[02-LLD/T3-Characteristics]] (characteristic extraction)
- [[02-LLD/T4-Fingerprinting]] (dedup check)
- [[02-LLD/T5-iTunes-Client]] (iTunes data source)
- [[04-Tasks/T6-Catalog-Service]]

### Notes

- All external services (iTunes, fingerprint, CLAP, analyzer) are injected as singletons
- Database session is passed in (FastAPI dependency injection pattern)
- Embedding is stored as `embedding.tolist()` — converts numpy array to Python list for JSONB
- Next task: T7 — Hybrid search service