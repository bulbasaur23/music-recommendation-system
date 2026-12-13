---
tags: [concept, track/backend]
track: backend
task: 3
status: written
---
# HTTP and REST

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 3 (`backend/app/itunes/client.py`), and by our own API
> 📒 Learned in: [[Task 03 - iTunes client]]

## A request, from the wire up
```
GET /search?term=queen&country=US HTTP/1.1     ← method, path + query string, version
Host: itunes.apple.com                          ← headers
User-Agent: musicrec/0.1 (...)

HTTP/1.1 200 OK                                  ← status line
Content-Type: text/javascript; charset=utf-8
Content-Length: 4821
{"resultCount": 10, "results": [...]}            ← body
```

## Methods and their guarantees
| Method | Meaning | **Safe** (no side effects) | **Idempotent** (repeat = same effect) |
|---|---|---|---|
| GET | read | ✅ | ✅ |
| PUT | replace | ❌ | ✅ |
| DELETE | remove | ❌ | ✅ |
| POST | create / do something | ❌ | ❌ |
Only idempotent requests are safe to **retry automatically**: retrying a GET is harmless, retrying a POST might charge a card twice. All our iTunes calls are GETs. See [[Idempotency]].

## Status codes you must handle
| Code | Meaning | Our client |
|---|---|---|
| 200 | OK | parse |
| 400 / 404 | your request is wrong / not found | **fail immediately**, since a retry gives the same answer |
| 403 / 429 | forbidden / too many requests (Apple uses both for throttling) | **retry with backoff**, honour `Retry-After` |
| 500 / 502 / 503 / 504 | server trouble | **retry with backoff** |
| (none) | timeout / connection reset | **retry with backoff** |

## Connection reuse (keep-alive)
Opening HTTPS = TCP handshake (1 round trip) + TLS handshake (1–2 round trips), about 100–300 ms to Apple *before* any data moves. `httpx.Client` keeps a **connection pool** and reuses open connections for later requests to the same host. **Create one client and reuse it**; never call `httpx.get()` in a loop. (It's the same idea as the DB pool in [[SQLAlchemy ORM]].)

## Timeouts: always
No timeout = a hung server can block a thread **forever**. We set:
- **connect = 5 s**: can we reach the server at all?
- **read = 15 s**: maximum gap between received bytes.

## Streaming large bodies
`client.stream("GET", url)` + `iter_bytes(64 KB)` writes chunks to disk as they arrive, so memory stays constant and we can **abort mid-download** past a size cap. Measured: a 1 MB preview takes 2.4–10 s from Apple's CDN on this connection, so network time dominates (it shapes the worker design in Task 7).

## REST in one paragraph
REST = resources identified by URLs (`/api/tracks/42`), manipulated with standard methods, stateless requests, representations in JSON. Our own API (Task 9) follows it: `GET /api/search?q=`, `GET /api/recommendations/{track_id}`, `POST /api/analyze` (an upload is not idempotent, so it's a POST).

## Exercise
Run `curl -v "https://itunes.apple.com/search?term=queen&limit=1"` and identify: the TLS handshake lines, the request headers, the status line, `Content-Type`. Why is Apple's content type `text/javascript` and not `application/json`? (Legacy JSONP support.)

## Connects to
- [[Rate Limiting]]
- [[Idempotency]]
- [[Safe Downloads and SSRF]]
- [[FastAPI Internals]]
- [[Testing with Mocks]]
