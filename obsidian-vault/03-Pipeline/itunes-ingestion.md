# iTunes Ingestion Pipeline (03-Pipeline)

## Overview
Search iTunes for a song, download its preview, and prepare it for CLAP embedding + characteristic analysis.

## Pipeline Steps

```
Step 1: User searches for song (e.g., "Bohemian Rhapsody")
    ↓
Step 2: ItunesClient.search(term="Bohemian Rhapsody")
    → HTTP GET https://itunes.apple.com/search?term=Bohemian+Rhapsody&entity=song&limit=20&country=US
    → JSON response with track results
    ↓
Step 3: Parse each result into ItunesTrack
    → extract trackId, trackName, artistName, primaryGenreName, artworkUrl100, previewUrl
    ↓
Step 4: For tracks with preview_url → download_preview()
    → cache SHA-256 hash of URL as filename in ./previews/
    → return local file path
    ↓
Step 5: Return results with metadata + local preview path
    ↓
Step 6 (T6): Fingerprint check → CLAP embedding → characteristic analysis → store in pgvector
```

## Example API Response (simplified)

```json
{
  "resultCount": 1,
  "results": [
    {
      "trackId": 361644323,
      "trackName": "Bohemian Rhapsody",
      "artistName": "Queen",
      "collectionName": "A Night at the Opera",
      "primaryGenreName": "Rock",
      "artworkUrl100": "https://is1-ssl.mzstatic.com/image/.../100x100.jpg",
      "previewUrl": "https://audio-ssl.itunes.apple.com/.../preview.m4a",
      "trackPrice": 1.29,
      "currency": "USD"
    }
  ]
}
```

## Error Handling

| Scenario | Behavior |
|----------|----------|
| Network timeout | httpx timeout → exception logged, propagated |
| iTunes returns error status | HTTPStatusError → logged, re-raised |
| Missing preview_url | download_preview returns None, track still included |
| Malformed result item | Skipped with warning log |
| Empty results | Returns empty list |

## Related Notes

- [[02-LLD/T5-iTunes-Client]]
- [[04-Tasks/T5-iTunes-Client]]
- [[04-Tasks/T6-Catalog-Service]]