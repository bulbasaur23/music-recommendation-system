# Audio Fingerprinting Pipeline (03-Pipeline)

## Overview
Generates perceptual audio fingerprints to detect duplicates before expensive CLAP embedding and pgvector storage.

## Pipeline Steps

```
Step 1: Load audio
  librosa.load(path, sr=8000, mono=True) → waveform [samples]

Step 2: Mel spectrogram
  librosa.feature.melspectrogram(n_mels=128, n_fft=2048, hop_length=512)
  → [128, time_frames]

Step 3: Log scale (dB)
  librosa.power_to_db(ref=np.max)

Step 4: Statistical summary across time
  mean per mel band [128] + std per mel band [128] = [256]

Step 5: Deterministic random projection
  stats @ projection_matrix (seed=42) → [64]
  L2 normalize

Step 6: SHA-256 hash
  hashlib.sha256(vector.tobytes()).hexdigest() → 64-char hex
```

## Duplicate Detection Flow

```
New audio file arrives
    ↓
Generate fingerprint hash
    ↓
Query audio_fingerprints table: SELECT * WHERE fingerprint_hash = ?
    ↓
Found? ──Yes──► Skip ingestion, return existing track
    ↓No
Not found ──► Proceed: CLAP embedding → characteristic analysis → store in pgvector
    ↓
Insert fingerprint_hash into audio_fingerprints table
```

## Near-Duplicate Detection (Optional)

For same song, different encoding (e.g., 128kbps vs 320kbps MP3):

```
Vector A = generate_fingerprint_vector(song_a)
Vector B = generate_fingerprint_vector(song_b)
similarity = dot(A, B)  # cosine similarity

If similarity > 0.95 → likely near-duplicate
```

## Related Notes

- [[02-LLD/T4-Fingerprinting]]
- [[04-Tasks/T4-Fingerprinting]]
- [[04-Tasks/T6-Catalog-Service]]