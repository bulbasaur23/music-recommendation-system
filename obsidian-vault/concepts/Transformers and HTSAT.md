---
tags: [concept, track/deep-learning]
track: deep-learning
task: 5
status: planned
---
# Transformers and HTSAT

> Track 2: Deep learning & embeddings · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 5**

## In one paragraph
A **transformer** processes a sequence of tokens with **self-attention**: each token builds its representation as a weighted mix of all others (weights = softmax(QKᵀ/√d)). **HTSAT** (Hierarchical Token-Semantic Audio Transformer) is CLAP's audio encoder: it splits a mel spectrogram into patches (tokens) and uses windowed, hierarchical attention (Swin-style) to stay efficient on long audio.

## Why it matters in this project
What actually runs when we call CLAP on CPU, and why it needs ~1–2 GB RAM and benefits from loading once at startup.

## Connects to
- [[CLAP]]
- [[Mel Scale and Mel Spectrogram]]
- [[Embeddings]]
- [[FastAPI Internals]]
