---
tags: [concept, track/deep-learning]
track: deep-learning
task: 5
status: written
---
# Contrastive Learning

> Track 2: Deep learning & embeddings · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 5)** · code: (training happened at LAION; we use the result)
> 📒 Learned in: [[Task 05 - CLAP embeddings and zero-shot genre]]

## Intuition
How do you teach a network that a clip of distorted guitars "means" the words "heavy metal" without labelling genres? Show it millions of (audio, caption) pairs and train it on one simple game: **"which of these N captions belongs to this clip?"** To win, it must put each clip near its own caption and away from all the others. A shared meaning-space emerges as a side effect.

## The maths: InfoNCE / symmetric cross-entropy
A batch has N pairs. Two encoders map them to unit vectors: audio $a_i$, text $t_i$.

1. Similarity matrix: $S_{ij} = s \cdot (a_i \cdot t_j)$, N×N. The diagonal holds the true pairs; the $N^2 - N$ off-diagonal cells are **negatives**, free from the batch.
2. Each row is an N-way classification ("which caption?"); each column is the reverse ("which clip?"):

$$\mathcal{L} = -\frac{1}{2N}\sum_{i=1}^{N}\left[\log\frac{e^{S_{ii}}}{\sum_{j} e^{S_{ij}}} + \log\frac{e^{S_{ii}}}{\sum_{j} e^{S_{ji}}}\right]$$

3. Gradient descent raises $S_{ii}$ (pull together) and lowers every $S_{ij}$ (push apart).

**Why big batches matter:** more negatives = a harder game = finer distinctions. CLIP used N = 32,768.

**The temperature $s$** (`logit_scale`): cosines live in [−1, 1], so without scaling the softmax can never be confident ($e^{1}/e^{-1} ≈ 7.4$ at best). Multiplying by $s$ stretches the range. It's a **learned parameter**, stored as $\log s$ (so it stays positive), initialised at $1/0.07 ≈ 14.3$. In our checkpoint the trained value is **27.85**. We reuse it at inference for zero-shot.

## In our code
We don't train anything. We **inherit** the space this loss built, and the learned temperature (`HFClapBackend.logit_scale` = `logit_scale_a.exp()`).

## Exercise
With N = 4 and all cosines equal to 0, what's the loss? (log 4: pure guessing.) What if the diagonal is 1 and the rest −1, with s = 14.3?

## Connects to
- [[Embeddings]]
- [[CLAP]]
- [[Zero-shot Classification]]
- [[Cosine Similarity]]
- [[Transformers and HTSAT]]
