# CLAP Pipeline (03-Pipeline)

## Overview
CLAP (Contrastive Language-Audio Pretraining) embeds audio and text into the same 512-dimensional vector space. This enables:
- Audio → vector (for uploaded files and iTunes previews)
- Text → vector (for text-to-audio search)
- Cross-modal comparison (text query vs. audio catalog)

## Audio Embedding Pipeline

```
Step 1: Load audio
  torchaudio.load(path) → waveform [channels, samples], sample_rate

Step 2: Mono conversion
  if channels > 1: torch.mean(dim=0) → [1, samples]

Step 3: Resample to 48 kHz
  if sample_rate != 48000: torchaudio.transforms.Resample → [1, samples @ 48k]

Step 4: CLAP processor
  ClapProcessor(audios=waveform, sampling_rate=48000, return_tensors="pt")
  → input_features, attention_mask

Step 5: CLAP model forward
  ClapModel.get_audio_features() → [batch, 512]

Step 6: L2 normalization
  torch.nn.functional.normalize(p=2, dim=-1) → unit norm vectors
```

## Text Embedding Pipeline

```
Step 1: Tokenize
  ClapProcessor(text=[query], return_tensors="pt", padding=True)
  → input_ids, attention_mask

Step 2: CLAP model forward
  ClapModel.get_text_features() → [batch, 512]

Step 3: L2 normalization
  → unit norm vectors
```

## Cross-Modal Search

Because audio and text share the same embedding space:

```
text_query_embedding = CLAP.embed_text("upbeat jazz")
audio_embedding     = CLAP.embed_audio("song.mp3")

similarity = dot(text_query_embedding, audio_embedding)  # cosine similarity
```

## Performance Characteristics

| Metric | CPU | GPU (CUDA) |
|--------|-----|------------|
| Model load | ~10-30s (download + load) | ~10-30s |
| Single audio embedding | ~1-3s | ~200-500ms |
| Single text embedding | ~100-300ms | ~50-100ms |
| Memory usage | ~2-4GB | ~2-4GB VRAM |

## Related Notes

- [[02-LLD/T2-CLAP-Embeddings]]
- [[04-Tasks/T2-CLAP-Embeddings]]
- [[01-HLD/Architecture]]