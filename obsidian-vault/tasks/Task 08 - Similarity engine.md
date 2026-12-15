---
tags: [task]
task: 8
status: done
date: 2026-12-15
commits: [aae926c]
tests: 208 passed + 10 slow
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

## Mid-task Q&A (2026-12-14 → 15): catalog size, storage and scaling
- **"Will we only go for 308 songs?"** No. 308 is the local dev seed. Production grows by about 300 songs per 6-hour cron run.
  - **Gap found:** chart-only seeding tops out at about 1,800–3,600 unique songs.
  - **User proposal:** crawl artist by artist (albums, then singles) to stay current.
  - **Recommended hybrid:**
    1. new releases from known artists, checked incrementally;
    2. genre charts, for discovery;
    3. back catalog, capped per artist.
  - This becomes **Task 8b**, with an `artists` table holding the iTunes `artistId` and `next_check_at`.
- **"Supabase only allows 60k rows?"**
  - **Corrected:** the free plan has no row limit. The limit is **500 MB of database size**.
  - **Measured in the dev DB:** ≈ 6.1 KB per song including indexes, so 500 MB is about 80k songs in theory and about 50–60k in practice.
  - **Without a cap the cron fills it in ~6 weeks.** Hence a **catalog cap + eviction** (least-recently-used back catalog first; new releases and chart songs kept). Also part of Task 8b.
- **"Why don't we use a vector database?"** We do: pgvector, inside Postgres. A *dedicated* one (Pinecone, Qdrant, …) adds a second store to keep in sync and an approximate index that struggles with masked (filtered) queries. It doesn't give us more storage room than the free Postgres options.
- **"If I want to scale, would it cost?"**
  - **Storage is cheap.** Supabase Pro is $25/month with 8 GB (about 1.3M songs).
  - **The real limits** are crawl throughput (~1,200 songs/day, so 1M songs takes ~2.3 years) and RAM for the in-memory matrix (2.6 GB at 1M songs).
  - **User decision:** if the catalog outgrows Supabase free, evaluate **Oracle Cloud Always Free, Pinecone or Qdrant** (STATUS decisions log, 2026-12-15).

## What was built
```
Postgres ── load_catalog(version) ──► CatalogVectors (ids, song_keys, 6 raw float32 matrices)
   │                                         │
   └─ feature_stats ◄── refresh_stats_if_stale() ◄──┤   (end of every crawl, even a failed one; or `python -m app.worker stats`)
          │  μ, σ per group (float64)        │
          └──────────────► SimilarityIndex(catalog, stats)   immutable, read-only arrays
                              per group: z = (x − μ)/σ  →  x̂ = z/‖z‖
                              similar_to_track(id, groups, k)   (skips itself + its other releases)
                              similar_to_features(raw, groups, k)   (uploads: same μ, σ)
                              score = mean over enabled groups of  M_g @ q̂_g
                              order = lexsort(track id, −score); dedupe by song_key
                              → [Neighbour(track_id, score, breakdown{all 6 groups})]
```

| File | Role |
|---|---|
| `app/similarity/stats.py` | `GroupStats` (mean, std, n_tracks; `identity(dim)`), `compute_stats` (float64, population std, needs ≥ 2 songs), `save_stats` (upsert), `load_stats` (None unless all 6 groups with the right sizes), `recompute_stats(sessions)` |
| `app/similarity/catalog.py` | `load_catalog(session, version)` (only the current version, ordered by id; rows with a wrong size or NaN skipped and logged as `catalog_row_skipped`), `song_key(artist, title)`, `CatalogVectors` |
| `app/similarity/index.py` | `SimilarityIndex`, `Neighbour`, `TrackNotIndexedError(LookupError)`, `validate_groups`, `_zscore_unit` (std floor 1e-8, norm floor 1e-12), `build_index(sessions)` (missing stats → computed + warning `feature_stats_missing`) |
| `app/worker/crawl.py` | the body moved into `_crawl_locked`; `crawl()` then runs `refresh_stats_if_stale` (still inside the advisory lock) after **every** outcome: success, nothing to do, or an exception (best effort there, so the original error is never hidden); `CrawlReport.stats_tracks` |
| `app/worker/__main__.py` | new subcommand `python -m app.worker stats`; `stats_tracks` in the JSON summary |
| `tests/test_similarity_index.py` | 25 tests, no DB: stats, normalisation (constant feature, average song), self-match, self/duplicate skipping, toggles change the winner, score = mean of enabled groups, tie order by id, bad requests, read-only matrices, `song_key` |
| `tests/test_similarity_store.py` | 8 DB tests: version filter, bad rows skipped, stats upsert, < 2 songs, wrong-size stats ignored, stored vs computed stats, empty catalog |
| `tests/test_worker_crawl.py` | +6: crawl recomputes stats; a dry run doesn't; a crash after storing songs still refreshes; a refresh failure never hides the crawl's error; a crawl with nothing new repairs stale stats and leaves fresh ones; the CLI has `stats` |

