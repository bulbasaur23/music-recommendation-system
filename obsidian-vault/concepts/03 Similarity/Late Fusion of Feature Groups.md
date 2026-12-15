---
tags: [concept, track/similarity]
track: similarity
task: 8
status: written
---
# Late Fusion of Feature Groups

> Track 3: Similarity search & evaluation · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 8 (`SimilarityIndex._search`)
> 📒 Learned in: [[Task 08 - Similarity engine]]

## Intuition
A panel of six judges each rates how alike two songs are, on one aspect only: timbre, rhythm, harmony, dynamics, genre, overall sound (CLAP). The final score is the **average of their verdicts**. The on/off filters decide which judges sit on the panel, and the breakdown shows every judge's verdict. That's **late fusion**: combine the *scores*.

The alternative, **early fusion**, staples all the features into one long vector and compares that. It's like one judge reading all six reports at once, where the longest report (CLAP, 512 numbers) dominates.

## The maths / mechanism
$$\text{score}(q,x) = \frac{1}{|G|}\sum_{g\in G}\hat{q}_g\cdot\hat{x}_g\qquad G = \text{enabled groups},\ \hat{\ } = \text{z-scored, unit length}$$

- **Every group has equal weight 1/|G|, whatever its dimension.** Each term is a cosine in [−1, 1], so 8-dim dynamics counts as much as 512-dim CLAP.
- **Turning a filter off removes a term.** It doesn't change any vector, so the catalog matrices never change. 2⁶ − 1 = 63 filter combinations, one code path.
- **The same thing as one masked dot product.** Concatenate the unit group vectors, set the disabled groups to 0 in the query only, and the dot product is Σ_{g∈G} q̂_g·x̂_g. That's why a single matrix layout serves every filter combination.

**Early fusion, by contrast.** Concatenate the z-scored features into one vector and unit-normalise it once. Group g's share of the vector's squared length is then about d_g / Σd, since each z-scored dim has variance 1. Measured on our catalog, the weight per group in early fusion was:

| clap | timbre | harmony | rhythm | genre | dynamics |
|---|---|---|---|---|---|
| **78.5%** | 8.4% | 5.8% | 3.2% | 2.8% | 1.2% |

## In this project
- **Code:** `SimilarityIndex._search` computes `scores = sum(M_g @ q_g for g in enabled) / len(enabled)`. Each `Neighbour` carries the score and a breakdown of all six group cosines; the UI (Task 10) shows that breakdown.
- **Measured genre P@10 on 308 songs** (iTunes genre as the label; chance 0.046):

  | Ranking | P@10 |
  |---|---|
  | clap only | 0.195 |
  | **early fusion** (one concatenated z-vector) | 0.194 |
  | clap + genre | 0.171 |
  | **late fusion, all six** (our default) | 0.146 |
  | librosa four (timbre, rhythm, harmony, dynamics) | 0.100 |

**How to read this honestly:**
- Early fusion only "wins" because it is ≈ CLAP alone: 78.5% of its weight. Under early fusion, the filters would barely matter, and timbre or dynamics could never move a result. That defeats the product's promise ("similar by timbre, rhythm, harmony, dynamics…").
- Late fusion's lower genre score is the cost of giving the hand-made librosa groups an equal say. Genre-label agreement is also only a *proxy*. "Crazy Train" (Metal) → Linkin Park (Alternative), The Killers (Rock) and Breaking Benjamin (Hard Rock) count as misses, though a listener would accept them.
- **Follow-up for Task 12:** evaluate default *weights* or a different default filter set (for example, CLAP + genre on by default). The spec keeps the user controls on/off (no sliders).

## Pitfalls
- **Dimension dominance** in early fusion (above). Late fusion's per-group normalisation is what prevents it.
- **Equal weight ≠ equal quality.** A noisy group dilutes a good one. That's what we measured.
- **Uncentred groups** add a constant to every score. Raw rhythm cosines were about +1.000 for every pair, so the term shifted everything equally and helped nothing. Z-scoring fixes it ([[Feature Normalisation]]).
- **Empty filter set:** at least one group must be on. Otherwise `ValueError("enable at least one feature group")`, which the API maps to a 4xx.

## Exercise
With all six groups on, song X scores rhythm +1.00 and 0 in every other group. Song Y scores +0.30 in all six. Which ranks higher, and what does that say about the effect of switching off everything except rhythm?

## Connects to
- [[Cosine Similarity]]
- [[kNN]]
- [[Feature Normalisation]]
- [[MFCC]]
- [[Chroma]]
- [[CLAP]]
- [[Evaluating Recommenders]]
