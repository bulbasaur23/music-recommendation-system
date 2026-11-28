# Task: T0 - Project Scaffolding, Docker, & Obsidian Vault

## Objective
Initialize the git repository, connect to the GitHub remote, create all foundation configuration files, and set up the Obsidian vault structure with HLD stub.

## Why It Matters
Everything else depends on this foundation. Docker enables one-command deployment. The Obsidian vault ensures documentation exists from day one.

## Inputs
- Empty local directory: `E:\Projects\music-recommendation-system`
- Empty GitHub remote: `https://github.com/bulbasaur23/music-recommendation-system.git`

## Outputs
- `.gitignore` — Python, IDE, OS, Docker, Node ignore rules
- `requirements.txt` — Pinned Python dependencies
- `Dockerfile` — Multi-stage-ready Python 3.11 image with ffmpeg/libsndfile
- `docker-compose.yml` — api, worker, beat, postgres (pgvector), redis services
- `.env.template` — Environment variable template
- `README.md` — Project overview, quick start, structure
- `obsidian-vault/` — Full folder structure + `01-HLD/Architecture.md` + task templates
- Git remote `origin` connected to GitHub

## Definition of Done
- [x] `git init` completed
- [x] `git remote add origin` connected to GitHub
- [x] All foundation files created
- [x] Obsidian vault folder structure created
- [x] HLD Architecture.md written
- [ ] Initial commit pushed to GitHub

## Code Files
- `.gitignore`
- `requirements.txt`
- `Dockerfile`
- `docker-compose.yml`
- `.env.template`
- `README.md`
- `obsidian-vault/01-HLD/Architecture.md`
- `obsidian-vault/04-Tasks/Template.md`

## Related Obsidian Notes
- [[01-HLD/Architecture]]

## Notes
- PowerShell was used for shell commands (Windows environment)
- Remote repo was verified empty before starting
- Next task: T1 — PostgreSQL + pgvector schema with HNSW index