## Concepts
- [[Feature Normalisation]] ✅: z-score + unit length, why centring makes cosines discriminative (measured +1.000 → 0), stored stats, train/serve skew.
- [[Cosine Similarity]] ✅: angle vs distance, ‖a−b‖² = 2 − 2cos, dot product on unit vectors, zero vectors.
- [[kNN]] ✅: brute force as matrix-vector products, deterministic ties, self/duplicate skipping, an immutable index, the cost of the full sort.
- [[Late Fusion of Feature Groups]] ✅: mean of per-group cosines, masked dot product, early-fusion dimension dominance (CLAP = 78.5% of the weight), the measured trade-off.
- [[Exact vs Approximate Nearest Neighbour Search]] ✅ (pre-task Q&A).
- Revisited: [[Upserts and ON CONFLICT]] (stats upsert), [[Advisory Locks]] (stats recomputed under the crawl lock), [[pgvector]] (vectors come back as Python lists).

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| Exact brute-force kNN in numpy (decided 2026-12-10, re-checked by measurement 2026-12-14) | HNSW index (FAISS / hnswlib / pgvector), IVF, PQ | 0.54 ms at 10k tracks; toggles = 63 vector spaces; per-group breakdown; exact for evaluation; no index to rebuild |
| **Z-score all six groups**, CLAP and genre included (the spec said librosa only) | raw; centre only; z-score librosa only; z-score + clip ±5 | measured genre P@10 on 308 real songs: z-score ≥ every alternative in every group (CLAP 0.180 → 0.200, genre 0.123 → 0.152, timbre 0.080 → 0.122); clipping changed nothing |
| Statistics stored in `feature_stats` (float64 μ, population σ), refreshed at the end of every crawl **if stale** (missing, or `n_tracks` ≠ the catalog's song count), inside the advisory lock, also after a failed run; CLI `stats` | compute at every API start; compute per query; recompute on a separate schedule; recompute only when *this* run added songs (the first version) | the catalog and queries must use identical statistics; reproducible; the API starts without a full scan; one crawl at a time means no two writers |
| No stored stats → compute in memory + log `feature_stats_missing`; < 2 songs → identity stats | refuse to build; crash | a fresh deployment still works, and loudly says how to fix it |
| σ < 1e-8 → divide by 1; ‖z‖ < 1e-12 → stay the zero vector | let NaN happen; add ε everywhere | a constant feature carries no information (z = 0); an exactly average song has "no opinion" (cos 0), never NaN |
| **Late fusion**: equal-weight mean of per-group cosines; breakdown always has all six groups | early fusion (one concatenated vector); learned weights | each filter is a real, equal vote; toggles = drop a term; explainable. Early fusion measured P@10 0.194 vs 0.146, but only because CLAP gets 78.5% of the weight, so filters would barely matter. **Weights are left for Task 12** |
| Duplicate releases collapsed by `song_key` (normalised "artist\|title"; a bracket or " - " suffix is dropped only if **all** of it names another release (feat., remaster, version/edit/mix, live / live at …, mono, acoustic …); "Part II", "Reprise", "X Remix", "Live Forever" stay in the key; names made only of symbols ("!!!") keep their text instead of collapsing to "") when *ranking* | dedupe at ingest; dedupe by CLAP cosine > 0.995; no dedupe | real data: 3 near-identical pairs ("Crazy Train" ×2, "Flex" ×2, "BAD TIMES" / "(Long Version)"). Keeping all releases in the catalog lets users search for any of them, and a text key is cheap and explainable |
| Order = `lexsort((ids, −scores))` | `argsort(−scores)` | reproducible ties (tests, caches, evaluation) |
| Immutable index (read-only arrays); refresh = build a new one and swap (Task 9) | a mutable index + a lock | many API threads read with no locking; a half-updated index is impossible |
| Bad rows skipped and logged at ERROR instead of failing the build | crash the build | one corrupt row must not take down recommendations; it's loud in the logs |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | Exploration script: `ModuleNotFoundError: No module named 'app'` | ran from the scratchpad, outside the package path (same as Task 7, error 10) | `PYTHONPATH=.` from `backend/` | a known gotcha; now in the habit |
| 2 | ruff: E501 (long lines), **B905** (`zip()` without `strict=`), **N818** (exception name `TrackNotIndexed` lacks the `Error` suffix) | style rules, plus B905 as a real safety net: a silent `zip` would truncate if a row had fewer vectors than groups | `ruff format`; `zip(…, strict=True)`; renamed to `TrackNotIndexedError` | B905 is a correctness lint, not a style one: mismatched lengths should raise, not truncate |
| 3 | **Mutant survived:** removing the tie-break (plain `argsort`) didn't fail the tie test | the test's track ids were in the same order as the matrix rows, so "by row" and "by id" gave the same answer | test rebuilt with ids in **reverse** row order (`np.arange(6, 0, -1)`) | a test must make the right answer and the likely wrong answer *differ*, or it proves nothing |
| 4 | **Mutant survived:** removing the zero-std guard didn't fail the constant-feature test | 0/0 → NaN made the group's norm NaN, and the zero-norm guard then quietly turned the whole **dynamics group into zeros**. No NaN escaped, so "no NaN" passed while the group was silently destroyed | the test now also asserts the dynamics vector has unit length and its constant dimension is exactly 0 | asserting the *absence* of a failure (no NaN) is weaker than asserting the *right value*; guards can mask each other |
| 5 | git warned "CRLF will be replaced by LF" for `crawl.py`; `catalog.py` and `index.py` also had CRLF | the N818 rename was done with PowerShell `[IO.File]::WriteAllText`, which wrote Windows line endings | `sed -i 's/\r$//'`; checked every changed file with `file` | after any PowerShell file write, check line endings; better, use the editor tools |
| 6 | A draft of the kNN note said "sorting 10k is well under a millisecond, cheap" | an unmeasured claim | measured `lexsort`: 0.54 ms @ 10k, **8.3 ms @ 100k**, as much as the matrix product. Note corrected, optimisation recorded (argpartition → sort candidates) | measure every number that goes into docs, including "it's cheap" |
| 8 | **Code review** (cloud review of the Task 8 commit): `song_key` merged different songs: "Run (Part I)" = "Run (Part II)", "Intro (Reprise)" = "Intro", "Hello - Live Forever" = "Hello"; the merged one silently vanished from results | the first version stripped **every** bracket and any " - …" suffix containing a version word: "anything in brackets is decoration" was an unchecked assumption | a bracket/suffix is dropped only if it *fully matches* a release-marker pattern; tests for 5 different-song cases + 5 more same-song cases. On the real catalog: 302 keys (6 merges, all real re-releases) vs 301 before; the only change is "Rise Slow (Bass Boosted)" now kept apart | a deduplication rule is a classifier: test the false-positive side ("different songs must stay apart") as hard as the true-positive side |
| 9 | **Code review:** artists named only with symbols ("!!!", "†††") both got the artist part `""`, so their songs called "Intro" shared a key | the "nothing left" fallback re-applied the same non-word stripping, so it could never recover anything | fallback keeps the casefolded original text | a fallback that runs the same transformation is no fallback; test the edge it exists for |
| 10 | **Code review:** a crawl that crashed (or was killed) after storing songs never refreshed `feature_stats`, and later crawls that added nothing skipped it too, so the stats stayed stale | the refresh was tied to "this run added songs" and sat after `ingest_many`, so any exception skipped it | refresh decided by **state**, not by the run's history: `stats_are_stale` (missing, or `n_tracks` ≠ song count) checked at the end of every crawl; on an exception it runs best-effort and the original error is re-raised | derive "needs doing" from the current state, not from what this run did, and the system heals itself after crashes (same idea as the stale-run reaper) |
| 7 | Verification run: tests couldn't reach Postgres | Docker Desktop wasn't running (known gotcha) | started it from `%LOCALAPPDATA%\Programs\DockerDesktop` | already in STATUS gotchas |

## Verification
- **Tests:** 192 passed + 10 slow deselected at the task commit (33 new similarity tests + 3 worker tests); **208** after the code-review fixes (+12 `song_key` cases, +1 staleness, +3 crawl). `ruff check` and `ruff format --check` clean; `alembic upgrade head` + `alembic check`: no drift. Tests were written first: collection failed with `No module named 'app.similarity'`, and the worker tests failed with "invalid choice: 'stats'".
- **Mutation checks: 10/10 caught**, after the 2 test fixes above (+ 6/6 for the review fixes: every bracket treated as a marker, symbol names → "", the count check removed, missing stats not stale, no refresh after a failure, the refresh error not swallowed). Each mutant was applied, the tests run, and the code restored:
  1. no z-score
  2. sum instead of mean
  3. toggles ignored
  4. no dedupe
  5. self not excluded
  6. no tie-break
  7. zero-std guard removed
  8. stored stats ignored
  9. the crawl doesn't recompute
  10. the song key keeps brackets
- **Real catalog** (dev DB, 308 songs, 2026-12-15):
  - `python -m app.worker stats` → `{"stats_tracks": 308}`, 6 rows in `feature_stats`.
  - `build_index`: 0.10 s. Query, all groups with breakdown: **0.10 ms**.
  - Genre P@10 through the real engine (deduped, self excluded; chance 0.046):

    | Groups | P@10 |
    |---|---|
    | clap | 0.195 |
    | clap + genre (best 2–3 group combination) | 0.171 |
    | genre | 0.148 |
    | **all six** | **0.146** |
    | timbre | 0.118 |
    | librosa four | 0.100 |
    | rhythm | 0.085 |
    | dynamics | 0.085 |
    | harmony | 0.065 |
  - **Samples** (all groups):
    - "Crazy Train" → Linkin Park, The Killers, Breaking Benjamin, Iron Maiden, Goo Goo Dolls; its own duplicate release is not listed.
    - "Chicken Fried" → a Country "Stand By Me" first.
    - Rhythm only, "Crazy Train" → "Let It Go" (rhythm +1.00): the filter does what it says.

## Hand-offs to later tasks
- **Task 9 (API):**
  - Hold the index in app state; rebuild and **swap** after on-demand ingests (or periodically).
  - Map errors: `ValueError` (bad groups, k < 1) → 422; `TrackNotIndexedError` → 404.
  - Build the index at startup and warm up numba/CLAP. Uploads use `similar_to_features`.
- **Task 12 (evaluation):**
  - Late fusion of all six scores below CLAP alone on genre P@10. Evaluate default weights or default filter sets, and a metric that accepts related genres (Metal ≈ Hard Rock ≈ Alternative).
  - Check hubness (songs that appear in too many result lists).
- **Task 8b (new, proposed):** catalog growth and retention:
  - artist new-release checks + charts + back catalog capped per artist (~20);
  - catalog cap (~50k, eviction from 95%);
  - size monitoring;
  - `halfvec` evaluation.
- **Performance (only if the catalog grows past ~100k):** `argpartition` to ~k + 50 candidates before the `lexsort` (the full sort is 8.3 ms at 100k).

## Connects to
- [[Task Log]]
- [[Feature Normalisation]]
- [[Cosine Similarity]]
- [[kNN]]
- [[Late Fusion of Feature Groups]]
- [[Exact vs Approximate Nearest Neighbour Search]]
- [[Evaluating Recommenders]]
