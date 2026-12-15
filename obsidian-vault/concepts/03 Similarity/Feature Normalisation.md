---
tags: [concept, track/similarity]
track: similarity
task: 8
status: written
---
# Feature Normalisation

> Track 3: Similarity search & evaluation · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 8 (`app/similarity/stats.py`, `app/similarity/index.py`)
> 📒 Learned in: [[Task 08 - Similarity engine]]

## Intuition
Picture comparing people by height in centimetres (around 170) and by shoe size in UK sizes (around 8). Compute a distance on the raw numbers and height decides almost everything, only because its numbers are bigger. Normalising puts every measurement into the same unit: "how unusual is this, compared with everyone else?"

A second, subtler problem matters even more for cosine similarity. Each raw vector also carries a **shared baseline**: every song has a tempo around 120 and a loudness around −20 dB. Measured from zero, all songs therefore point in roughly the same direction, so they all look alike. Subtracting the catalog average moves the origin to "the average song". After that, a vector says how *this* song differs from a typical one, and that difference is what similarity should compare.

## The maths / mechanism
For each group g (timbre, rhythm, …) and each dimension j, over the N catalog songs:

$$\mu_j = \frac{1}{N}\sum_{i=1}^{N} x_{ij},\qquad \sigma_j = \sqrt{\frac{1}{N}\sum_{i=1}^{N}(x_{ij}-\mu_j)^2}$$

$$z_{ij} = \frac{x_{ij}-\mu_j}{\sigma_j}\quad(\text{mean 0, std 1 in every dimension}),\qquad \hat{x}_i = \frac{z_i}{\lVert z_i\rVert}\quad(\text{length 1 per group})$$

- **σ = 0** (a feature that never varies) would divide by zero. We divide by 1 instead (`STD_FLOOR`), so the dimension becomes 0 and says nothing.
- **‖z‖ = 0** (a song exactly at the average in a group) has no direction. It stays the zero vector, so its cosine with everything is 0 ("no opinion") instead of NaN (`NORM_FLOOR`).
- After the unit-length step, cosine similarity is simply a dot product: q̂·x̂.

**Worked example** (computed; two features on very different scales):

| Song | tempo | ZCR | z(tempo) | z(ZCR) |
|---|---|---|---|---|
| A | 120 | 0.05 | −0.815 | −0.815 |
| B | 124 | 0.15 | −0.593 | +1.408 |
| C | 160 | 0.06 | +1.408 | −0.593 |

μ = (134.67, 0.0867) and σ = (17.99, 0.045).
- On the **raw** numbers, cos(A, B) and cos(A, C) are both 1.0000 to four decimals. Tempo dwarfs ZCR, and all three vectors point almost straight along the tempo axis, so every song looks identical.
- After the **z-score**, cos(A, B) = cos(A, C) = −0.377 and cos(B, C) = −0.715. B is unusual in ZCR, C is unusual in tempo, and both features now count.

**Why centring makes the scores discriminative.** In centred data Σᵢ zᵢ = 0. The sum of all pairwise dot products is ‖Σᵢ zᵢ‖² = 0, so the *average* similarity is about 0. Measured on our 308 songs, the mean pairwise cosine per group was:

| Group | raw | z-scored |
|---|---|---|
| rhythm | **+1.000** | −0.001 |
| timbre | +0.982 | −0.000 |
| dynamics | +0.978 | +0.007 |
| harmony | +0.877 | +0.004 |
| clap | +0.651 | +0.002 |
| genre | +0.522 | +0.031 |

On raw rhythm, every pair of songs scores about +1.000, so ranking by rhythm was essentially noise.

## In this project
- **Statistics:** the catalog statistics (μ, σ, the number of songs) live in `feature_stats`, keyed by `(feature_version, group_name)`.
- **Computing them:** `recompute_stats()` computes them in float64 and upserts them. `refresh_stats_if_stale()` only does it when the stored stats no longer describe the catalog (missing, or a different song count).
  - Every crawl ends with `refresh_stats_if_stale()`, even a failed one, so songs stored before a crash still count, and a crawl after a killed one repairs the stats.
  - `uv run python -m app.worker stats` runs it on demand.
- **Using them:** `SimilarityIndex` loads them and normalises the whole catalog once, when the index is built. Queries are normalised with the **same** statistics. An upload is z-scored against the catalog, never against itself.
- **Which groups:** all **six** groups are z-scored, including CLAP and genre. The original spec said "librosa groups only", but measurement disagreed. Genre P@10 by normalisation:

  | Group | raw | centre only | z-score |
  |---|---|---|---|
  | CLAP | 0.180 | 0.199 | 0.200 |
  | genre | 0.123 | 0.129 | 0.152 |
  | timbre | 0.080 | 0.087 | 0.122 |
  | rhythm | 0.072 | 0.070 | 0.090 |
  | harmony | 0.062 | 0.061 | 0.068 |
  | dynamics | 0.072 | 0.075 | 0.086 |

  Chance is 0.046. z-score was never worse in any group.
- **No clipping:** clipping at ±5σ changed nothing measurable. The largest |z| was 11.2, the dynamic range of "Chicken Fried", so we don't clip.
- **Why stored, not recomputed per request:** the statistics must be identical for the catalog and the query. Storing them also makes results reproducible and lets an API process start without scanning the catalog. If none are stored, `build_index` computes them in memory and logs `feature_stats_missing`.

## Pitfalls
- **Stale statistics.** The catalog grows, so μ and σ drift. Recomputing after each crawl that adds songs keeps them current. A running index keeps the statistics it was built with until it is rebuilt (Task 9 swaps in a new index).
- **Train/serve skew.** Normalising a query with its *own* statistics, or the catalog with different ones, silently breaks every score. There is one code path (`_zscore_unit`) for both.
- **Tiny catalogs.** σ from 2–3 songs is meaningless. Below 2 songs we store nothing and fall back to identity statistics (μ = 0, σ = 1).
- **Feature version.** Statistics belong to one `FEATURE_VERSION`. Mixing versions mixes different feature definitions.
- **Outliers.** One extreme song inflates σ and squashes everyone else's z. That's acceptable here (clipping didn't help), but watch it as the catalog grows.

## Exercise
A feature has μ = 0.2 and σ = 0 in the catalog (every song has exactly 0.2). An upload has 0.9 for it. What z does the upload get in our code, and why is that the right answer rather than "+∞, wildly unusual"?

## Connects to
- [[Cosine Similarity]]
- [[kNN]]
- [[Late Fusion of Feature Groups]]
- [[Relational Modelling]]
- [[Upserts and ON CONFLICT]]
- [[Embeddings]]
