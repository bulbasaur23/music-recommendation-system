---
tags: [concept, track/similarity]
track: similarity
task: 8
status: planned
---
# Cosine Similarity

> Track 3: Similarity search & evaluation · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 8**
> 📌 Planned for: [[Task 08 - Similarity engine]]

## In one paragraph
cos(a, b) = a·b / (‖a‖‖b‖): the cosine of the angle between vectors, from −1 (opposite) through 0 (unrelated) to 1 (same direction). It compares the **shape** of a profile, not its magnitude. For L2-normalised vectors it's just the dot product, and cosine distance = 1 − cos. Worked example: [1,2,3] vs [1,2,4] → 0.99146.

## Why it matters in this project
The similarity measure for every feature group; pgvector's `<=>` computes 1 − cos.

## Exercise
_Added when this note is written in depth in [[Task 08 - Similarity engine]]._

## Connects to
- [[Feature Normalisation]]
- [[kNN]]
- [[pgvector]]
- [[Embeddings]]
- [[Late Fusion of Feature Groups]]
