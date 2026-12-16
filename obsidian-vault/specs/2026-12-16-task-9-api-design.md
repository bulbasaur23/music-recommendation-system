---
tags: [spec]
task: 9
status: implemented
---
# Task 9 design: API endpoints

**Approved by the user 2026-12-16.**

> 📌 For [[Task 09 - API endpoints]] · parent spec: [[2026-12-10-music-recsys-design]] · catalog rules: [[2026-12-15-task-8b-catalog-growth-design]]

## Intent
Task 9 is the backend the website (Task 10) calls. A visitor searches for a song or uploads one and gets similar songs back, with on/off switches for the six feature groups (timbre, rhythm, harmony, dynamics, genre, CLAP). A search the catalog can't answer falls back to iTunes, and if iTunes doesn't have the song either, the visitor sees "Error". It's a portfolio demo: it has to work reliably on a small free server and stay explainable.

## Goals
- Search (catalog first, iTunes fallback, "Error" when neither has it).
- Recommendations for a catalog song, an iTunes song we've never seen, or an upload, with group switches and a per-group score breakdown.
- Toggling switches after an analysis is instant (no second analysis).
- A broken preview link repairs itself.
- Safe on a small shared CPU: a slow analysis can't take the server down.

## Non-goals
- User accounts, history or saved playlists.
- Weighted sliders (switches are on/off only, from the parent spec).
- Progress bars for analysis (the page shows a spinner).
- Usage-based "famous" ranking ("option C" in Task 8b; it needs real traffic first).

## Anti-goals
- Storing or serving audio: previews are played from Apple's own URL; uploads are deleted after analysis.
- Letting a visitor's search put songs that break the catalog rules into everyone's recommendations.
- Requests hanging until the hosting proxy cuts them off.

