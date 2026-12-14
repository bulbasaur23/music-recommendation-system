---
tags: [task]
task: 8
status: planned
---
# Task 08 · Similarity engine

> [[Task Log]] · ← [[Task 07 - Worker and cron]] · next → [[Task 09 - API endpoints]]

## Goal
Normalisation statistics, an in-memory index and toggle-aware kNN with a per-group similarity breakdown.

## Inputs from earlier tasks (already known)
- Z-score librosa groups with catalog stats in `feature_stats`, then L2-normalise each group ([[Task 04 - librosa feature extraction]] stores raw values).
- Use only `track_features` rows at the current `FEATURE_VERSION`.

## Pre-task Q&A (2026-12-14)
**Q (user):** "Why don't we use HNSW indexing or Facebook's indexing service (FAISS) for faster indexing and retrieval?"

**Measured first** (numpy, exact top-10 over all 652 dims, this PC):

| Catalog size | Matrix | Exact top-10 query |
|---|---|---|
| 308 (today) | 0.8 MB | 0.034 ms |
| 10,000 (target) | 24.9 MB | 0.542 ms |
| 100,000 | 248.7 MB | 7.030 ms |

**Answer:** we keep brute force.
- Search is about 2,000× faster than one CLAP analysis (about 1 s).
- The on/off filters change the vector space on every query: 63 combinations, and an ANN index is built for one fixed space.
- The per-group breakdown needs every group's cosine anyway.
- Brute force is exact, which keeps the Task 12 evaluation clean.
- An index means more machinery (rebuilds when `feature_stats` change) on a 2-vCPU free Space.

We'd switch at about 1M tracks, to two-stage retrieval: HNSW (FAISS or pgvector) on the CLAP vectors for about 1,000 candidates, then an exact, filter-aware re-rank. Full write-up, mechanism and benchmark script: [[Exact vs Approximate Nearest Neighbour Search]].

## What was built
_Filled in when the task lands._

## Concepts
- [[Feature Normalisation]] (📌 planned note, written when this task lands)
- [[Cosine Similarity]] (📌 planned note, written when this task lands)
- [[kNN]] (📌 planned note, written when this task lands)
- [[Late Fusion of Feature Groups]] (📌 planned note, written when this task lands)
- [[Exact vs Approximate Nearest Neighbour Search]] ✅ (written in the pre-task Q&A below)

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| Exact brute-force kNN in numpy (decided 2026-12-10, re-checked by measurement 2026-12-14) | HNSW index (FAISS / hnswlib / pgvector), IVF, PQ | 0.54 ms at 10k tracks; toggles = 63 vector spaces; per-group breakdown; exact for evaluation; no index to rebuild |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|

## Verification
_Filled in when the task lands._

## Connects to
- [[Task Log]]
- [[Feature Normalisation]]
- [[Cosine Similarity]]
- [[kNN]]
- [[Late Fusion of Feature Groups]]
- [[Exact vs Approximate Nearest Neighbour Search]]
