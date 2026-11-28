# T3 - librosa Characteristics Analyzer (LLD)

## Objective
Build the librosa-based audio characteristics analyzer that extracts timbre, harmony, dynamics, and rhythm features from audio files. Outputs normalized statistics per characteristic group for on/off filtering and explainability.

## Why It Matters
This is the bridge between raw audio and the filter system. T8's on/off toggles (brightness, warmth, tempo, loudness, etc.) are powered by the features extracted here. These stats are also stored in `track_embdings.characteristic_json` for explainability.

## Class: CharacteristicsAnalyzer

### Methods

| Method | Input | Output | Description |
|--------|-------|--------|-------------|
| `analyze(audio_path)` | `str` or `Path` | `Dict[str, dict]` | Full analysis → {timbre, harmony, dynamics, rhythm} |
| `get_characteristic_groups()` | — | `List[str]` | Returns ["timbre", "harmony", "dynamics", "rhythm"] |
| `get_filter_subcategories()` | — | `Dict[str, List[str]]` | Subcategories per group for UI toggles |

### Feature Extraction Details

#### Timbre — Tonal quality / color

| Feature | librosa function | Meaning |
|---------|-----------------|---------|
| MFCC mean/std (13 coeffs) | `librosa.feature.mfcc` | Spectral envelope shape |
| Spectral centroid mean/std | `librosa.feature.spectral_centroid` | Brightness (higher = brighter) |
| Spectral bandwidth mean | `librosa.feature.spectral_bandwidth` | Spread around centroid |
| Zero-crossing rate mean | `librosa.feature.zero_crossing_rate` | Noisiness / percussiveness |
| Spectral rolloff mean | `librosa.feature.spectral_rolloff` | Frequency below which most energy lies |
| Brightness normalized | Custom logistic | 0-1 score centered at 2000 Hz |

#### Harmony — Pitch content / chords / key

| Feature | librosa function | Meaning |
|---------|-----------------|---------|
| Chroma mean/std (12 bins) | `librosa.feature.chroma_stft` | Pitch class profile |
| Estimated key | argmax of chroma | C, C#, D, ..., B |
| Harmonic ratio | `librosa.effects.hpss` | Harmonic vs percussive energy ratio |
| Chroma variance | numpy | Chord stability / complexity |

#### Dynamics — Loudness / volume variation

| Feature | librosa function | Meaning |
|---------|-----------------|---------|
| RMS mean/std | `librosa.feature.rms` | Perceived loudness |
| Peak-to-RMS ratio | numpy | Dynamic range / compression |
| Dynamic range (dB) | `librosa.amplitude_to_db` | Loud vs quiet spread |
| Loudness normalized | Custom logistic | 0-1 score |

#### Rhythm — Tempo / beats / onsets

| Feature | librosa function | Meaning |
|---------|-----------------|---------|
| Tempo (BPM) | `librosa.beat.beat_track` | Estimated tempo |
| Tempo normalized | Custom clip | 0-1 (60 BPM = 0, 180 BPM = 1) |
| Onset strength mean/std | `librosa.onset.onset_strength` | Note attack strength |
| Beat count | `librosa.beat.beat_track` | Number of detected beats |
| Tempogram mean | `librosa.feature.tempogram` | Tempo variation over time |

### Filter Subcategories (for T8 on/off toggles)

| Group | Subcategories |
|-------|--------------|
| timbre | brightness, warmth, roughness, vocal_like |
| harmony | major_minor, chord_complexity, key_stability |
| dynamics | loudness, dynamic_range, compression |
| rhythm | tempo, beat_strength, syncopation |

### Normalization

- **Brightness**: Logistic function centered at 2000 Hz spectral centroid
- **Loudness**: Logistic function centered at RMS 0.1
- **Tempo**: Linear clip, 60 BPM = 0.0, 180 BPM = 1.0

All normalized values are in [0, 1] range for use as filter weights.

### Code Files

- `features/characteristics.py` — Main analyzer class + singleton
- `features/__init__.py` — Package init
- `tests/test_characteristics.py` — Unit tests with dummy WAV file
- `tests/conftest.py` — Already exists (shared fixtures)

### Definition of Done

- [ ] `features/characteristics.py` created with all four analysis methods
- [ ] Timbre: MFCC, spectral centroid, bandwidth, ZCR, rolloff, brightness
- [ ] Harmony: chroma, key, harmonic ratio, variance
- [ ] Dynamics: RMS, peak-to-RMS, dynamic range, loudness
- [ ] Rhythm: tempo, onset strength, beat count, tempogram
- [ ] Normalized values in [0, 1] range
- [ ] `get_filter_subcategories()` returns UI-ready subcategory lists
- [ ] Unit tests pass
- [ ] Committed and pushed to GitHub

### Related Obsidian Notes

- [[01-HLD/Architecture]]
- [[02-LLD/T1-Database-Schema]] (characteristic_json stored in track_embeddings)
- [[04-Tasks/T3-Characteristics]]
- [[04-Tasks/T8-Filters-Explainability]] (uses these subcategories)

### Notes

- Default sample rate: 22050 Hz (librosa resamples automatically)
- Audio is converted to mono before analysis
- Empty/silent files raise ValueError
- Singleton pattern via `get_analyzer()`
- Next task: T4 — Audio fingerprinting & deduplication