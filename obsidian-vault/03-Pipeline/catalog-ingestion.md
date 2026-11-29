# Catalog Ingestion Pipeline (03-Pipeline)

## Overview
End-to-end flow from iTunes search to PostgreSQL storage.

## Pipeline Steps

```
Step 1: iTunes Search (T5)
  ItunesClient.search(term="Queen") → List[ItunesTrack]
  ItunesClient.download_preview(preview_url) → local .m4a file

Step 2: Existence Check (T6)
  Query tracks table WHERE source_id = "itunes_{trackId}"
  → If exists → skip

Step 3: Fingerprint Dedup (T4)
  AudioFingerprinter.generate_fingerprint(preview_path) → SHA-256 hash
  Query audio_fingerprints WHERE fingerprint_hash = ?
  → If exists → skip (duplicate audio)

Step 4: CLAP Embedding (T2)
  CLAPEmbeddingService.embed_audio(preview_path) → numpy array [512]
  → Convert to Python list: embedding.tolist()

Step 5: Characteristics (T3)
  CharacteristicsAnalyzer.analyze(preview_path) → dict with timbre/harmony/dynamics/rhythm

Step 6: Store in PostgreSQL (T1)
  INSERT INTO tracks (title, artist, genre, artwork_url, preview_url, source, source_id)
  INSERT INTO track_embeddings (track_id, embedding, characteristic_json)
  INSERT INTO audio_fingerprints (track_id, fingerprint_hash)
```

## Data Stored Per Track

| Table | Columns | Example |
|-------|---------|---------|
| `tracks` | id, title, artist, genre, artwork_url, preview_url, source, source_id | "Bohemian Rhapsody", "Queen", "Rock", ... |
| `track_embeddings` | id, track_id, embedding (JSONB [512]), characteristic_json | [0.1, -0.2, ...], {...} |
| `audio_fingerprints` | id, track_id, fingerprint_hash | "a3f7..." |

## Error Handling

| Failure Point | Behavior |
|---------------|----------|
| Track already exists | Skip, return "already_exists" |
| Fingerprint generation fails | Log warning, continue without fingerprint |
| CLAP embedding fails | Log warning, store track without embedding |
| Characteristics fails | Log warning, store track without characteristics |
| Database insert fails | Rollback entire transaction |

## Related Notes

- [[02-LLD/T6-Catalog-Service]]
- [[04-Tasks/T6-Catalog-Service]]
- [[04-Tasks/T7-Hybrid-Search]]