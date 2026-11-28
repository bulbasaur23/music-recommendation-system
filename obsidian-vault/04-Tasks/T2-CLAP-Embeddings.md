# Task: T2 - CLAP Embedding Service (text + audio)

## Objective
Build the CLAP embedding service that converts audio files and text queries into 512-dimensional normalized vectors in the same embedding space.

## Why It Matters
CLAP is the core embedding model. Both audio uploads and text searches produce vectors comparable against the pgvector catalog. This enables cross-modal search.

## Inputs
- `core/config.py` (CLAP_MODEL_ID, DEVICE from T1)
- HuggingFace model `laion/larger_clap_general`

## Outputs
- `embedding/clap_service.py` — CLAPEmbeddingService class
- `embedding/__init__.py`
- `tests/test_clap_service.py` — Unit tests with mocked model
- `tests/conftest.py` — Shared test fixtures
- Obsidian LLD: `obsidian-vault/02-LLD/T2-CLAP-Embeddings.md`
- Obsidian Pipeline: `obsidian-vault/03-Pipeline/CLAP-Pipeline.md`

## Definition of Done
- [ ] CLAPEmbeddingService class created
- [ ] `embed_audio()` loads audio, resamples to 48kHz, returns 512-dim vector
- [ ] `embed_text()` returns 512-dim vector for text queries
- [ ] Batch methods work for audio and text
- [ ] Embeddings are L2-normalized
- [ ] `get_clap_service()` singleton works
- [ ] Unit tests pass with mocked model
- [ ] Committed and pushed to GitHub

## Code Files
- `embedding/clap_service.py` — main implementation
- `tests/test_clap_service.py` — unit tests

## Related Obsidian Notes
- [[02-LLD/T2-CLAP-Embeddings]]
- [[03-Pipeline/CLAP-Pipeline]]
- [[01-HLD/Architecture]]

## Notes
- Model is ~300MB; first load downloads from HuggingFace
- `load_model=False` enables testing without downloading weights
- Next task: T3 — librosa characteristics analyzer