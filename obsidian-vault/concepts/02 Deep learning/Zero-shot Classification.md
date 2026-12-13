---
tags: [concept, track/deep-learning]
track: deep-learning
task: 5
status: written
---
# Zero-shot Classification

> Track 2: Deep learning & embeddings · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 5)** · code: `app/audio/clap.py`, `app/audio/genre_prompts.py`
> 📒 Learned in: [[Task 05 - CLAP embeddings and zero-shot genre]]

## Intuition
A normal classifier needs labelled examples per class. Because CLAP puts audio and text in one space, a **class can be defined by a sentence**: "heavy metal music". Classify a song by asking which sentence it is closest to. **Zero** training examples, hence "zero-shot".

## The maths
1. For each genre k, embed its prompt(s) → unit vector $t_k$.
2. Embed the song → unit vector $a$.
3. Logits: $z_k = s \cdot (a \cdot t_k)$, where $s$ is CLAP's learned temperature (27.85 in our checkpoint).
4. **Softmax** → probabilities:

$$p_k = \frac{e^{z_k}}{\sum_j e^{z_j}}$$

This is exactly one row of the contrastive training objective, reused as a classifier.

**Why the temperature matters:** song-to-prompt cosines are often close together (e.g. 0.31 vs 0.27). Without $s$ the probabilities would be nearly uniform; with $s$ the differences are amplified the way the model was trained to. A unit test shows the same cosines giving max p ≈ 0.6 at s = 1 but > 0.99 at s = 50.

**Numerical stability:** $e^{1000}$ overflows. Softmax is unchanged by subtracting a constant, so we compute $e^{z_k - \max z}$ (also tested).

## Prompt ensembling
Real results: Metallica → Metal 0.62, Beethoven → Classical 0.86 (slow tests).

Wording matters a lot ("metal" alone could mean the material). Each genre gets **3 phrasings** ("heavy metal music", "a metal song with distorted guitars", "an aggressive metal track"). Embed all, normalise, **average, re-normalise**: one robust vector per genre. That's a standard CLIP trick that usually adds a few points of accuracy.

## Our label set
Exactly the **18 iTunes seed genres**, checked at import time against `SEED_GENRES`. Because of that, Task 12 can *measure* zero-shot accuracy against iTunes' `primaryGenreName`.

## How it's used
The full **18-probability vector** is the `genre` feature group: two songs that are both "60% rock / 30% metal" are close in kNN, even if neither is 100% anything. The top-3 go in `raw` for display.

## Limitations
- Overlapping labels compete for probability (Rock vs Alternative vs Metal; Electronic vs Dance). That's fine for similarity (similar songs split similarly) but hurts top-1 accuracy.
- Labels like "World" or "Soundtrack" are vague as text prompts.

## Exercise
Change one genre's prompts and re-run the slow tests: how much do the top-3s move?

## Connects to
- [[CLAP]]
- [[Contrastive Learning]]
- [[Cosine Similarity]]
- [[Evaluating Recommenders]]
- [[Late Fusion of Feature Groups]]
- [[Embeddings]]
