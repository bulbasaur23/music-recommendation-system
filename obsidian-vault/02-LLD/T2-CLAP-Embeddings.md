# T2 - CLAP Embedding Service (LLD)

## Objective
Build the CLAP embedding service that converts audio files and text queries into 512-dimensional vectors in the same embedding space.

## Why It Matters
CLAP is the core embedding model. Both audio uploads and text searches produce vectors that pgvector HNSW can compare. This enables cross-modal search (type "dark ambient" → find similar-sounding songs).

## Model: laion/larger_clap_general

| Property | Value |
|----------|-------|
| HuggingFace ID | `laion/larger_clap_general` |
| Embedding dimension | 512 |
| Audio sample rate | 48 kHz |
| Modality | Audio + Text (contrastive pretraining) |
| Device | CPU (default), CUDA (optional) |

## Class: CLAPEmbeddingService

### Methods

| Method | Input | Output | Description |
|--------|-------|--------|-------------|
| `load_model()` | — | — | Downloads/loads CLAP weights from HuggingFace |
| `embed_audio(audio_path)` | `str` or `Path` | `np.ndarray[512]` | Load audio, resample to 48kHz, encode → normalized vector |
| `embed_audio_batch(audio_paths)` | `List[str/Path]` | `np.ndarray[n, 512]` | Batch audio embeddings with padding |
| `embed_text(text)` | `str` | `np.ndarray[512]` | Encode text query → normalized vector |
| `embed_text_batch(texts)` | `List[str]` | `np.ndarray[n, 512]` | Batch text embeddings |
| `cosine_similarity(a, b)` | `np.ndarray`, `np.ndarray` | `float` | Dot product (embeddings are pre-normalized) |

### Audio Preprocessing Pipeline

```
audio file → torchaudio.load → [channels, samples]
    ↓
if stereo → torch.mean(channel dim) → [1, samples] (mono)
    ↓
if sample_rate != 48000 → torchaudio.transforms.Resample → [1, samples @ 48kHz]
    ↓
ClapProcessor(audios=waveform, sampling_rate=48000) → model inputs
    ↓
ClapModel.get_audio_features() → [1, 512]
    ↓
L2 normalize → [512] float32
```

### Text Preprocessing Pipeline

```
text string → ClapProcessor(text=[text]) → tokenized inputs
    ↓
ClapModel.get_text_features() → [1, 512]
    ↓
L2 normalize → [512] float32
```

### Singleton Pattern

`get_clap_service()` returns a module-level singleton so the model isn't reloaded on every request.

## Code Files

- `embedding/clap_service.py` — Main service class + singleton
- `embedding/__init__.py` — Package init
- `tests/test_clap_service.py` — Unit tests with mocked model
- `tests/conftest.py` — Shared fixtures (dummy audio file)

## Definition of Done

- [ ] `embedding/clap_service.py` created with all methods
- [ ] Unit tests written and passing (with mocked CLAP model)
- [ ] Audio preprocessing handles: mono conversion, resampling to 48kHz
- [ ] Text preprocessing handles: empty string validation, batching
- [ ] Embeddings are L2-normalized (unit norm)
- [ ] Singleton pattern works correctly
- [ ] Committed and pushed to GitHub

## Related Obsidian Notes

- [[01-HLD/Architecture]]
- [[03-Pipeline/CLAP-Pipeline]]
- [[04-Tasks/T2-CLAP-Embeddings]]
- [[02-LLD/T1-Database-Schema]] (embeddings stored in track_embeddings)

## Notes

- CLAP model is ~300MB; first load downloads from HuggingFace
- CPU inference is slower (~1-2s per audio file); GPU recommended for production
- Embeddings are L2-normalized so cosine similarity = dot product
- The `load_model=False` flag allows instantiation without downloading weights (for testing)