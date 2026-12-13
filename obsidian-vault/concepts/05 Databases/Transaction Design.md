---
tags: [concept, track/database]
track: database
task: 6
status: written
---
# Transaction Design

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 6 (`Ingestor._store`, `Ingestor.ingest_many`, the `db_session_factory` test fixture)
> 📒 Learned in: [[Task 06 - Ingestion pipeline]]

[[SQLAlchemy ORM]] introduced *what* a transaction is (ACID). This note is about **designing** them: what goes in one, how long it stays open, and what happens when two run at once.

## 1. Draw the boundary around one fact
A transaction should wrap exactly the writes that must be **true together**. In the pipeline, that is:

> "Track X exists **and** has features at version N."

So the track upsert and the features upsert share one transaction:

```python
with self._sessions.begin() as session:      # BEGIN
    track_id, inserted = session.execute(track_stmt).one()
    session.execute(features_stmt)
# leaving the block: COMMIT, or ROLLBACK if anything raised; the session is always closed
```

If the features insert fails, the track insert is **undone** too. `test_a_failure_while_storing_leaves_no_half_written_track` proves it by making the `raw` JSON unserialisable: the track `INSERT` had already run, yet afterwards there are 0 tracks. Without atomicity, the catalog would gain a track with no features, invisible to kNN and never retried, because it "exists".

**Different facts get different transactions.** The `ingest_runs` row is committed *on its own* at the start of a run, so a run in progress is visible. Each track then commits separately, so track 57 failing doesn't undo tracks 1–56. One transaction for the whole batch would be the wrong boundary.

## 2. Keep them short: never hold one across slow work
```
 ┌ read (ms) ┐                                   ┌ write (ms) ┐
 │  SELECT   │  download 1–10 s · analyse ~1 s   │  UPSERT×2  │
 └───────────┘   (no connection held)            └────────────┘
```
Why not one transaction around everything?
- **Pool exhaustion.** The engine keeps 5 (+5 overflow) connections, and Supabase's free tier limits connections too. Ten on-demand ingests each holding a connection for 10 s would block every other request.
- **Locks.** Rows written in a transaction stay locked until it ends. A concurrent upsert of the same song would wait for our *download* to finish.
- **MVCC bloat.** A long-open transaction keeps an old snapshot alive, and VACUUM can't clean dead row versions any transaction might still see.

The rule: **read, close; compute; open, write, commit.** The price is that the world can change between the read and the write. Here that's a racing worker, and §3 handles it.

## 3. Concurrency: isolation levels
Postgres's default isolation level is **READ COMMITTED**: each *statement* sees data committed before that statement began.

| Level | Prevents | Cost |
|---|---|---|
| READ COMMITTED (default) | dirty reads | can see others' commits between statements |
| REPEATABLE READ | + non-repeatable reads (snapshot per transaction) | may fail with serialization errors → retry |
| SERIALIZABLE | + all anomalies (as if run one at a time) | more failures, must retry |

Our race: workers A and B both check "is it stored?" (no), both download and analyse, and both write. Under READ COMMITTED the **upsert** makes this safe without a stricter level. Whoever writes second waits on the unique index, then takes the `DO UPDATE` path (see [[Upserts and ON CONFLICT]]). Both computed the same deterministic features, so last-writer-wins loses nothing. The cost of the race is one wasted download, which is acceptable.

**Deadlocks** happen when two transactions lock rows in opposite orders (A locks 1 then 2, B locks 2 then 1). Every ingest transaction locks *track row → features row* in the same order, so no cycle is possible.

## 4. Savepoints (nested transactions)
`SAVEPOINT s1 … RELEASE s1` (or `ROLLBACK TO s1`) marks a point *inside* a transaction that you can undo back to. The test fixtures use them:

```python
connection.begin()                                  # outer transaction, rolled back after the test
factory = sessionmaker(bind=connection, join_transaction_mode="create_savepoint")
```

The `Ingestor` opens and commits its own sessions, exactly as in production. In tests each "commit" only **releases a savepoint**, and the outer rollback erases everything. Production code needs no test hooks, and tests leave the database clean.

## 5. When things fail mid-run
`ingest_many` catches *any* exception, marks the run `failed` with the error text, and re-raises. If marking it failed **also** fails (the database itself is down), that second error is logged, not raised. The original error is the real story, and the run row stays `running`, which a later run or dashboard can spot as stale.

## Exercise
1. Suppose we raised the isolation level to SERIALIZABLE. Which part of the pipeline would now need a retry loop, and why?
2. A teammate proposes one transaction per *batch* "for speed". List two concrete failure scenarios it creates.
3. Sketch how you'd detect runs stuck in `running` (hint: `started_at < now() - interval '2 hours'`).

## Connects to
- [[SQLAlchemy ORM]]
- [[Upserts and ON CONFLICT]]
- [[Relational Modelling]]
- [[Idempotency]]
- [[Ingestion Pipelines and Failure Handling]]
- [[Background Jobs and Schedulers]]
