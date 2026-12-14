---
tags: [concept, track/similarity]
track: similarity
task: 8
status: planned
---
# kNN

> Track 3: Similarity search & evaluation · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 8**
> 📌 Planned for: [[Task 08 - Similarity engine]]

## In one paragraph
**k-nearest neighbours**: return the k catalog items closest to the query. **Exact (brute force)**: compare with all N items, O(N·d) per query; at N = 10k, d ≈ 700 that's ~7M multiply-adds, a few ms with numpy matrix multiplication. **Approximate (ANN)** methods (HNSW graphs, IVF clusters) trade a little recall for big speed at millions of items. Why we chose exact, with measured timings: [[Exact vs Approximate Nearest Neighbour Search]].

## Why it matters in this project
Our recommender: exact numpy kNN over an in-memory matrix, recomputed per query because the on/off filters change which groups count.

## Exercise
_Added when this note is written in depth in [[Task 08 - Similarity engine]]._

## Connects to
- [[Cosine Similarity]]
- [[Feature Normalisation]]
- [[Late Fusion of Feature Groups]]
- [[pgvector]]
- [[Indexes and Query Plans]]
- [[Exact vs Approximate Nearest Neighbour Search]]
