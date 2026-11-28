# Task: T3 - librosa Characteristics Analyzer

## Objective
Build the librosa-based audio characteristics analyzer that extracts timbre, harmony, dynamics, and rhythm features from audio files.

## Why It Matters
Powers T8's on/off filter toggles and explainability. Features are stored in `track_embeddings.characteristic_json` for per-song characteristic data.

## Inputs
- Audio file (wav, mp3, flac, etc.)
- `librosa` library (from requirements.txt)

## Outputs
- `features/characteristics.py` — CharacteristicsAnalyzer class
- `features/__init__.py`
- `tests/test_characteristics.py` — Unit tests
- Obsidian LLD: `obsidian-vault/02-LLD/T3-Characteristics.md`
- Obsidian Pipeline: `obsidian-vault/03-Pipeline/librosa-Features.md`

## Definition of Done
- [ ] CharacteristicsAnalyzer class created
- [ ] `analyze()` returns {timbre, harmony, dynamics, rhythm}
- [ ] Timbre: MFCC, spectral centroid, bandwidth, ZCR, rolloff, brightness
- [ ] Harmony: chroma, key, harmonic ratio, variance
- [ ] Dynamics: RMS, peak-to-RMS, dynamic range, loudness
- [ ] Rhythm: tempo, onset strength, beat count, tempogram
- [ ] Normalized values in [0, 1] range
- [ ] `get_filter_subcategories()` returns subcategory lists
- [ ] Unit tests pass with dummy WAV file
- [ ] Committed and pushed to GitHub

## Code Files
- `features/characteristics.py` — main implementation
- `tests/test_characteristics.py` — unit tests

## Related Obsidian Notes
- [[02-LLD/T3-Characteristics]]
- [[03-Pipeline/librosa-Features]]
- [[01-HLD/Architecture]]

## Notes
- Default sample rate: 22050 Hz
- Mono conversion applied automatically
- Empty/silent files raise ValueError
- Next task: T4 — Audio fingerprinting & deduplication