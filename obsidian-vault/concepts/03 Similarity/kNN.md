---
tags: [concept, track/similarity]
track: similarity
task: 8
status: written
---
# kNN

> Track 3: Similarity search & evaluation · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 8 (`app/similarity/index.py`: `SimilarityIndex`)
> 📒 Learned in: [[Task 08 - Similarity engine]]

## Intuition
**k-nearest neighbours**: to recommend, find the k catalog songs closest to the query and return them. kNN doesn't "train" anything. The catalog *is* the model, and all the intelligence lives in how songs are turned into vectors (librosa, CLAP) and how closeness is measured ([[Cosine Similarity]] after [[Feature Normalisation]]). New songs become recommendable the moment they're added, with no retraining. That's ideal for a catalog that a cron job grows every 6 hours.

## The maths / mechanism
Given unit-normalised group matrices M_g ∈ ℝ^{N×d_g}, a query q̂, and enabled groups G:

$$s = \frac{1}{|G|}\sum_{g\in G} M_g\,\hat{q}_g \in \mathbb{R}^N,\qquad \text{result} = \text{the } k \text{ rows with the largest } s$$

- **Cost:** O(N · Σ_{g∈G} d_g) multiply-adds per query. At N = 10,000 and all 652 dims, that's about 6.5 M, one BLAS call per group.
- **Measured:** 0.10 ms per query on our 308 songs, including the breakdown and Python overhead. The pure top-10 benchmark gave 0.54 ms at 10k and 7 ms at 100k.
- **Exact vs approximate:** brute force checks every song, so it's exact. ANN indexes (HNSW, IVF) look at only part of the catalog and can miss neighbours. Why we chose exact: [[Exact vs Approximate Nearest Neighbour Search]].

**Ordering, ties and duplicates (real-world details textbooks skip):**
1. **Deterministic order:** `np.lexsort((ids, -scores))` sorts by score (descending), then by track id. Equal scores always come out in the same order, so tests, caches and evaluations are reproducible. The default `argsort` (quicksort) isn't stable, so it gives no tie-break guarantee.
2. **Skip the query itself:** "songs like X" must not return X.
3. **Collapse duplicate releases:** iTunes lists the same recording several times (single, album, remaster, "Long Version"). On real data we found three near-identical CLAP pairs (cos > 0.995), e.g. "Crazy Train" ×2 and "Flex" ×2. A `song_key` = normalised "artist|title" is computed for each track:
   - a bracket or " - " suffix is removed only if **all** of it names another release: "(feat. X)", "(2015 Remaster)", "(Long Version)", "- Radio Edit", "- Live at Wembley";
   - "Run (Part II)", "Intro (Reprise)", "Song (X Remix)" and "Hello - Live Forever" are *different songs* and keep their full key. The first version stripped every bracket and merged them, which a code review caught;
   - the text is casefolded and punctuation stripped. Names made only of symbols ("!!!") keep their text, so two such artists don't collapse to the same empty key.

   **Dedupe is a classifier.** It has false positives (different songs merged, so one silently disappears from the results) and false negatives (a duplicate shown twice). We test both sides.

   While walking the ranked list we keep a `seen` set of keys. The query's own key is in it from the start (its other releases are skipped too), and only the best copy of each song is shown.

Because of step 3 we can't just take `argpartition(-s, k)`: some of the top k may be skipped. We sort everything and walk the order until k distinct songs are found. **Measured cost of the full `lexsort`:** 0.007 ms at 308 songs, 0.54 ms at 10k and **8.3 ms at 100k**. That's as much as the matrix product itself, so at 100k sorting doubles the query time.

The planned optimisation, if it's ever needed: `argpartition` the top ~(k + 50) candidates in O(N), `lexsort` only those, and fall back to the full sort when dedupe uses up the candidates. At our 50–80k cap it isn't needed yet.

## In this project
- `SimilarityIndex(catalog, stats)` is **immutable**: its arrays are read-only (`setflags(write=False)`).
  - Many API threads can read it at once, with no lock.
  - A refresh builds a *new* index and swaps the reference (Task 9).
- `similar_to_track(track_id, groups, k)` searches from a catalog song. It raises `TrackNotIndexedError` if the song isn't in the index.
- `similar_to_features(raw, groups, k)` searches from an upload's raw features, z-scored with the catalog statistics.
- `build_index(sessions)` loads only the current `FEATURE_VERSION` from Postgres (0.10 s for 308 songs) and skips rows whose vectors have the wrong size or contain NaN.
- **Real results** (all six groups, 308 songs):
  - "Crazy Train" (Metal) → LINKIN PARK "In the End", The Killers "Mr. Brightside", Breaking Benjamin "Awaken", Iron Maiden "The Trooper", Goo Goo Dolls "Slide". All rock; its own second release isn't listed.
  - Rhythm only → Idina Menzel "Let It Go" (rhythm +1.00): same groove, completely different genre. That's exactly what that filter means.

## Pitfalls
- **The hubness problem.** In high dimensions some items end up as neighbours of many others. Watch how often each song appears in results (Task 12).
- **Popularity of near-duplicates.** Without the song-key dedupe, a song's own other release would always be its top match (cos ≈ 1).
- **k bigger than the catalog** returns fewer than k results, never an error. k < 1 is rejected with a `ValueError`.
- **Stale index.** New songs appear only after the index is rebuilt.
- **Memory.** N × 652 × 4 bytes: 26 MB at 10k songs, 2.6 GB at 1M. Past that, use pgvector HNSW or two-stage retrieval.

## Exercise
Our catalog grows from 10k to 100k songs. By what factor does query time grow, and why? Name one change that would make it *sub-linear*, and what it would cost us.

## Connects to
- [[Cosine Similarity]]
- [[Feature Normalisation]]
- [[Late Fusion of Feature Groups]]
- [[pgvector]]
- [[Indexes and Query Plans]]
- [[Exact vs Approximate Nearest Neighbour Search]]
- [[Evaluating Recommenders]]
