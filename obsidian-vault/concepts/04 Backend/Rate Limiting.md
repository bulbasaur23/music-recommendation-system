---
tags: [concept, track/backend]
track: backend
task: 3
status: written
---
# Rate Limiting (token bucket) and Retries (backoff + jitter)

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 3 (`app/itunes/rate_limiter.py`, `app/itunes/retry.py`)
> 📒 Learned in: [[Task 03 - iTunes client]]

## Part 1: Token bucket (client-side rate limiting)
Apple allows about **20 requests/minute** to the Search API. Exceed it and you get 403/429, possibly a temporary block.

### Model
A bucket holds up to **C** tokens (capacity = burst) and refills continuously at **r** tokens/second. Each request spends one token; if the bucket is empty, wait.

$$\text{tokens}(t) = \min\big(C,\ \text{tokens}(t_0) + r\,(t - t_0)\big) \qquad \text{wait} = \frac{1 - \text{tokens}}{r}$$

Ours: r = 20/60 ≈ 0.333/s (one token every **3 s**), C = 3.

### The guarantee
In any window of length T, at most **C + r·T** requests pass. The long-run rate tends to r, and only a short burst of C is allowed. Verified in `test_long_run_rate_never_exceeds_limit`: 100 calls take exactly 97 × 3 s (3 free burst tokens, then one every 3 s).

### Why "lazy refill"?
No background timer thread: tokens are computed from elapsed time *when someone asks* (`_refill()`). It's simple, cheap and exact.

### Thread safety
Several API requests can run at once (FastAPI's thread pool), so the token arithmetic is guarded by a `threading.Lock`. Note we **sleep outside the lock**: sleeping while holding it would block other threads from even checking. A test races 20 threads against a frozen clock: exactly 5 (= capacity) get tokens.

### Testability: inject time
`TokenBucket(clock=..., sleep=...)`: tests pass a fake clock where time only moves when someone "sleeps". A 5-minute scenario runs in microseconds. **Any code that depends on time should accept a clock.**

### Alternatives
| Algorithm | Idea | Trade-off |
|---|---|---|
| Fixed window | count per calendar minute | allows 2× bursts at window edges |
| Sliding log | store every timestamp | exact, memory O(requests) |
| **Token bucket** | refill continuously | O(1) memory, allows controlled bursts ✔ |
| Leaky bucket | constant output rate queue | no bursts at all |

Limitation: our bucket lives **in one process**. The API (HF Space) and the worker (GitHub Actions) run on different machines with different IPs, so each gets its own Apple quota, which is fine. Several API replicas sharing one IP would need a shared limiter (e.g. Redis).

## Part 2: Retries with exponential backoff + full jitter
### Which errors?
Transient (timeouts, 5xx, 403/429) → retry. Permanent (400, 404, invalid JSON) → fail fast. Only for idempotent requests (GET).

### The thundering herd
Naive "wait 1 s and retry": during an outage, *every* client retries at the same instants → load spikes → the outage lasts longer. Synchronised retries amplify failures.

### The fix
$$\text{delay}(n) = \text{uniform}\big(0,\ \min(\text{cap},\ \text{base}\cdot 2^{n})\big)$$
- **Exponential** (0.5, 1, 2, 4 s…): back off harder the longer trouble lasts.
- **Full jitter** (random from 0): de-synchronises clients. AWS's analysis ("Exponential Backoff and Jitter") found full jitter finishes the work with the fewest total calls.
- **Cap** (30 s): bounded worst case.
- **`Retry-After`**: if the server tells us when, obey it (capped).
- **Max attempts = 4**: then raise `ItunesError`. Never retry forever.

### Testing it deterministically
`RetryPolicy(rand=lambda lo, hi: hi)` pins the jitter to the maximum, so expected sleeps are exactly `[0.5, 1.0]`. The client takes `sleep=` too; tests record sleeps instead of waiting.

## Part 3: Server-side, per visitor (Task 9)
The iTunes bucket protects *Apple* from us. The API needs the opposite: protect our single CPU from one visitor. `VisitorLimiter` keeps **one token bucket per client IP**: capacity 5, refill `5/60` tokens per second (one every 12 s). It doesn't use `TokenBucket.acquire()`, because that *blocks* until a token is free and a web request should be told "429 `rate_limited`" at once. Each visitor's state is just `(tokens, last_update)`, refilled lazily on their next request: `tokens = min(5, tokens + Δt · 5/60)`.
- **Idle sweep:** buckets idle for over 10 minutes are dropped, so memory stays bounded as visitors come and go. A dropped visitor comes back with a full bucket, which is what they'd have anyway.
- **What counts:** only analyses that actually run. Catalog hits, cached analyses and requests refused as `busy` cost nothing ([[Backpressure and Load Shedding]] explains the gate-first order).
- **Two budgets per visitor:** 5 analyses a minute (CPU) and 10 iTunes calls a minute (the shared 20/min Search API budget: search fallbacks, lookups, preview repairs).
- **Never block a web request on a limiter for long:** `TokenBucket.acquire(max_wait=3)` raises `LimiterBusyError` instead of sleeping; the API reports iTunes as busy. The crawl calls `acquire()` with no cap.
- **Who is "a visitor":** the client IP. Behind a reverse proxy every request comes from the proxy, so uvicorn must trust the proxy's `X-Forwarded-For` (Task 11), and *only* the proxy's, or anyone could pretend to be anyone.

## Exercise
1. Simulate 1,000 clients that all fail at t=0 and retry with (a) a fixed 1 s delay, (b) exponential backoff without jitter, (c) full jitter. Plot requests per 100 ms. Which flattens the spike?
2. What's the maximum total time a failing `search()` can take with our settings? (Hint: 3 sleeps; Retry-After is capped at 30 s.)

## Connects to
- [[HTTP and REST]]
- [[Idempotency]]
- [[Background Jobs and Schedulers]]
- [[Structured Logging]]
- [[Testing with Mocks]]
- [[Backpressure and Load Shedding]]
