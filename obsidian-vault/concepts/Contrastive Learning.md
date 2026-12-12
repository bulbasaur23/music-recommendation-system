---
tags: [concept, track/deep-learning]
track: deep-learning
task: 5
status: planned
---
# Contrastive Learning

> Track 2: Deep learning & embeddings · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 5**

## In one paragraph
Train two encoders so that **matching pairs** (an audio clip and its caption) get similar embeddings and **non-matching pairs** get dissimilar ones. Using a batch of N pairs, the **InfoNCE loss** is a softmax cross-entropy over the N×N similarity matrix: the correct pair should win each row and column. Temperature τ controls how sharp the softmax is. CLIP did this for images; CLAP does it for audio.

## Why it matters in this project
Explains *why* CLAP embeddings put similar-sounding music close together, and why text prompts work for zero-shot genre.

## Connects to
- [[Embeddings]]
- [[CLAP]]
- [[Zero-shot Classification]]
- [[Cosine Similarity]]
