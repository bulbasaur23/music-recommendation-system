---
tags: [concept, track/similarity]
track: similarity
task: 8
status: written
---
# Exact vs Approximate Nearest Neighbour Search

> Track 3: Similarity search & evaluation · Back to [[MENTOR]] · [[Concept Map]] · Decides how [[kNN]] is computed in Task 8 (`app/similarity/`)
> 📒 Learned in: [[Task 08 - Similarity engine]] (pre-task Q&A on 2026-12-14: "Why don't we use HNSW or Facebook's FAISS for faster indexing and retrieval?")

## Intuition
There are two ways to find the 10 songs closest to a query:

- **Exact (brute force):** measure the distance to *every* song and keep the best 10. It's like checking every house on the street. It's always right, and its cost grows linearly with the catalog.
- **Approximate (ANN):** build an index ahead of time that lets the search look at only a small, promising part of the catalog. It's like asking for directions, walking toward the right neighbourhood, and only checking houses there. It's very fast at millions of items, but it can occasionally miss a true neighbour.

**HNSW** is the most popular ANN index. **FAISS** (Facebook AI Similarity Search) is Meta's open-source *library* (not a hosted service) that implements HNSW, IVF, PQ and others, on CPU and GPU. pgvector, which we already use, also has HNSW and IVFFlat indexes built in.

## The maths / mechanism
**Brute force.** With the catalog as a matrix X ∈ ℝ^{N×d} of L2-normalised rows and a normalised query q:

$$s = Xq \in \mathbb{R}^N,\qquad \text{top-}k = \operatorname{argpartition}(-s, k)$$

That costs **O(N·d)** multiply-adds per query. For N = 10,000 and d = 652, it's about 6.5 M operations, a single BLAS matrix-vector product (`X @ q`). `argpartition` finds the top k in O(N) without sorting everything; only those k get sorted.

**HNSW (Hierarchical Navigable Small World graph):**
- Every vector is a node. The bottom layer links each node to its ~M nearest neighbours (the "local streets").
- Each node is also placed in higher layers with probability that drops off geometrically (∝ e^{−level/m_L}). So the top layers are sparse and have long links, like motorways.
- To search, start at the top layer and greedily hop to whichever neighbour is closer to q. When no neighbour is closer, drop down a layer.
- On the bottom layer, keep a candidate list of size `efSearch` and return the best k.
- The search visits roughly O(log N) nodes instead of N.
- Tuning knobs:
  - `M` (links per node): more memory, better recall;
  - `efConstruction`: build quality versus build time;
  - `efSearch`: query recall versus speed.
- The trade-off is measured as **recall@k**: the fraction of the true top k that the index actually returns (typically 0.95–0.99).

**Other FAISS indexes:**
- **IVF** clusters the vectors with k-means and searches only the `nprobe` nearest clusters.
- **PQ** (product quantisation) compresses each vector into a few bytes by splitting it into sub-vectors and replacing each with the id of its nearest codebook centroid. That gives about 10–50× less memory, and the distances become approximate.

## Measured on this project's PC (2026-12-14)
Exact top-10 search with numpy. The 652 dimensions are all six groups (55 timbre + 21 rhythm + 38 harmony + 8 dynamics + 18 genre + 512 CLAP). The data was random unit vectors in float32, timed over 50–200 repeated queries after a warm-up:

| Catalog size | Matrix in memory | Exact top-10 query |
|---|---|---|
| 308 (catalog today) | 0.8 MB | **0.034 ms** |
| 10,000 (production target) | 24.9 MB | **0.542 ms** |
| 100,000 | 248.7 MB | **7.030 ms** |

The time grows linearly, as O(N·d) predicts: 10× the songs takes about 13× the time, because the 249 MB matrix no longer fits in the CPU cache. For comparison:
- CLAP analysis of one 30 s window takes about 1 s;
- a page round trip takes hundreds of ms.

At our scale, search time is effectively zero.

