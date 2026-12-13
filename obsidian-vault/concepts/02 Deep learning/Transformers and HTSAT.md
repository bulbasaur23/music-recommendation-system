---
tags: [concept, track/deep-learning]
track: deep-learning
task: 5
status: written
---
# Transformers and HTSAT

> Track 2: Deep learning & embeddings · Back to [[MENTOR]] · [[Concept Map]] · ✅ **Written (Task 5)** · code: `app/audio/clap_hf.py` (inside `ClapModel`)
> 📒 Learned in: [[Task 05 - CLAP embeddings and zero-shot genre]]

## Intuition
A **transformer** turns an input into a sequence of tokens and lets every token gather information from every other token (**self-attention**), layer after layer. For text the tokens are word pieces; for audio they are **patches of a spectrogram**, like tiles of an image.

## The maths: self-attention
Each token vector $x_i$ is projected three ways with learned matrices: query $q_i = W_Q x_i$, key $k_i = W_K x_i$, value $v_i = W_V x_i$. Then:

$$\text{Attention}(Q,K,V) = \text{softmax}\!\left(\frac{QK^\top}{\sqrt{d}}\right)V$$

- $q_i \cdot k_j$: how relevant token j is to token i (a learned "search").
- $\sqrt d$: dot products of d-dim vectors grow like √d; dividing keeps softmax out of its flat, saturated regions.
- Output i = a relevance-weighted mix of all values. A kick-drum patch can "look at" the bass at the same moment and at the next beat.
- **Multi-head**: several attention maps in parallel, each free to specialise (rhythm, pitch, texture…).

Plus residual connections + layer norm + a small MLP per token, stacked many times.

**Cost:** attention over n tokens is $O(n^2)$. A 10 s spectrogram makes thousands of patches.

## HTSAT: a hierarchical (Swin) audio transformer
- Input: CLAP's log-mel spectrogram (48 kHz, **64 mel bands**, 50 Hz–14 kHz, 10 ms hop, 10 s), cut into patches.
- **Windowed attention**: attend only within local windows (cheap), with windows shifted between layers so information still flows across them.
- **Patch merging** between 4 stages (depths **[2, 2, 6, 2]**, attention heads [4, 8, 16, 32], window 8, from our checkpoint's config): each stage halves the resolution and widens the receptive field, like a CNN going from "this note" to "this bar" to "this passage".
- **Feature fusion** (our checkpoint is a *fused* model): for clips longer than 10 s, the input is a downsampled view of the whole clip plus 3 random 10 s crops, merged by an attention-based fusion module. Our clips are always ≤ 10 s, so the fusion branch is off (see [[CLAP]] for the random-flag trap).
- The final tokens are pooled into one vector, then a **projection head** maps it to the shared 512-D space.

The text side is **RoBERTa** (12 layers, hidden size 768), with its own projection head (768 → 512 → 512, ReLU in between) to the same 512-D space.

## In our code
`ClapModel.get_audio_features(...)` runs HTSAT + projection. In transformers v5 it returns an output object; `.pooler_output` holds the already-normalised embeddings. We run it under `torch.inference_mode()` (no gradient bookkeeping) in batches of 8 chunks on CPU.

## Exercise
For n = 1,000 tokens, how many attention scores does full attention compute per head? (10⁶.) With windows of 64 tokens? (≈ 1,000 × 64 = 64,000.)

## Connects to
- [[CLAP]]
- [[Mel Scale and Mel Spectrogram]]
- [[Embeddings]]
- [[FastAPI Internals]]
- [[Contrastive Learning]]
