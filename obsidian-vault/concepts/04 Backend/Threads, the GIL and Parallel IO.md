---
tags: [concept, track/backend]
track: backend
task: 7
status: written
---
# Threads, the GIL and Parallel I/O

> Track 4: Backend engineering · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 7 (`Ingestor.ingest_many(workers=N)`, `serialized()` in `app/ingest/pipeline.py`)
> 📒 Learned in: [[Task 07 - Worker and cron]]

## Intuition
A crawl spends most of its time **waiting**: for Apple's CDN to send a 1 MB preview (2.5–10 s here). Waiting doesn't need a CPU. So while one download waits, start three more. That's **concurrency**: several tasks *in progress* at once. **Parallelism** is several tasks *executing* at the same instant, which needs several cores.

Restaurant analogy: one chef (the CPU) and four waiters (threads). Waiters spend most of their time waiting at tables, so four waiters keep one chef busy. Four chefs in one tiny kitchen would just bump into each other.

## The GIL (global interpreter lock)
In CPython, only **one thread runs Python bytecode at a time**. The GIL is released:
- while a thread **blocks on I/O** (socket reads, file writes, `time.sleep`), so downloads truly overlap;
- inside many **C extensions** (numpy, torch, ffmpeg runs in a separate *process* anyway), which do their heavy loops without the GIL.

| Work | Example | Threads help? |
|---|---|---|
| I/O-bound | downloading previews, DB queries | ✅ yes: waiting releases the GIL |
| CPU-bound, pure Python | a Python `for` loop over samples | ❌ no: the GIL serialises it (use processes) |
| CPU-bound, in C | numpy/torch maths | already multi-core *inside one call* |

## Match the parallelism to the bottleneck
Our per-track pipeline has two stages:
- download, D ≈ 2.5–10 s, network-bound;
- analysis, A ≈ 0.9 s, CPU-bound and already using all cores via numpy/torch threads.

With N download threads and analysis **serialised**, the steady-state time per track is

$$ t \approx \max\!\left(\frac{D}{N},\; A\right) $$

With N = 4: max(0.6–2.5, 0.9) ≈ **0.9–2.5 s per track**, versus D + A ≈ 3.4–11 s one at a time.

Why serialise analysis? Two CLAP inferences at once on 4 cores means 2 × (torch's 4 threads) = 8 threads fighting for 4 cores. That's **oversubscription**: context switches and cache thrashing make *both* slower. So `serialized(analyze)` puts a `threading.Lock` around it: downloads queue up for the CPU one at a time.

## Thread pools and futures
```python
with ThreadPoolExecutor(max_workers=4) as pool:
    futures = [pool.submit(self.ingest_track, t) for t in tracks]
    for f in as_completed(futures):      # yields each future as it finishes
        summary.record(f.result())       # .result() re-raises the thread's exception
```
- A **future** is a box that will hold a result (or an exception) later.
- `as_completed` hands results to the **main thread**. Only the main thread updates `summary`, so the counters need no lock.
- On an unexpected exception, `future.cancel()` stops tasks that haven't started. Leaving the `with` block waits for the ones already running. You can't kill a running thread in Python, which is one reason long work should be broken into small items.

## Thread-safety audit (do this before adding threads)
| Shared thing | Safe? | Why |
|---|---|---|
| `httpx.Client` | ✅ | documented: "can be shared between threads" (one pool, many requests) |
| `TokenBucket` | ✅ | its own `threading.Lock` (Task 3) |
| `sessionmaker` | ✅ | makes a **new session per call**; sessions themselves are *not* thread-safe |
| One DB **connection** | ❌ | never share one connection between threads; this is why the parallel tests use a committing engine, not the single rolled-back test connection |
| `ClapEmbedder` load | ✅ | double-checked lock (Task 5); inference serialised by `serialized()` |
| `RunSummary` | ✅ | only touched by the main thread |

## Race conditions in one line
Two threads doing `x = read(); write(x + 1)` can both read 5 and both write 6. That's a **lost update**. In Python memory, the fix is a lock. In the database, it's an atomic statement (`attempts = attempts + 1` in SQL; see [[Upserts and ON CONFLICT]]).

## Exercise
1. With D = 6 s and A = 0.9 s, how many download threads N make analysis the bottleneck? What happens to throughput if you double N beyond that?
2. Why would `multiprocessing` (processes instead of threads) *not* speed up our crawl, and what would it cost? (Hint: each process loads its own 1 GB CLAP model.)
3. Remove the lock in `serialized()` and re-run `test_parallel_batch_overlaps_downloads_but_analyses_one_at_a_time`. Which assertion fails, and why?

## Connects to
- [[Background Jobs and Schedulers]]
- [[Ingestion Pipelines and Failure Handling]]
- [[Rate Limiting]]
- [[HTTP and REST]]
- [[SQLAlchemy ORM]]
- [[FastAPI Internals]]
