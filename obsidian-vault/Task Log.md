---
tags: [hub]
---
# Task Log

> Every task: what was built, the concepts behind it, the decisions with their reasoning, and **every error faced while running the code**, as symptom → root cause → fix → lesson.
> Related: [[Home]] · [[STATUS]] (the live decisions log) · [[Concept Map]] · [[MENTOR]]

## Timeline
| Task | Status | Date | Commit(s) | Tests after | Concepts introduced | Errors logged |
|---|---|---|---|---|---|---|
| [[Task 00 - Docs and repo bootstrap\|00 · Docs and repo bootstrap]] | ✅ | 2026-12-11 | `afa865d` `4d17a8f` `f36d5f6` | n/a | 1 | 2 |
| [[Task 01 - Backend skeleton\|01 · Backend skeleton]] | ✅ | 2026-12-11 | `f987dc4` | 8 | 5 | 3 |
| [[Task 02 - Database schema\|02 · Database schema]] | ✅ | 2026-12-12 | `9d6d911` | 22 | 6 | 4 |
| [[Task 03 - iTunes client\|03 · iTunes client]] | ✅ | 2026-12-12 | `4645358` `4c86df1` | 61 + 3 live | 5 | 3 |
| [[Task 04 - librosa feature extraction\|04 · librosa feature extraction]] | ✅ | 2026-12-12 | `09d7e93` | 94 + 1 live | 12 | 6 |
| [[Task 05 - CLAP embeddings and zero-shot genre\|05 · CLAP + zero-shot genre]] | ✅ | 2026-12-13 | `425848b` | 115 + 9 slow | 5 | 8 |
| [[Task 06 - Ingestion pipeline\|06 · Ingestion pipeline]] | ✅ | 2026-12-13 | `f942ec2` | 133 + 10 slow | 3 | 4 |
| [[Task 07 - Worker and cron\|07 · Worker and cron]] | ✅ | 2026-12-13 | `c2fbf16` | 156 + 10 slow | 3 | 10 |
| [[Task 08 - Similarity engine\|08 · Similarity engine]] | ✅ | 2026-12-15 | `aae926c` + review fixes | 208 + 10 slow | 5 | 10 |
| [[Task 08b - Catalog growth and retention\|08b · Catalog growth and retention]] | ✅ | 2026-12-15 | `bbc5a1a`…`8fae04c` (11 commits, branch `task-8b-catalog-growth`) | 394 + 11 slow | 2 | 21 |
| [[Task 08c - Half-precision CLAP storage\|08c · Half-precision CLAP storage]] | ✅ | 2026-12-16 | branch `task-8c-halfvec-clap` | 396 + 11 slow | 1 | 3 |
| [[Task 09 - API endpoints\|09 · API endpoints]] | ✅ | 2026-12-16 | `d11df6f`…`c493138` (11 commits, branch `task-9-api`) | 489 + 11 slow | 2 (+2 deepened) | 10 |
| [[Task 10 - Frontend\|10 · Frontend]] | ⏭ next | | | | | |
| [[Task 11 - Containerise and deploy\|11 · Containerise and deploy]] | ⬜ | | | | 2 planned | |
| [[Task 12 - Evaluation and README\|12 · Evaluation and README]] | ⬜ | | | | 1 planned | |

Interludes, recorded inside the nearest task note:
- **Docs-sync hook:** in Task 00.
- **Obsidian knowledge graph:** in Task 03.
- **Dependency audit:** in Task 05.

