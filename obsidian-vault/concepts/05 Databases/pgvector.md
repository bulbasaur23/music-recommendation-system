---
tags: [concept, track/database]
track: database
task: 2
status: written
---
# pgvector

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 2 (`track_features` columns); querying in Task 8
> 📒 Learned in: [[Task 02 - Database schema]]

## What it is
A Postgres **extension** that adds a `vector` column type plus distance operators. Embeddings live next to normal relational data, with transactions, backups and joins, so you don't need a separate vector database.

```sql
CREATE EXTENSION vector;
CREATE TABLE items (embedding vector(512));
```

## Storage: float32
Each element is a **32-bit float** (4 bytes, about 7 significant digits). A 512-dim CLAP vector is 512 × 4 = **2 KB** (+ an 8-byte header).
Our test writes `0.123456789012` and reads back `0.12345679`: that's float32 rounding. For similarity it doesn't matter (embeddings are noisy far beyond the 7th digit), and it halves storage compared with float64.

## Distance operators
| Operator | Meaning | Python (pgvector-python) |
|---|---|---|
| `<->` | Euclidean (L2) distance | `col.l2_distance(v)` |
| `<=>` | **cosine distance** = 1 − cosine similarity | `col.cosine_distance(v)` |
| `<#>` | *negative* inner product | `col.max_inner_product(v)` |
| `<+>` | L1 (Manhattan) distance | `col.l1_distance(v)` |

Worked example from Task 1: `[1,2,3] <=> [1,2,4]`:
- dot = 1·1 + 2·2 + 3·4 = 17
- |a| = √14 ≈ 3.742, |b| = √21 ≈ 4.583, product ≈ 17.146
- cos = 17 / 17.146 ≈ 0.99146, so distance ≈ **0.00854** ✔ (Postgres agreed; now a test, `test_pgvector_cosine_distance_matches_numpy`)

Why cosine for us? See [[Cosine Similarity]]: it compares *direction* (the "shape" of the feature profile), not magnitude.

## Fixed vs flexible dimension: our decision
- `vector(512)` fixes the dimension: inserts of other sizes are rejected, and it **can be indexed** (HNSW/IVFFlat).
- `vector` (no dimension) accepts any length, but **can't be indexed**.

We chose **dimensionless** columns because:
1. Feature sizes are decided in Tasks 4–5, so no throwaway migration now.
2. kNN runs in **numpy in memory** (exact, toggle-aware; see [[kNN]]), so we don't need DB indexes.
3. Dimensions are validated in application code instead.
If the catalog ever outgrows memory (millions of tracks), a migration can fix dimensions and add an HNSW index.

## Exact vs approximate search (preview of [[kNN]])
- **Exact** (brute force): compare the query with every row. O(N·d). At N = 10k and d ≈ 700 that's ~7M multiply-adds, about 1–5 ms in numpy.
- **Approximate** (ANN) indexes trade a little accuracy for big speed at scale:
  - **IVFFlat**: cluster vectors into lists; search only the nearest clusters.
  - **HNSW**: a multi-layer "small world" graph; walk greedily toward the query.

## halfvec: 16-bit storage (Task 8c)
`halfvec` stores each element as a **16-bit float** (~3 significant digits, range ±65,504): a 512-dim CLAP vector is 512 × 2 = **1 KB** (+ 8-byte header) instead of 2 KB. Same distance operators. We store only `track_features.clap` this way: it's L2-normalised (every component small and well-scaled), and rankings didn't change (top-10 overlap 10.000/10, same order 99.8% over 21,546 searches). The other groups keep `vector`: their raw values reach thousands or fall below float16's normal range. Why so little changes: [[Floating-Point Precision]]. A type change rewrites the table (free space ≈ its size, an exclusive lock), so do it while the table is small.

## In Python
`pgvector.sqlalchemy.VECTOR` / `HALFVEC` map the columns. Both come back as `list[float]` (pgvector-python 0.5; `HALFVEC` converts its `HalfVector` with `_from_db`). We convert to numpy when building the in-memory index.

## Exercise
In `psql`: `SELECT '[3,4]'::vector <-> '[0,0]'::vector;` (expect 5: the 3-4-5 triangle). Then predict `SELECT '[1,0]'::vector <=> '[0,1]'::vector;` before running it. (Hint: perpendicular.)

## Connects to
- [[Cosine Similarity]]
- [[kNN]]
- [[Embeddings]]
- [[Indexes and Query Plans]]
- [[Relational Modelling]]
- [[Floating-Point Precision]]
- [[Exact vs Approximate Nearest Neighbour Search]]
