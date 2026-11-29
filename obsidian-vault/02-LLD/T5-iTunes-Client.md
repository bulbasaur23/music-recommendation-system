# T5 - iTunes Search API Client (LLD)

## Objective
Build an async iTunes Search API client that searches for tracks, parses metadata, and downloads/caches 30-second preview audio files.

## Why It Matters
This is the entry point for the "search by song" user path (T10). Users search for a song, pick a result, and the system downloads its preview → analyzes it with CLAP → recommends similar songs.

## Class: ItunesTrack

| Field | Type | Description |
|-------|------|-------------|
| track_id | int | iTunes track ID |
| track_name | str | Song title |
| artist_name | str | Artist name |
| collection_name | Optional[str] | Album name |
| genre | Optional[str] | Primary genre (e.g., "Pop", "Rock") |
| artwork_url | Optional[str] | 100x100 artwork URL |
| preview_url | Optional[str] | 30-second preview URL (m4a) |
| source_id | str | `f"itunes_{track_id}"` — unique catalog key |

## Class: ItunesClient

### Methods

| Method | Input | Output | Description |
|--------|-------|--------|-------------|
| `search(term, limit, entity, attribute, country)` | str, int, str, Optional[str], str | `List[ItunesTrack]` | Query iTunes Search API |
| `download_preview(preview_url)` | str | `Optional[Path]` | Download & cache preview audio |
| `search_and_download_previews(term, limit)` | str, int | `List[Dict]` | Search + download previews for all results |

### iTunes API Parameters

| Parameter | Default | Description |
|-----------|---------|-------------|
| term | — | Search query |
| limit | 20 | Max results (capped at 200) |
| entity | "song" | Result type |
| attribute | None | Filter by attribute (songTerm, artistTerm) |
| country | "US" | Storefront country code |

### Preview Caching

- Previews are cached locally under `./previews/` using SHA-256 hash of the URL (first 16 chars) + `.m4a` extension
- If file already exists in cache, returns cached path without re-downloading
- Missing preview URLs are handled gracefully (returns `None`)

### Integration with T6 (Catalog Service)

```
search_and_download_previews():
    1. Call iTunes search API → List[ItunesTrack]
    2. For each track with preview_url → download_preview()
    3. Return metadata + local preview path
    4. T6 then: fingerprint check → CLAP embedding → store in pgvector
```

### Code Files

- `ingestion/itunes_client.py` — ItunesTrack + ItunesClient + singleton
- `ingestion/__init__.py` — Already exists (from T4)
- `tests/test_itunes_client.py` — Unit tests with mocked httpx

### Definition of Done

- [ ] `ingestion/itunes_client.py` created with all methods
- [ ] `search()` parses iTunes JSON into ItunesTrack objects
- [ ] `download_preview()` caches files locally, returns None for missing URLs
- [ ] Cache hit avoids re-download
- [ ] Empty results handled gracefully
- [ ] Singleton `get_itunes_client()` works
- [ ] Unit tests pass with mocked HTTP
- [ ] Committed and pushed to GitHub

### Related Obsidian Notes

- [[01-HLD/Architecture]]
- [[02-LLD/T1-Database-Schema]] (tracks table stores iTunes data)
- [[02-LLD/T4-Fingerprinting]] (fingerprint check before embedding)
- [[04-Tasks/T5-iTunes-Client]]
- [[04-Tasks/T6-Catalog-Service]] (uses this client)

### Notes

- iTunes Search API is free, no API key required
- Rate limits exist — T12 rate limiting will protect against abuse
- Preview URLs may be `None` for some tracks (not all have previews)
- Next task: T6 — Track catalog service