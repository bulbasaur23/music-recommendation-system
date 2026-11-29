# Task: T4 - Audio Fingerprinting & Deduplication

## Objective
Build audio fingerprinting that generates a perceptual hash from audio spectral features, enabling duplicate detection before CLAP embedding and pgvector storage.

## Why It Matters
Prevents duplicate tracks from being embedded and stored multiple times. Saves pgvector storage, CLAP compute, and keeps the catalog clean.

## Inputs
- Audio file (wav, mp3, flac, etc.)
- `librosa` library (from requirements.txt)

## Outputs
- `ingestion/fingerprint.py` — AudioFingerprinter class
- `ingestion/__init__.py`
- `tests/test_fingerprint.py` — Unit tests
- Obsidian LLD: `obsidian-vault/02-LLD/T4-Fingerprinting.md`
- Obsidian Pipeline: `obsidian-vault/03-Pipeline/fingerprinting.md`

## Definition of Done
- [ ] AudioFingerprinter class created
- [ ] `generate_fingerprint()` returns SHA-256 hex (64 chars)
- [ ] Same audio → same hash (deterministic)
- [ ] Different audio → different hash
- [ ] `generate_fingerprint_vector()` returns 64-dim L2-normalized vector
- [ ] Empty/silent files raise ValueError
- [ ] Singleton `get_fingerprinter()` works
- [ ] Unit tests pass
- [ ] Committed and pushed to GitHub

## Code Files
- `ingestion/fingerprint.py` — main implementation
- `tests/test_fingerprint.py` — unit tests

## Related Obsidian Notes
- [[02-LLD/T4-Fingerprinting]]
- [[03-Pipeline/fingerprinting]]
- [[01-HLD/Architecture]]

## Notes
- Sample rate: 8,000 Hz (low rate is fine for fingerprinting)
- Projection seed=42 ensures deterministic fingerprints
- Next task: T5 — iTunes Search API client