## Constraints (from the project)
- CPU work (librosa, CLAP, numpy) never runs in `async def`; analysis endpoints are plain `def` (FastAPI's thread pool, 40 threads in the installed `anyio`).
- Analysis runs one at a time (`serialized()`), downloads may overlap.
- All iTunes calls go through `ItunesClient` (20 requests/min shared by every visitor; preview downloads use Apple's audio server and don't count).
- Audio goes to temp files `musicrec-*.m4a` deleted in `finally`.
- Catalog writes go through `Ingestor`; one DB session per call.
- Schema changes only by a new Alembic migration.

## Approaches (user picked A)
| | How | Trade-off |
|---|---|---|
| **A. The request waits** (chosen) | One request per analysis; the page shows a spinner; if 3 analyses are already waiting, answer "busy" at once | Least code, easiest to test; no progress, a dropped connection loses the result |
| B. Job + polling | `POST` returns a job id, the page polls | Survives long waits and can show progress; twice the code, jobs lost on restart |
| C. Server-Sent Events | One open request streams progress | Live progress; streaming through Hugging Face's proxy is unproven and harder to test |

A was picked because a 5–10 s wait feels the same with any of them, and A can grow into B later without touching search or recommendations.

## Decided with the user
- **Songs that break the catalog rules are analysed and recommended from, but not stored** (2026-12-16). "The rules" = the crawl's: the originals filter (`track_rejection`: no live/remix/karaoke/…, not under 60 s, Latin script only) plus an English-language genre (not Latin, K-Pop, World or their Apple sub-genres such as "Urbano latino", "Pop Latino", "Música Mexicana", "Worldwide").
- **Songs that pass are stored** with `source = "on_demand"` (protected from eviction for 30 days, Task 8b).
- **Search asks iTunes only when the catalog has fewer than 5 matches**, to save the shared 20 requests/min.
- **Analyses: 1 running + up to 3 waiting; a 5th gets "busy, try again" (HTTP 503) immediately.**
- **About 5 analyses a minute per visitor** (iTunes picks + uploads); searches and catalog recommendations aren't limited.
- **Uploads:** any length, up to 25 MB, first 4 × 30 s windows (parent spec); deleted afterwards, never stored.
- **Preview refresh by checking the URL itself:** only when a preview fails to play. The server checks the stored link with one small request to Apple's audio server; works → returned unchanged; broken → one iTunes lookup, the new link is saved and returned; iTunes no longer has it → the song is marked as having no preview.
- **"Last used"** (`tracks.last_used_at`, for eviction): set for the song a visitor asks about and for every song returned.

## Endpoints
| Method + path | Does | Speed |
|---|---|---|
| `GET /api/search?q=` | Catalog matches (pg_trgm, already indexed) + iTunes candidates if the catalog has < 5; 404 `"Error"` when both are empty; `q` 2–100 chars | ms (+1 iTunes request on fallback) |
| `POST /api/analyze/itunes/{itunes_track_id}` | Catalog has it → its `track_id`. Otherwise look up + download + analyse; passes the rules → store, return `track_id`; breaks them → keep features in memory, return `analysis_id`. Unknown id → 404 `"Error"` | 5–10 s |
| `POST /api/analyze/upload` | Multipart file ≤ 25 MB → features kept in memory → `analysis_id` | 5–10 s |
| `GET /api/recommendations?track_id=… \| analysis_id=…&groups=…&k=10` | Top k (1–50) with the per-group breakdown; at least one group on; expired `analysis_id` → 404 "analyse again" | ms |
| `POST /api/tracks/{track_id}/preview` | The preview refresh above; returns the working URL or "no preview" | ~0.2 s, +1 iTunes request when broken |
| `GET /api/health`, `GET /api/ready` | Exist; `ready` stays 503 until the index and CLAP are loaded | ms |

Every song in a response carries what the page shows: title, artist, album, iTunes genre, artwork URL, preview URL (or none), Apple Music link.

## My calls (open to correction)
- **Analyse once, toggle freely:** the analysis endpoints return a reference, and recommendations are a separate fast call. Features of songs we don't store (rule-breakers, uploads) are kept in memory under a random `analysis_id` for 1 hour (at most 500; the oldest go first). They're lost on a server restart; the page then asks the visitor to analyse again.
- **The index stays current without restarts:**
  - a stored on-demand song is added to the in-memory index right away (a new index with one more row is swapped in; the stats aren't recomputed);
  - every 10 minutes the API checks whether the catalog changed (song count and the newest `created_at`, i.e. the crawl ran) and, if so, rebuilds the index in the background and swaps it in.
- **Startup:** build the index, load CLAP, and run one tiny analysis to warm librosa/numba (the first one otherwise takes ~3.5 s; [[Task 04 - librosa feature extraction]]). `/api/ready` turns 200 only after that.
- **"No preview" needs a column:** `preview_url` is NOT NULL today, so a new migration (0006; 0005 is Task 8c's) adds `preview_missing_at` (nullable timestamp). A song with it set is still recommendable; the page just shows no player.
- **Visitor identity for the per-visitor limit** is the client IP. Behind Hugging Face's proxy that comes from `X-Forwarded-For`, so the server must trust the proxy's header (and only the proxy's). The limit is a token bucket per IP in memory (we already have `TokenBucket`), with idle buckets dropped.
- **No needless analyses:**
  - an iTunes candidate that is another release of a catalog song (same `song_key`) is answered with the catalog song's `track_id`; search results drop such duplicates too;
  - a rule-breaking song asked for again within the hour reuses its in-memory features (the cache is also keyed by iTunes id);
  - only analyses that actually run count toward a visitor's 5 a minute and toward the "1 running + 3 waiting" limit.
- **One server process:** the in-memory cache, visitor limits and analysis queue assume a single uvicorn worker (the Hugging Face Space runs one). More processes would need a shared store; out of scope.
- **Errors have one shape:** `{"error": "<code>", "message": "<text for the page>"}`, codes `not_found` (the "Error" case), `busy`, `rate_limited`, `too_large`, `bad_audio`, `itunes_unavailable`, `expired`. HTTP status: 404 `not_found`/`expired`, 503 `busy`/`itunes_unavailable`, 429 `rate_limited`, 413 `too_large`, 422 `bad_audio` and invalid parameters.

## Left to the builder
- Exact response models (pydantic), and how "Error" is worded on the page (Task 10).
- How the stored-link check talks to Apple's audio server (a `HEAD`, or a 1-byte ranged `GET` if `HEAD` isn't supported).
- Whether `last_used_at` writes run in the request or right after it.
- The upload size check: reject on `Content-Length` early, and stop reading at 25 MB regardless.
- The upload dependency FastAPI needs for multipart forms (check the current docs when adding it).

## Verification (what "done" looks like)
- API tests with the real test DB and fake iTunes/analyser (no network): every endpoint's happy path, the "Error" path, `busy`, `rate_limited`, `too_large`, `expired`, a rule-breaking song (recommended, not stored), a passing one (stored, then instant), preview refresh (works / broken + fixed / gone).
- Temp files gone after every analysis, including failed ones.
- Index swap: a stored song is recommendable at once; a crawl's songs appear after the refresh check.
- A live run locally: search → pick an iTunes song → recommendations → toggle switches → upload a full-length file → results; nothing left in the temp folder.
