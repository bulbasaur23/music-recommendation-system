# librosa Feature Pipeline (03-Pipeline)

## Overview
Extracts musical characteristics from audio using librosa. Output feeds into:
- `track_embeddings.characteristic_json` (T1 DB schema)
- T8 on/off filter subcategories
- T8 explainability scores

## Analysis Pipeline

```
audio file → librosa.load(sr=22050, mono=True) → waveform [samples]
    │
    ├─► Timbre analysis
    │   ├─ MFCC (13 coeffs) → spectral envelope
    │   ├─ Spectral centroid → brightness
    │   ├─ Spectral bandwidth → spread
    │   ├─ Zero-crossing rate → noisiness
    │   └─ Spectral rolloff → energy distribution
    │
    ├─► Harmony analysis
    │   ├─ Chroma STFT (12 bins) → pitch classes
    │   ├─ Key estimation → strongest chroma bin
    │   ├─ HPSS → harmonic/percussive ratio
    │   └─ Chroma variance → chord complexity
    │
    ├─► Dynamics analysis
    │   ├─ RMS energy → loudness
    │   ├─ Peak-to-RMS → dynamic range
    │   └─ dB range → compression indicator
    │
    └─► Rhythm analysis
        ├─ Beat tracking → tempo (BPM)
        ├─ Onset strength → note attacks
        ├─ Beat count → rhythmic density
        └─ Tempogram → tempo variation
```

## Normalization to [0, 1] for Filter Weights

| Feature | Method | Range |
|---------|--------|-------|
| Brightness | Logistic centered at 2000 Hz centroid | [0, 1] |
| Loudness | Logistic centered at RMS 0.1 | [0, 1] |
| Tempo | Linear clip: (BPM-60)/120 | [0, 1] |

## Output Schema (characteristic_json)

```json
{
  "timbre": {
    "mfcc_mean": [0.1, -0.2, ...],
    "mfcc_std": [0.05, 0.1, ...],
    "spectral_centroid_mean": 2500.0,
    "spectral_brightness_normalized": 0.75,
    "zero_crossing_rate_mean": 0.05,
    "spectral_rolloff_mean": 4000.0
  },
  "harmony": {
    "chroma_mean": [0.1, 0.05, ...],
    "estimated_key": "C",
    "harmonic_ratio": 0.8,
    "chroma_variance": 0.02
  },
  "dynamics": {
    "rms_mean": 0.15,
    "loudness_normalized": 0.6,
    "peak_to_rms_ratio": 8.5,
    "dynamic_range_db": 45.0
  },
  "rhythm": {
    "tempo_bpm": 124.0,
    "tempo_normalized": 0.53,
    "onset_strength_mean": 0.3,
    "beat_count": 48
  }
}
```

## Related Notes

- [[02-LLD/T3-Characteristics]]
- [[04-Tasks/T3-Characteristics]]
- [[04-Tasks/T8-Filters-Explainability]]