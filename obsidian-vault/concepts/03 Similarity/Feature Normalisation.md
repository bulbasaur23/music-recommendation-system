---
tags: [concept, track/similarity]
track: similarity
task: 8
status: planned
---
# Feature Normalisation

> Track 3: Similarity search & evaluation · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 8**
> 📌 Planned for: [[Task 08 - Similarity engine]]

## In one paragraph
Features live on wildly different scales (tempo ≈ 120, ZCR ≈ 0.05). Without scaling, distance is dominated by the largest numbers. **Z-score**: z = (x − μ)/σ using **catalog** statistics (stored in `feature_stats`), so every dimension has mean 0 and std 1. Then **L2-normalise** each group vector to length 1, so cosine similarity = dot product.

## Why it matters in this project
Applied to every librosa group before kNN. Stats are recomputed by the worker and versioned.

## Exercise
_Added when this note is written in depth in [[Task 08 - Similarity engine]]._

## Connects to
- [[Cosine Similarity]]
- [[kNN]]
- [[Late Fusion of Feature Groups]]
- [[Relational Modelling]]
