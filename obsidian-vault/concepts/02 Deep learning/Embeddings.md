---
tags: [concept, track/deep-learning]
track: deep-learning
task: 5
status: written
---
# Embeddings

> Track 2: Deep learning & embeddings · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 5)** · code: `app/audio/clap.py`
> 📒 Learned in: [[Task 05 - CLAP embeddings and zero-shot genre]]

## Intuition
An **embedding** is a learned function $f(x) \to \mathbb{R}^d$ that places things as points so that *similar things land close together*. Words, images, songs: once they're points, "find similar" becomes "find nearby", which is plain geometry.

Unlike our librosa features, no single dimension has a human meaning ("dimension 37 = distortion"). Meaning lives in **directions and distances**: the space is shaped by training, not designed.

## The maths
**Cosine similarity**, the angle between two vectors:

$$\cos\theta = \frac{a \cdot b}{\lVert a\rVert\,\lVert b\rVert} \in [-1, 1]$$

If every vector is **L2-normalised** ($\hat a = a / \lVert a\rVert$, length 1, a point on the unit hypersphere), cosine is just the dot product $\hat a \cdot \hat b$. That's why CLAP normalises its outputs and why our kNN (Task 8) can be one matrix multiply.

**Averaging embeddings** (our songs = several 10 s chunks): the mean of unit vectors $\bar v = \frac1n \sum \hat v_i$ points to the chunks' "centre of mass", but its length is < 1. The more the chunks disagree, the shorter it is ($\lVert\bar v\rVert = 1$ only if all chunks are identical). We **re-normalise** it back onto the sphere so it is comparable with every other song.

## In our code
`ClapEmbedder.analyze`: normalise each chunk embedding → mean → normalise again. The 512 numbers go in `track_features.clap` (pgvector).

## Pitfalls
- Comparing un-normalised vectors with dot products silently favours "long" vectors (loud, or simply more confident ones).
- Embeddings from *different models* (or different checkpoints of one model) live in different spaces and are **not comparable**. That's one reason we pin the model revision, and why changing it means bumping `FEATURE_VERSION`.

## Exercise
Average two orthogonal unit vectors in 2-D: what's the length of the mean? (≈0.707.) What happens with 100 random 512-D unit vectors?

## Connects to
- [[Contrastive Learning]]
- [[CLAP]]
- [[Cosine Similarity]]
- [[kNN]]
- [[Feature Normalisation]]
- [[pgvector]]
