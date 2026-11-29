# T4 - Audio Fingerprinting & Deduplication (LLD)

## Objective
Build audio fingerprinting that generates a perceptual hash from audio spectral features, enabling duplicate detection before CLAP embedding and pgvector storage.

## Why It Matters
Prevents duplicate tracks from being embedded and stored multiple times. Saves pgvector storage, CLAP compute, and keeps the catalog clean. Runs as a pre-check in T6's catalog ingestion pipeline.

## Class: AudioFingerprinter

### Methods

| Method | Input | Output | Description |
|--------|-------|--------|-------------|
| `generate_fingerprint(audio_path)` | `str` or `Path` | `str` (SHA-256 hex) | Hash-based fingerprint for exact duplicate detection |
| `generate_fingerprint_vector(audio_path)` | `str` or `Path` | `np.ndarray[64]` | Raw normalized vector for near-duplicate detection |
| `compute_similarity(hash_a, hash_b)` | `str`, `str` | `float` | 1.0 if identical, 0.0 otherwise |

### Fingerprint Pipeline

```
audio file → librosa.load(sr=8000, mono=True) → waveform
    ↓
Mel spectrogram (n_mels=128, n_fft=2048, hop=512)
    ↓
Power-to-dB conversion
    ↓
Statistical summary: mean + std per mel band [256 values]
    ↓
Deterministic random projection (seed=42) → [64 values]
    ↓
L2 normalize
    ↓
SHA-256 hash → 64-char hex string
```

### Parameters

| Parameter | Value | Reason |
|-----------|-------|--------|
| Sample rate | 8,000 Hz | Low rate is sufficient for fingerprinting; faster processing |
| n_fft | 2048 | Standard FFT window |
| hop_length | 512 | Frame hop |
| n_mels | 128 | Mel bands for spectral shape |
| fingerprint_dim | 64 | Compressed fingerprint dimension |
| Projection seed | 42 | Deterministic — same audio always produces same fingerprint |

### Why SHA-256 Hash?

- **Fixed length**: Always 64 hex chars, easy to index and compare
- **Deterministic**: Same audio → same hash every time
- **Collision resistant**: Extremely unlikely two different songs produce the same hash
- **Storage efficient**: 64 chars vs. raw vector bytes

### Integration with Catalog Service (T6)

```
ingest_track(audio_path):
    1. fingerprint = AudioFingerprinter.generate_fingerprint(audio_path)
    2. Check audio_fingerprints table for existing fingerprint_hash
    3. If exists → skip (duplicate), return existing track
    4. If not exists → proceed with CLAP embedding + characteristic analysis
    5. Insert fingerprint into audio_fingerprints table
```

### Code Files

- `ingestion/fingerprint.py` — AudioFingerprinter class + singleton
- `ingestion/__init__.py` — Package init
- `tests/test_fingerprint.py` — Unit tests

### Definition of Done

- [ ] `ingestion/fingerprint.py` created with all methods
- [ ] Fingerprint is SHA-256 hex (64 chars)
- [ ] Same audio → same hash (deterministic)
- [ ] Different audio → different hash
- [ ] Raw fingerprint vector is L2-normalized, 64-dim
- [ ] Empty/silent files raise ValueError
- [ ] Singleton pattern works
- [ ] Unit tests pass
- [ ] Committed and pushed to GitHub

### Related Obsidian Notes

- [[01-HLD/Architecture]]
- [[02-LLD/T1-Database-Schema]] (audio_fingerprints table)
- [[04-Tasks/T4-Fingerprinting]]
- [[04-Tasks/T6-Catalog-Service]] (uses fingerprinting before embedding)

### Notes

- Fingerprinting is perceptual (robust to minor encoding differences) but not immune to completely different mixes of the same song
- For near-duplicate detection (same song, different bitrate), use `generate_fingerprint_vector()` + cosine similarity instead of exact hash match
- Next task: T5 — iTunes Search API client