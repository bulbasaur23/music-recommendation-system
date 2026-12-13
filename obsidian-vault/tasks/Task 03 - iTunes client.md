---
tags: [task]
task: 3
status: done
date: 2026-12-12
commits: [4645358, 4c86df1]
tests: 61 passed + 3 live
---
# Task 03 · iTunes client

> [[Task Log]] · ← [[Task 02 - Database schema]] · next → [[Task 04 - librosa feature extraction]]

## Goal
A well-behaved client for Apple's Search API: search, lookup, per-genre charts, and preview downloads that can never leave audio behind. It respects the ~20 requests/minute limit, retries safely, and is tested without touching the network.

## What was built
```
search / lookup / top_song_ids ──► TokenBucket.acquire()  (≤20/min, burst 3)
                                ──► _with_retries        (≤4 tries, backoff + full jitter, Retry-After)
                                ──► httpx.Client         (pooled, timeouts 5 s connect / 15 s read)
download_preview ──► SSRF allowlist ──► stream ≤10 MB ──► yield path ──► unlink in finally
```
Files: `app/itunes/{client,rate_limiter,retry,models,genres}.py`; tests `test_itunes_{client,rate_limiter,retry,live}.py`.

## Concepts
- [[HTTP and REST]]: safe vs idempotent methods, which status codes to retry, keep-alive pools, timeouts, streaming.
- [[Rate Limiting]]: the token bucket `tokens = min(C, tokens + r·Δt)`; at most C + r·T requests in any window T; the thundering herd; full jitter.
- [[Idempotency]]: only `GET`s are retried; a retried download truncates the file and starts clean.
- [[Safe Downloads and SSRF]]: `finally` cleanup, size caps, an allowlist of hosts.
- [[Testing with Mocks]]: respx, fake clocks and randomness, and why live smoke tests still matter.

## Decisions and their logic
| Decision | Alternatives considered | Why this one |
|---|---|---|
| Sync `httpx.Client`, one pooled instance | `requests.get` per call | keep-alive saves ~100–300 ms of TCP+TLS per call; the worker and `def` endpoints are sync |
| Token bucket 20/min, burst 3, thread-safe, injectable clock; **API calls only** | fixed `sleep(3)` between calls | a provable rate bound with bursts allowed; the CDN isn't subject to the API limit |
| Sleep **outside** the lock | sleep while holding it | other threads can still check for tokens while one waits (20-thread race test: exactly 5 pass) |
| Retries: ≤4 attempts, `uniform(0, min(30, 0.5·2ⁿ))`, honour `Retry-After`; only 403/429/5xx/transport errors | fixed-interval retries; retry everything | backoff + jitter avoid the thundering herd; a 400 or 404 won't change on retry |
| Seeding: per-genre Top Songs RSS → IDs → batched `lookup` (150/call) | parse the RSS fully | one parser (lookup format), ~75× fewer API calls |
| `download_preview()` as a context manager: mkstemp → stream with a 10 MB cap → yield → unlink in `finally`; https + Apple hosts only | return a path and trust the caller | the "never keep audio" rule is enforced by structure; SSRF blocked |
| Live tests marked `slow`, off in CI | always live / never live | CI must be deterministic, but mocks only encode our assumptions |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | Genre 12 *looked like* "Holiday" | in December, "Feliz Navidad" tops the **Latin** chart | verified all 18 genre ids by reading each feed's title | one data point can mislabel a whole category; verify against a stable signal |
| 2 | `search("blinding lights the weeknd", limit=1)` → **0 results** (`limit=3` → 2) | Apple applies `limit` **before** its own filtering | always fetch ≥ 10, then trim; a mocked regression test keeps it fixed | live test discovers → fix → mocked test prevents a regression |
| 3 | The live test run took 42 s | not retries: Apple's CDN delivers a 1 MB preview in 2.5–10 s here (curl: 2.6 s) | measured instead of guessed; recorded for Task 7 (download in parallel) | measure before optimising; the answer shaped the worker design |

## Verification
- 61 tests pass (48 unit + 13 integration); 3 live tests pass against Apple; 0 leftover temp audio files.
- Retry delays checked exactly (`[0.5, 1.0]`); SSRF tricks rejected (`apple.com.evil.com`, `169.254.169.254`).
- A real preview: `audio/x-m4p`, about 1.0 MB, well under the 10 MB cap.

## Interlude after this task: the Obsidian knowledge graph (`4c86df1`)
On the user's request, every concept got a note (17 written, 24 planned stubs), each with frontmatter, a "Connects to" list (the graph's edges) and colour groups per track. The [[Concept Map]] hub was added. Problem faced: graph colours written while Obsidian had the vault open may not show until "Reload app without saving".

## Connects to
- [[Task Log]]
- [[HTTP and REST]]
- [[Rate Limiting]]
- [[Idempotency]]
- [[Safe Downloads and SSRF]]
- [[Testing with Mocks]]
