# Task: T5 - iTunes Search API Client

## Objective
Build an async iTunes Search API client that searches for tracks, parses metadata, and downloads/caches 30-second preview audio files.

## Why It Matters
Powers the "search by song" user path. Users find a song on iTunes, the system downloads its preview, analyzes it, and recommends similar tracks.

## Inputs
- iTunes Search API: `https://itunes.apple.com/search`
- `httpx` for async HTTP
- `aiofiles` for async file writes

## Outputs
- `ingestion/itunes_client.py` — ItunesTrack + ItunesClient
- `ingestion/__init__.py` — Already exists
- `tests/test_itunes_client.py` — Unit tests
- Obsidian LLD: `obsidian-vault/02-LLD/T5-iTunes-Client.md`
- Obsidian Pipeline: `obsidian-vault/03-Pipeline/itunes-ingestion.md`

## Definition of Done
- [ ] ItunesClient.search() queries iTunes API and parses results
- [ ] ItunesTrack.to_dict() returns all metadata fields
- [ ] ItunesClient.download_preview() caches .m4a files locally
- [ ] Cache hit avoids re-download
- [ ] Missing preview URLs handled gracefully
- [ ] Singleton get_itunes_client() works
- [ ] Unit tests pass with mocked httpx
- [ ] Committed and pushed to GitHub

## Code Files
- `ingestion/itunes_client.py` — main implementation
- `tests/test_itunes_client.py` — unit tests

## Related Obsidian Notes
- [[02-LLD/T5-iTunes-Client]]
- [[03-Pipeline/itunes-ingestion]]
- [[04-Tasks/T6-Catalog-Service]]

## Notes
- No API key required for iTunes Search API
- Preview cache dir: `./previews/`
- Next task: T6 — Track catalog service