## The biggest lessons so far (one per error class)
| Lesson | Where it came from |
|---|---|
| **"It loads" ≠ "it works":** sanity-check pretrained weights with known answers | [[Task 05 - CLAP embeddings and zero-shot genre]] (the untrained `larger_clap_music`) |
| **A test must exercise what it claims;** mutation-check the important ones | [[Task 02 - Database schema]] (identity map) · [[Task 06 - Ingestion pipeline]] (`ON CONFLICT` removed → 3 failures) |
| **Live test discovers → fix → mocked test prevents a regression** | [[Task 03 - iTunes client]] (`limit=1` → 0 results) |
| **Known-answer tests expose tool defaults** | [[Task 04 - librosa feature extraction]] (ffmpeg `-ac 1` = +3 dB) |
| **Determinism must be protected:** read the preprocessing source | [[Task 05 - CLAP embeddings and zero-shot genre]] (random crop, random `is_longer`) |
| **Pin everything:** interpreter, dependencies, model commit | [[Task 05 - CLAP embeddings and zero-shot genre]] (silent Python 3.14) · [[Task 01 - Backend skeleton]] (`uv.lock`) |
| **Invisible bytes and platform quirks are real** | [[Task 01 - Backend skeleton]] (BOM) · [[Task 06 - Ingestion pipeline]] (cp1252 console) |
| **Blame the right party; real runs find what fakes can't** | [[Task 07 - Worker and cron]] (a DNS outage benched 230 good tracks → `ItunesUnavailableError` + circuit breaker) |
| **Test a hypothesis with a minimal experiment before fixing** | [[Task 07 - Worker and cron]] (truncated downloads: CPU/GIL starvation ruled out; environmental) · [[Task 08b - Catalog growth and retention]] (collaborations: guessed separate ids, raw rows showed first-credited artist) |
| **A watermark or schedule advances only over work actually done** | [[Task 08b - Catalog growth and retention]] (songs cut by the run limit would never have been planned again) |
| **A dry run must not change what later runs do** | [[Task 08b - Catalog growth and retention]] (planning rescheduled artists even on dry runs) |
| **Compare timestamps from one clock;** order side effects after what they describe | [[Task 08b - Catalog growth and retention]] (DB `now()` vs Python clock; chart marks before the songs existed) |
| **`NOT` over a NULL is NULL:** guard every branch of a negated condition | [[Task 08b - Catalog growth and retention]] (unguarded protection rules made 11 eviction tests fail) |
| **Long jobs persist progress per item** | [[Task 08b - Catalog growth and retention]] (an out-of-memory kill lost a buffered run's whole output) |
| **A test must make the right answer and the likely wrong answer differ** | [[Task 08 - Similarity engine]] (tie test with ids in row order let a missing tie-break survive) |
| **Assert the right value, not just the absence of failure;** guards can mask each other | [[Task 08 - Similarity engine]] (no NaN, but the zero-norm guard had silently zeroed a whole group) |
| **Measure every number that goes into docs** | [[Task 07 - Worker and cron]] (made-up lock key) · [[Task 08 - Similarity engine]] ("sorting is cheap" → 8.3 ms at 100k) |
| **Derive "needs doing" from current state, not from what this run did** | [[Task 07 - Worker and cron]] (stale-run reaper) · [[Task 08 - Similarity engine]] (stats refreshed when stale, so crashes self-heal) |
| **A dedupe rule is a classifier: test false positives too** | [[Task 08 - Similarity engine]] ("Part I" / "Part II" merged until a code review) |
| **Measure before optimising** | [[Task 03 - iTunes client]] (CDN time, not retries) · [[Task 04 - librosa feature extraction]] (numba cold start) |

## How every task note is structured
Use `templates/Task Template.md`:
1. **Frontmatter:** `tags: [task]`, `task`, `status: done|planned`, `date`, `commits`, `tests`.
2. **Navigation line:** Task Log · previous · next.
3. **Goal**
4. **What was built:** a diagram and/or file table.
5. **Concepts:** links to concept notes, one line each.
6. **Decisions and their logic:** Decision | Alternatives considered | Why this one.
7. **Errors and problems faced:** # | Symptom | Root cause | Fix | Lesson.
8. **Verification:** tests, live results, measured numbers.
9. **Hand-offs** (optional) and **Connects to.**

## Connects to
- [[Home]]
- [[STATUS]]
- [[Concept Map]]
- [[MENTOR]]
- [[Task 00 - Docs and repo bootstrap]]
- [[Task 06 - Ingestion pipeline]]
- [[Task 07 - Worker and cron]]
- [[Task 08 - Similarity engine]]
