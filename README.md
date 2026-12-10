# Music Recommendation System

Upload a song or search for one, and get songs that **sound** similar: timbre, rhythm, harmony, dynamics, genre and overall vibe, with on/off filters for each.

**Stack:** FastAPI · React · PostgreSQL + pgvector · librosa · CLAP · kNN · Hugging Face Spaces · GitHub Actions

> 🚧 Work in progress. See [`obsidian-vault/STATUS.md`](obsidian-vault/STATUS.md) for current progress and [`obsidian-vault/PROJECT_IDEA.md`](obsidian-vault/PROJECT_IDEA.md) for the idea.

**Audio policy:** this project never stores, serves or commits audio. iTunes previews are analysed in temporary files and deleted immediately; only numerical features are kept.
