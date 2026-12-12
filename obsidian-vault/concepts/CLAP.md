---
tags: [concept, track/deep-learning]
track: deep-learning
task: 5
status: planned
---
# CLAP

> Track 2: Deep learning & embeddings · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 5**

## In one paragraph
**Contrastive Language-Audio Pretraining** (LAION): an audio encoder + a text encoder trained contrastively on (audio, caption) pairs, so both map into **one shared 512-D space**. We use `laion/larger_clap_music` (music-specific) via Hugging Face `transformers`, with 48 kHz audio input.

## Why it matters in this project
Gives two feature groups: the **clap** audio embedding (overall sound) and **genre** via zero-shot text prompts.

## Connects to
- [[Contrastive Learning]]
- [[Embeddings]]
- [[Transformers and HTSAT]]
- [[Zero-shot Classification]]
- [[Mel Scale and Mel Spectrogram]]
