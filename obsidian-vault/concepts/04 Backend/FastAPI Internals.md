---
tags: [concept, track/backend]
track: backend
task: 1
status: written
---
# FastAPI Internals

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 1 (`backend/app/main.py`)
> 📒 Learned in: [[Task 01 - Backend skeleton]] · deepened in [[Task 09 - API endpoints]]

## 1. The stack of layers
```
Client ──TCP──► Uvicorn ──ASGI──► Starlette (routing, middleware) ──► FastAPI (validation, DI, docs) ──► your function
```
| Layer | Job |
|---|---|
| **Uvicorn** | The *server*: opens the socket, parses HTTP bytes into a dict, runs the event loop |
| **ASGI** | The *contract*: `await app(scope, receive, send)`. Any ASGI server can run any ASGI app |
| **Starlette** | A lightweight toolkit: routing, middleware, requests/responses, the TestClient |
| **FastAPI** | Adds type-hint-driven validation (Pydantic), dependency injection and auto OpenAPI docs (`/docs`) |

## 2. WSGI vs ASGI: why async?
- **WSGI** (Flask, classic Django): one request = one worker thread, blocked the whole time. 100 slow requests need 100 threads.
- **ASGI**: one thread runs an **event loop**. When a request `await`s I/O (DB, HTTP to iTunes), the loop *switches* to another request. Thousands of waiting requests cost almost nothing.

Analogy: a waiter (event loop) taking orders at many tables while the kitchen (I/O) cooks, instead of one waiter standing at each table until the food arrives.

### ⚠️ The #1 FastAPI performance bug
The event loop is **one thread**. CPU work (librosa, CLAP inference, numpy) inside `async def` **blocks every request** until it finishes.
- `async def endpoint()` runs **on the loop**. Use it only for awaiting I/O.
- `def endpoint()` (plain) makes FastAPI run it in a **thread pool** automatically.
- For CPU work called from async code, use `await run_in_threadpool(fn, ...)`.

That's why `health()` is a plain `def` (trivial, but safe), and the ML endpoints in Task 9 will be too.

## 3. Request lifecycle in our app
1. Uvicorn receives `GET /api/health`.
2. **Middleware** runs first (CORS adds the `vary: Origin` header you can see in the response).
3. The **router** matches the path `/api` + `/health` → `health()`.
4. **Dependency injection** resolves `settings: Annotated[Settings, Depends(get_settings)]`, so FastAPI calls `get_settings()` and passes the result in.
5. The function returns a `HealthResponse` (a Pydantic model).
6. FastAPI **serialises** it through `response_model`, which strips any field not in the model. That's a safety net against leaking internals.

## 4. Dependency injection (DI)
Instead of a function reaching out for globals, it **declares** what it needs and the framework provides it.
Why it matters: in tests we swap the real thing for a fake with `app.dependency_overrides[get_settings] = lambda: test_settings`. Later we'll inject DB sessions and the similarity index the same way.

## 5. App factory + lifespan
- `create_app(settings)` builds a fresh app, so every test gets an isolated app with its own settings.
- `lifespan` is an **async context manager**: code before `yield` runs at startup, code after it at shutdown. We'll load the CLAP model (~1 GB) **once** here, not per request.
- `with TestClient(app)` runs the lifespan in tests, just like a real server.

## 6. Liveness vs readiness
- **Liveness** (`/api/health`): is the process alive? If not, the platform restarts it.
- **Readiness** (Task 2+): can it serve? (DB reachable, model loaded.) If not, the platform stops routing traffic but doesn't restart it.

## 7. `def` vs `async def`: the thread pool (Task 9)
FastAPI runs an `async def` endpoint on the **event loop** (one thread). Anything blocking inside it (a DB call, `librosa`, a 3 s analysis) freezes *every* request. A plain `def` endpoint runs in a **thread pool** instead (anyio's default limit: **40 threads**, checked in the installed source). The loop stays free while the threads block. All our song endpoints are plain `def`. The analysis itself is still one at a time (`serialized()`), and the thread pool only lets requests *wait* without blocking the loop. How many may wait is capped by the gate ([[Backpressure and Load Shedding]]).

## 8. Slow startup without blocking HTTP
Loading CLAP and the whole catalog index takes ~20 s. If the lifespan *awaited* it, the server wouldn't answer anything (not even `/api/health`) until done, and a platform health check could kill it. So the lifespan starts a **background thread** that builds `Services` and returns at once. `/api/ready` says `services: loading` (503) until the thread finishes, song routes answer 503 `starting`, and a failure is reported as `services: failed`. A second daemon thread wakes every 10 min (`Event.wait(timeout)`, which also makes shutdown instant) to rebuild the index if a crawl changed the catalog.

## 9. Uploads and body size
`UploadFile` needs `python-multipart`. FastAPI **parses the whole multipart body before calling the endpoint**: Starlette spools the file to a `SpooledTemporaryFile`, in memory up to 1 MB and on disk after that. So a size check inside the endpoint comes too late. The cap must sit in front of parsing, in an ASGI middleware that wraps `receive` (see `app/api/body_limit.py`). It rejects on `Content-Length` before reading, and counts the bytes of a chunked body as they arrive.

## 10. Exception handlers and middleware order
`app.add_exception_handler(Type, handler)` turns exceptions into responses: our `ApiError`, `RequestValidationError` (→ 422 `invalid`) and Starlette's `HTTPException` (404/405/413) all become `{"error", "message"}`. The stack, from the outside in: `ServerErrorMiddleware` (500s) → FastAPI's body-limit middleware → **user middleware** (CORS, ours) → `ExceptionMiddleware` (the handlers) → router. An exception raised in a middleware *outside* `ExceptionMiddleware` never reaches the handlers. That's why FastAPI's own limiter answers in plain text.

## Exercise
Add `import time; time.sleep(5)` inside an **`async def`** test endpoint, then hit it from two browser tabs at once. The second waits ~10 s. Change it to a plain `def` and both finish in ~5 s. You've just seen the event loop block.

## Connects to
- [[HTTP and REST]]
- [[Configuration and Secrets]]
- [[Structured Logging]]
- [[SQLAlchemy ORM]]
- [[Transformers and HTSAT]]
- [[Backpressure and Load Shedding]]
- [[Caching (TTL and LRU)]]
- [[Threads, the GIL and Parallel IO]]
- [[Deploying on Hugging Face Spaces]]
