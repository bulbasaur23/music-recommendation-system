---
tags: [concept, track/similarity]
track: similarity
task: 8
status: written
---
# Cosine Similarity

> Track 3: Similarity search & evaluation · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 8 (`app/similarity/index.py`)
> 📒 Learned in: [[Task 08 - Similarity engine]]

## Intuition
Two arrows can be compared by **where their tips are** (distance) or by **which way they point** (angle). Cosine similarity uses the angle. Two songs with the same *profile*, say "more bass than average, less brightness, steadier beat", point the same way even if one is a more extreme version of the other. For "does it sound alike?" the profile matters more than the intensity, and that's why recommenders use the angle.

## The maths / mechanism
$$\cos(a,b) = \frac{a\cdot b}{\lVert a\rVert\,\lVert b\rVert} = \frac{\sum_j a_j b_j}{\sqrt{\sum_j a_j^2}\,\sqrt{\sum_j b_j^2}} \in [-1, 1]$$

- **+1:** same direction, the same profile.
- **0:** at right angles, unrelated.
- **−1:** opposite, exactly the reverse profile (after z-scoring that means "unusual in the opposite ways").

**Worked example:** a = [1, 2, 3], b = [1, 2, 4].
- a·b = 1 + 4 + 12 = 17
- ‖a‖ = √14 = 3.742 and ‖b‖ = √21 = 4.583
- cos = 17 / 17.146 = **0.99146**

**For unit vectors it's just a dot product.** If ‖a‖ = ‖b‖ = 1, then cos(a, b) = a·b. That's why we normalise once, when the index is built. A query against the whole catalog then becomes one matrix-vector product, s = X q̂: n cosines in a single BLAS call.

**How it relates to Euclidean distance (for unit vectors):**

$$\lVert a-b\rVert^2 = \lVert a\rVert^2 + \lVert b\rVert^2 - 2\,a\cdot b = 2 - 2\cos(a,b)$$

So ranking by largest cosine is the same as ranking by smallest Euclidean distance. On the unit sphere the two agree, which is why pgvector's `<=>` (cosine distance = 1 − cos), `<->` (L2) and `<#>` (negative inner product) all give the same order for normalised vectors.

**Centring matters.** Cosine measured from the origin needs the origin to mean something. On raw features every song points the same way: our raw rhythm vectors averaged a cosine of **+1.000** between *every* pair. After z-scoring (see [[Feature Normalisation]]), the average pair scores about 0, and high cosines really mean "unusually alike".

## In this project
- **Per-group cosine:** every feature group gets its own cosine, q̂_g · x̂_g. These six numbers are the **breakdown** returned with every recommendation (`Neighbour.breakdown`, which always includes all six groups, even disabled ones).
- **The ranking score:** the mean of those cosines over the enabled groups (see [[Late Fusion of Feature Groups]]).
- **Speed:** the catalog matrix per group is unit-normalised once and made read-only. A query costs one `M_g @ q_g` per enabled group. Measured: 0.10 ms per query with all groups on 308 songs, including building the breakdown.
- **Real example** (Ozzy Osbourne, "Crazy Train", all groups): LINKIN PARK, "In the End" scored +0.784, with breakdown timbre +0.58, rhythm +0.87, harmony +0.75, dynamics +1.00, genre +0.84, clap +0.67.

## Pitfalls
- **Zero vectors.** cos(0, x) is 0/0. Our normalisation leaves an exactly-average song as the zero vector, so its dot products are 0 ("no opinion") instead of NaN.
- **Uncentred features.** Raw positive features all look alike (all cosines near +1). Centre first.
- **Magnitude is thrown away.** That's usually what we want. But "same profile, ten times louder" scores 1.0. If the absolute level matters, it must be a feature of its own. Here, loudness lives in the dynamics group.
- **float32 rounding.** Scores of identical vectors can come out as 0.99999994. Compare with a tolerance in tests and break ties deterministically (we sort equal scores by track id).

## Exercise
Two unit vectors have cosine 0.8. What is their Euclidean distance? If a third vector's distance to the first is 0.5, is it more or less similar than the second?

## Connects to
- [[Feature Normalisation]]
- [[kNN]]
- [[pgvector]]
- [[Embeddings]]
- [[Late Fusion of Feature Groups]]
- [[Contrastive Learning]]
