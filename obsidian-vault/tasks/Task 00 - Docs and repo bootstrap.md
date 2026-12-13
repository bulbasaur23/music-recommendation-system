---
tags: [task]
task: 0
status: done
date: 2026-12-11
commits: [afa865d, 4d17a8f, f36d5f6]
---
# Task 00 · Docs and repo bootstrap

> [[Task Log]] · next → [[Task 01 - Backend skeleton]] · hubs: [[STATUS]] · [[Concept Map]] · [[MENTOR]]

## Goal
Turn an empty folder into a repo that a future session, or a future you, can pick up cold: git, the project notes, the approved design, and a rule that the docs never go stale.

## What was built
| Artifact | Purpose |
|---|---|
| `.gitignore` | blocks secrets, virtual environments, model caches and **every audio file type** (tested: `test.mp3` and `.env` are ignored) |
| `.gitattributes` | LF line endings in the repo, since the code runs on Linux servers |
| `CLAUDE.md` | loaded automatically each session: "read `STATUS.md` first", hard rules, layout |
| `obsidian-vault/` | STATUS, PROJECT_IDEA, ENGINEERING_GUIDE, MENTOR, the design spec, first concept note |
| `.claude/hooks/docs_sync_check.py` | the **docs-sync hook** (addendum below) |

## Concepts
- [[How the system works]]: a song (661,500 raw samples) becomes about 700 meaningful numbers, a point in space; recommending = finding the nearest points ([[kNN]]); separate feature groups make the on/off filters possible.

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| Learning + portfolio project with a **free live demo** | local-only demo | the user's goal; a link is worth more than a screenshot |
| **Approach A:** FastAPI + React in one Hugging Face Space | B: one Gradio/Streamlit app · C: React on Vercel + API on HF | one deployment, a real API, a custom UI. B is weak on UI and portfolio value; C needs two deployments and CORS, and the UI loads while the API sleeps |
| Supabase Postgres + pgvector for data; GitHub Actions cron as the worker | storing data on the Space | HF's free disk is wiped on restart, and the Space sleeps, so it can't run cron |
| Catalog: US iTunes store, a global mix of ~15 (later 18) genres | one genre | the user's choice; variety makes the recommendations interesting |
| Uploads analysed in 30 s windows (≤ 4 on CPU) and averaged | whole-song statistics | a fair comparison with 30 s previews; bounded CPU ([[Audio Windowing and Aggregation]]) |
| kNN = brute-force numpy cosine in memory | an approximate (ANN) index | exact, and the toggles change the vector on every query; fast up to ~100k tracks |
| On-demand ingests are permanent rows, with a per-IP rate limit and a catalog cap | throwaway results | the spec says "add to database"; protects the iTunes quota |
| Synchronous ingest/upload with a loading UI; background jobs only if > 60 s | a job queue from day one | simplest first: measure, then decide |
| CLAP model `laion/larger_clap_music` | general CLAP models | music-specific. **Superseded in [[Task 05 - CLAP embeddings and zero-shot genre]]: the checkpoint is broken** |
| Audio types git-ignored; LF endings | trusting discipline | enforces the "never store audio" rule mechanically |

## Addendum: the docs-sync hook (commit `4d17a8f`)
The user asked that every md file be updated whenever anything changes. "Remember to update the docs" fails silently, so it became a **hook**, like a test that blocks a merge:
- **Stop hook:** if code changed but no `.md` did, the turn can't end.
- **Pre-commit check:** a `git commit` that stages code without any `.md` is denied.
- **Limits:** it can tell that *some* doc changed, not that *every relevant* doc did; judging that is still the author's job.

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | The new hook might not fire in the current session | `.claude/` had no settings file when the session started, so Claude Code hadn't loaded hooks | the user restarted Claude Code (equivalent to `/hooks`) | configuration created mid-session may need a reload |
| 2 | "why `!`?" confusion around `! git push` | the `!` prefix runs a command *as the user* inside the session | explained: the push needs the user's GitHub sign-in and publishes their code, so it's their action | actions that need your identity, or that publish, stay with you |

## Verification
- `git check-ignore` confirmed `test.mp3` and `.env` are ignored.
- The hook was tested with simulated events (4 cases); the first push succeeded (`f36d5f6` ticked it off in STATUS).

## Hand-offs
- [x] `git push -u origin main` (done by the user)

## Connects to
- [[Task Log]]
- [[How the system works]]
- [[Task 01 - Backend skeleton]]