Benchmark script, re-runnable from `backend/` with `uv run python -`:
```python
import time, numpy as np
d = 55 + 21 + 38 + 8 + 18 + 512  # all six groups = 652 dims
rng = np.random.default_rng(0)
for n in (308, 10_000, 100_000):
    X = rng.standard_normal((n, d), dtype=np.float32); X /= np.linalg.norm(X, axis=1, keepdims=True)
    q = X[0]
    for _ in range(3): s = X @ q                     # warm-up
    reps = 200 if n < 100_000 else 50
    t = time.perf_counter()
    for _ in range(reps):
        s = X @ q
        top = np.argpartition(-s, 10)[:10]; top = top[np.argsort(-s[top])]
    ms = (time.perf_counter() - t) / reps * 1000
    print(f"n={n:>7,}  matrix {X.nbytes/2**20:6.1f} MB  exact top-10 query {ms:7.3f} ms")
```

## In this project: why brute force, not HNSW or FAISS
1. **The filters change the vector space on every query.** This is the decisive reason.
   - The score is the mean cosine over the *enabled* groups only: score = (1/|G|) Σ_{g∈G} cos(q_g, x_g) (see [[Late Fusion of Feature Groups]]).
   - "Rhythm only" and "timbre + CLAP" have different nearest neighbours. Six groups give 2⁶ − 1 = **63 combinations**.
   - An ANN index is built for one fixed vector and metric. Covering every combination would take 63 indexes, or one index plus a post-filter that can drop the true answers.
   - Brute force computes each group's cosine once and then averages whichever groups are enabled.
2. **The results need a per-group breakdown anyway.** The UI shows "rhythm 0.92 · timbre 0.71 · …", so every group's similarity has to be computed for every result. Brute force already does that.
3. **Exact means trustworthy evaluation.** ANN recall is below 100%. Task 12's precision@k ([[Evaluating Recommenders]]) should measure our *features*, not index errors.
4. **Less machinery to run.** An index has to be built, updated as the crawler adds songs, rebuilt when the `feature_stats` z-scores change ([[Feature Normalisation]]), tuned, and held in memory. That would all happen on a free 2-vCPU Hugging Face Space. A numpy matrix is one array, reloaded after each crawl.
5. **pgvector schema.** Our `vector` columns have no fixed dimension, and an HNSW index in pgvector needs a fixed one (see [[pgvector]] and [[Indexes and Query Plans]]). Using ANN would also need a migration.

**When we'd switch:**

| Signal | What we'd do |
|---|---|
| Catalog grows past ~1 M songs (exact search about 70 ms or more per query) | **Two-stage retrieval:** an HNSW index (FAISS, or pgvector's `CREATE INDEX … USING hnsw (clap vector_cosine_ops)`) on the CLAP vectors fetches about 1,000 candidates, then exact, filter-aware brute force re-ranks them in numpy |
| Memory gets tight | float16 storage, or FAISS PQ compression |
| Search has to run inside Postgres | a pgvector HNSW index, after fixing the dimension of the column |

This is the standard pattern in large recommender systems: a fast, approximate *candidate generation* step followed by an exact, flexible *re-ranking* step.

## Pitfalls
- **Optimising the wrong stage.** Measure before adding an index. Here the bottleneck is audio analysis (about 1 s per window), not search (0.5 ms).
- **Filtered ANN.** Applying a filter (or re-weighting groups) *after* an ANN search silently loses results. Filters have to be part of the search, or the candidate list has to be large.
- **Stale index.** If the z-score stats are recomputed but the index is not, its distances no longer match the scores you report.
- **Random-data benchmark.** The timings above used random vectors. Brute-force time doesn't depend on the data, but HNSW recall does, so test ANN recall on real embeddings.
- **Cache cliff.** Once the matrix outgrows the CPU cache, time per song rises (see the 100k row). float16 halves the memory traffic.

## Exercise
1. The catalog reaches 2,000,000 songs. Using the measured rate, estimate the brute-force query time. Then explain why one HNSW index over the concatenated 652-d vector would still return wrong results when only "rhythm" is enabled.
2. Design the two-stage version. Which vector would you index, how many candidates would you fetch, and why?

## Connects to
- [[kNN]]
- [[Cosine Similarity]]
- [[Late Fusion of Feature Groups]]
- [[Feature Normalisation]]
- [[Evaluating Recommenders]]
- [[pgvector]]
- [[Indexes and Query Plans]]
- [[Embeddings]]
