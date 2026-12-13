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

## What was built
_Filled in when the task lands._

## Concepts
- [[Feature Normalisation]] (📌 planned note, written when this task lands)
- [[Cosine Similarity]] (📌 planned note, written when this task lands)
- [[kNN]] (📌 planned note, written when this task lands)
- [[Late Fusion of Feature Groups]] (📌 planned note, written when this task lands)

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|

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
