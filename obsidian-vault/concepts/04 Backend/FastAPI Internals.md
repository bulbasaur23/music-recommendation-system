---
tags: [concept, track/backend]
track: backend
task: 1
status: written
---
# FastAPI Internals

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 1 (`backend/app/main.py`)
> 📒 Learned in: [[Task 01 - Backend skeleton]]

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

## Exercise
Add `import time; time.sleep(5)` inside an **`async def`** test endpoint, then hit it from two browser tabs at once. The second waits ~10 s. Change it to a plain `def` and both finish in ~5 s. You've just seen the event loop block.

## Connects to
- [[HTTP and REST]]
- [[Configuration and Secrets]]
- [[Structured Logging]]
- [[SQLAlchemy ORM]]
- [[Transformers and HTSAT]]
- [[Deploying on Hugging Face Spaces]]
