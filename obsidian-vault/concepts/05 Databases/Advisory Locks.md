---
tags: [concept, track/database]
track: database
task: 7
status: written
---
# Advisory Locks

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 7 (`advisory_lock()` in `app/worker/crawl.py`)
> 📒 Learned in: [[Task 07 - Worker and cron]]

## Intuition
A **mutex that lives in Postgres**. Any client can say "I hold lock #3943668609443246769". Any other client asking for the same number is refused (or waits) until the first lets go. The database attaches no meaning to the number; *your application* decides what it protects ("advisory"). We use it to guarantee **only one crawl runs at a time**, even when one is started by the cron, another by hand, and a third by a teammate's laptop.

## The functions
| Call | Behaviour |
|---|---|
| `pg_try_advisory_lock(key)` | returns `true` (got it) or `false` (someone holds it). **Never waits**; we use this one |
| `pg_advisory_lock(key)` | blocks until it gets the lock |
| `pg_advisory_unlock(key)` | releases it |
| `pg_advisory_xact_lock(key)` | transaction-scoped: released automatically at COMMIT/ROLLBACK |

- **Key:** one 64-bit integer (or two 32-bit ones). Ours spells "musicrec": `int.from_bytes(b"musicrec") >> 1`, shifted so it fits a *signed* bigint.
- **Session-level locks** (ours) belong to the **connection**. If the process crashes or the connection drops, Postgres releases the lock automatically.

## Why not a "lock row" in a table?
```sql
INSERT INTO locks (name) VALUES ('crawl');   -- unique name = "I hold it"
```
That works until the holder **crashes**: the row stays, and every future crawl is locked out forever. You'd need an expiry time, a heartbeat and a cleanup job. An advisory lock dies with its connection, so there are no stuck locks.

## The two gotchas we designed around
**1. Don't hold a transaction while holding the lock.** By default SQLAlchemy opens a transaction on the first statement. A connection that is "idle in transaction" for a 10-minute crawl pins old row versions (MVCC) and blocks VACUUM (see [[Transaction Design]]). So the lock's connection runs in **AUTOCOMMIT**:
```python
with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as conn:
    acquired = conn.scalar(text("SELECT pg_try_advisory_lock(:key)"), {"key": key})
```

**2. Connection poolers.** Supabase's pooler in **transaction mode** (port 6543) gives your connection to *someone else* between transactions. A session-level lock taken through it may end up held by, or released for, a stranger. The worker must use a **direct or session-mode** connection. This is written in `crawl.yml` and noted for Task 11.

## Inspecting locks
```sql
SELECT pid, objid, granted FROM pg_locks WHERE locktype = 'advisory';
```

## Defence in depth: three layers for "one crawl at a time"
| Layer | Protects against | If it fails |
|---|---|---|
| GitHub Actions `concurrency: catalog-crawl` | two scheduled runs overlapping | the advisory lock still refuses |
| Advisory lock | any two crawls, from anywhere | the upserts still keep data correct |
| `ON CONFLICT` upserts ([[Upserts and ON CONFLICT]]) | duplicate rows | none needed: correctness never depended on the locks |

The locks protect **efficiency** (iTunes quota, CPU). The upserts protect **correctness**.

## Exercise
1. While a crawl runs, open `psql` and run `SELECT pg_try_advisory_lock(3943668609443246769);` (the key spelled out). What do you get? Then try it after the crawl ends.
2. Why does the test `test_only_one_holder_of_the_crawl_lock` need two *connections*, and why would two calls on the same connection both return `true`? (Hint: session locks are re-entrant per session.)

## Connects to
- [[Transaction Design]]
- [[Upserts and ON CONFLICT]]
- [[Background Jobs and Schedulers]]
- [[Idempotency]]
- [[SQLAlchemy ORM]]
