---
tags: [concept, track/backend]
track: backend
task: 9
status: written
---
# Caching (TTL and LRU)

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 9 (`backend/app/api/analysis_cache.py`)
> 📒 Learned in: [[Task 09 - API endpoints]]

## Intuition
A cache keeps the result of expensive work close by, so asking again is cheap. Analysing a song costs ~3 s of CPU. Re-ranking its features with different switches costs ~10 ms. So we analyse once, keep the features, and let the visitor flip switches freely. Every cache has to answer two questions: **when does an entry stop being valid** (expiry) and **what goes when it's full** (eviction).

## The maths / mechanism
- **TTL (time to live):** each entry stores `expires = now + ttl`. A read after that time counts as a miss and removes the entry. Here `ttl = 1 h`: long enough for a listening session, short enough that memory frees itself.
- **Size bound:** at most `N = 500` entries. Each holds ~660 float32 numbers (~2.6 KB of features) plus the song's details, so the worst case is ~1.5 MB. It's bounded by construction, whatever visitors do.
- **Eviction order:** an `OrderedDict` keeps insertion order. Over `N`, `popitem(last=False)` drops the oldest, in O(1). This is **FIFO by insertion**, which for a 1-hour TTL is nearly the same as LRU (least recently *used*): in both, entries go roughly by age. A true LRU would call `move_to_end(key)` on every read, letting a popular analysis outlive newer, unused ones.
- **Hit ratio:** `hits / (hits + misses)`. It pays off when a hit saves far more than a miss costs. Here a hit saves ~3 s of CPU and a miss costs one dict lookup.
- **Two keys:** entries are found by a random `analysis_id` (`uuid4().hex`, 128 bits: unguessable, so one visitor can't read another's upload) and, for iTunes songs, by `itunes_track_id`. The second key makes a second visitor picking the same rule-breaking song an instant hit.

## In this project
- `AnalysisCache(ttl_seconds=3600, max_entries=500, clock=…)`: `put(groups, itunes_track_id=None, song=None)`, `get(id)`, `song(id)`, `find_itunes(itunes_id)`. One lock around the `OrderedDict` (requests run in a thread pool).
- What's cached: the raw feature groups of **uploads and rule-breaking songs**, the ones we analyse but never store. Stored songs need no cache: the database and the in-memory index *are* their cache.
- An expired id gives **404 `expired`**: the page asks the visitor to analyse again.
- The clock is injectable, so tests jump 61 minutes without waiting.
- The cache is per process and lost on restart, by design (same single-worker assumption as [[Backpressure and Load Shedding]]).

Related, at a bigger scale: **eviction of the catalog itself** ([[Eviction Policies (LRU)]]) uses real LRU via `last_used_at`, which every recommendation updates.

## Pitfalls
- **Unbounded caches are memory leaks** with a nicer name. Always cap the size.
- **Guessable keys** (sequential ids) leak data across users.
- **Stale data:** a TTL is a promise about how stale an answer may be. Features never change for a given audio file, so staleness isn't a risk here. Only memory is.
- **Caching failures:** we cache only successful analyses. A failed one should be retryable.

## Exercise
Change the cache to true LRU in one line. Then construct a sequence of `put`/`get` calls where FIFO and LRU evict different entries.

## Connects to
- [[Backpressure and Load Shedding]]
- [[Eviction Policies (LRU)]]
- [[FastAPI Internals]]
- [[Idempotency]]
- [[Threads, the GIL and Parallel IO]]
