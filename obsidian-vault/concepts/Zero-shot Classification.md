---
tags: [concept, track/deep-learning]
track: deep-learning
task: 5
status: planned
---
# Zero-shot Classification

> Track 2: Deep learning & embeddings · Back to [[MENTOR]] · [[Concept Map]] · 📌 **Planned: written in depth in Task 5**

## In one paragraph
Classify **without training a classifier**: embed each label as text ("a rock song", "a jazz song", …), embed the audio, compute cosine similarities, then softmax them into probabilities. It works because contrastive training aligned audio and text in one space. The result depends on the prompt wording (*prompt engineering*).

## Why it matters in this project
The **genre** group: a ~15-dim probability vector. It works for uploads, which have no iTunes metadata.

## Connects to
- [[CLAP]]
- [[Contrastive Learning]]
- [[Cosine Similarity]]
- [[Evaluating Recommenders]]
