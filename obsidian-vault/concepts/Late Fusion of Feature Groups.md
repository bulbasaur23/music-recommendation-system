---
tags: [concept, track/similarity]
track: similarity
task: 8
status: planned
---
# Late Fusion of Feature Groups

> Track 3: Similarity search & evaluation · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 8**

## In one paragraph
Instead of concatenating all features into one vector (*early fusion*), compute similarity **per group** and combine the scores (*late fusion*): score = mean over enabled groups g of cos(q_g, x_g). Each group counts equally no matter its dimension (512-D CLAP doesn't drown 12-D chroma), and toggling a filter simply drops a term.

## Why it matters in this project
This *is* the on/off filter mechanism, and it gives the per-group similarity breakdown shown in the UI.

## Connects to
- [[Cosine Similarity]]
- [[kNN]]
- [[Feature Normalisation]]
- [[MFCC]]
- [[Chroma]]
- [[CLAP]]
