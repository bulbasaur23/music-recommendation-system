---
tags: [concept, track/shipping]
track: shipping
task: 1
status: written
---
# Docker Compose for Local Dev

> Track 5/6: Databases and Shipping · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 1 (`docker-compose.yml`)
> 📒 Learned in: [[Task 01 - Backend skeleton]]

## Container vs image
- **Image**: a read-only template (`pgvector/pgvector:pg16` = Postgres 16 with the pgvector extension compiled in).
- **Container**: a running instance of an image, isolated from your OS but sharing its kernel.

## Why run Postgres in Docker?
1. **Dev/prod parity.** Production is Supabase (Postgres + pgvector), so we develop on the *same engine*. Testing on SQLite and deploying on Postgres causes bugs (different SQL dialect, no vector type).
2. **Nothing installed globally.** One command to create, one to delete.
3. **Reproducible.** Anyone who clones the repo gets the identical DB.

## Our compose file, line by line
| Key | Meaning |
|---|---|
| `ports: "5435:5432"` | host port 5435 → container port 5432. Ports 5432–5434 are already used on this PC (a local Postgres + other projects) |
| `volumes: pgdata:/var/lib/postgresql/data` | a **named volume**. Data survives `docker compose down`; `down -v` wipes it |
| `healthcheck: pg_isready` | Docker polls until Postgres accepts connections; `up --wait` blocks until it's healthy |
| `environment:` | creates the user, password and DB on first start (a local-only dev password) |

## Commands
```
docker compose up -d db        # start in the background
docker compose ps              # status + health
docker exec -it musicrec-db psql -U musicrec   # SQL shell
docker compose down            # stop (keep data)
docker compose down -v         # stop + delete data
```

## pgvector in one line
`'[1,2,3]'::vector <=> '[1,2,4]'::vector` = **cosine distance** (1 − cosine similarity). More in [[pgvector]] (Task 2).

## Exercise
1. What is the difference between `docker compose down` and `docker compose down -v`? Which one would lose your catalog?
2. `docker compose up -d --wait db` returns only when the healthcheck passes. What would go wrong in CI or in `alembic upgrade` without `--wait`?

## Connects to
- [[pgvector]]
- [[CI with GitHub Actions]]
- [[Docker and Multi-stage Builds]]
