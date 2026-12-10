# CLAUDE.md — Music Recommendation System

## Start here (every session, especially after context compaction)
1. Read `obsidian-vault/STATUS.md`: the current task, what's done, what's next, and the decisions log.
2. The approved design is `obsidian-vault/specs/2026-12-10-music-recsys-design.md`.
3. Engineering standards are `obsidian-vault/ENGINEERING_GUIDE.md`. Follow them.

## Working agreement with the user
- One task at a time from the task list in STATUS.md.
- **Before** each task, explain what will be done and every decision and concept. **After** it, explain what was built and why, and what was learned.
- Extra depth on ML/DL, database and backend concepts (maths + intuition).
- After each task: update `STATUS.md`, add or extend notes in `obsidian-vault/concepts/`, commit, then **stop and wait for the user's go-ahead**.

## Docs stay in sync (user rule, enforced by a hook)
Whenever anything in the project changes, update **every** affected markdown file in the same change: `STATUS.md` (always), `CLAUDE.md`, `README.md`, `PROJECT_IDEA.md`, `ENGINEERING_GUIDE.md`, `MENTOR.md`, `concepts/*.md`, `specs/*`.
`.claude/hooks/docs_sync_check.py` enforces it in two places. It blocks the end of a turn when code changed but no `.md` did, and it denies a `git commit` that stages code without any `.md`.

## Hard rules
- Never store or commit audio. Previews and uploads go to temp files that are deleted in `finally`.
- Secrets live only in `.env` (git-ignored) or in host secret stores.
- The iTunes API is rate-limited (~20 req/min); always go through the rate-limited client.

## Layout (grows as tasks land)
- `backend/`: FastAPI app, ML pipeline, worker (Python 3.11, uv)
- `frontend/`: React + Vite + TS
- `obsidian-vault/`: project notes (an Obsidian vault)
