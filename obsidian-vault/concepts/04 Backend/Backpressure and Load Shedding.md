---
tags: [concept, track/backend]
track: backend
task: 9
status: written
---
# Backpressure and Load Shedding

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 9 (`backend/app/api/limits.py`, `routes/analyze.py`)
> 📒 Learned in: [[Task 09 - API endpoints]]

## Intuition
A café with one barista can make one coffee at a time. If 30 people queue, the 30th waits half an hour and probably leaves angry. Better: let 3 people wait, and tell the 4th at the door "we're full, come back in 5 minutes". That's **load shedding**: refuse work you can't finish in reasonable time, *early and cheaply*, instead of accepting it and failing slowly. **Backpressure** is the general idea that a slow stage pushes back on the stages that feed it (a full queue, a 503, a blocked write) so work doesn't pile up unbounded.

## The maths / mechanism
**Little's law:** in a stable system, `L = λ · W`. `L` is the average number of requests inside, `λ` the arrival rate, `W` the average time each one spends inside.
- Our analyser handles one song at a time, taking `S ≈ 2.5–3.5 s` (measured). Its maximum throughput is `μ = 1/S ≈ 0.3 analyses/s`.
- If arrivals exceed `μ` (`λ > μ`), the queue grows without bound and `W` → ∞: every visitor waits longer and longer, and requests time out *after* using CPU.
- With a cap of `1 running + q waiting`, the worst wait is `(q + 1) · S`. With `q = 3` and `S = 3.5 s` that's **14 s**, about the most a visitor will tolerate with a spinner. Anyone beyond is refused in microseconds.

**Order of the checks matters.** Two guards protect the analyser:
1. the **gate** (global: is the queue full?);
2. the **per-visitor token bucket** (is this visitor over 5 a minute?).

We ask the gate first, without blocking, and ask the bucket only once admitted. If the bucket said yes first and then the gate said "busy", the visitor would lose a token for work that never ran. Spending is the last step, only once everything else has said yes.

**Shed early, not late.** The same principle drives the upload size cap. A 25 MB limit checked after FastAPI has parsed the multipart body has already paid the full cost of reading 500 MB. Our `BodyLimitMiddleware` answers an over-long `Content-Length` before reading a byte, and stops a chunked body at the limit while reading it.

## In this project
- `AnalysisGate(max_waiting=3)`: a counter under a lock. `slot()` raises `BusyError` at once when 4 are inside; the route turns it into **503 `busy`**. The gate never runs analysis itself: `serialized()` inside the analyser already makes analyses run one at a time. The gate only limits how many may *wait*.
- Only work that will run counts: a song already in the catalog, or a cached analysis, answers without entering the gate.
- `BodyLimitMiddleware` (`app/api/body_limit.py`): 413 `too_large` for an over-long `Content-Length`, before parsing.
- `/api/ready` returns 503 while CLAP and the index load. The platform keeps traffic away instead of letting it pile up on a server that can't answer yet.
- One process: the gate's counter is in memory, so this assumes a single uvicorn worker (the Hugging Face Space runs one).

**Shared slow dependencies need the same treatment** (found in the final review). iTunes allows 20 calls a minute for the *whole* server. A request that blocks until a token frees up can wait minutes, and 40 of them fill the thread pool, so even `/api/health` queues. Three fixes, all in this project:
- **Bounded wait:** the API's client waits at most 3 s for a token (`acquire(max_wait=3)`), then answers 503 `itunes_unavailable`. The crawl, which nobody watches, still waits as long as it takes.
- **Fair share:** each visitor gets 10 iTunes calls a minute (429 after that), so one visitor can't spend everyone's budget.
- **Don't hold scarce things while waiting:** search closes its DB session *before* calling iTunes. Otherwise 10 slow searches would hold all 10 pooled connections and every other request would time out on the pool.

## Pitfalls
- **Unbounded queues hide overload** until memory or timeouts explode. Always bound them.
- **Blocking admission** (waiting for a slot) turns overload into long hangs. Shed with a fast, explicit error the page can show ("busy, try again").
- **Holding a pooled resource (DB connection, lock) while waiting on the network.**
- **Charging before admitting** wastes the visitor's allowance (see the order above).
- **Retry storms:** clients that retry 503s immediately keep the overload going. The message asks for a pause, and [[Rate Limiting]]'s jittered backoff is the client-side half.

## Exercise
Arrivals are 0.5 analyses/s, each takes 3 s, and one runs at a time. Without a cap, what happens to the queue after one minute? With `1 + 3`, what fraction of requests are refused in the long run? (Hint: the most it can finish is 1/3 per second.)

## Connects to
- [[Rate Limiting]]
- [[FastAPI Internals]]
- [[Threads, the GIL and Parallel IO]]
- [[Caching (TTL and LRU)]]
- [[HTTP and REST]]
