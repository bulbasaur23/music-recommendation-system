---
tags: [hub]
---
# Mentor: learning roadmap

> A personal curriculum that follows the build. Every concept we use gets a note in `concepts/`, grouped in one folder per track below (`01 Audio` … `06 Shipping`). Planned notes (📌) already have a summary; they're written in depth when their task lands. To see *how* a concept was used and what went wrong along the way, follow its 📒 link to the task note ([[Task Log]]).
> Related: [[Home]] · [[Task Log]] · [[Concept Map]] (every concept + connection graph) · [[STATUS]] · [[PROJECT_IDEA]] · [[ENGINEERING_GUIDE]]

✅ = written in depth (the concept is in the code). Unmarked = 📌 planned: the note exists with a summary and links, and gets written in depth when its task lands. See [[Concept Map]] for the full index and diagram.

## How to use this
1. Before each task, skim the concept notes it lists.
2. After each task, read the code alongside the note. Ask "why this and not the alternative?"
3. Try the **exercise** at the end of each note; that's where understanding sticks.

## Start here
- [[How the system works]]: the whole pipeline on one page

## Track 1: Audio and signal processing (Tasks 4–5)
- [[Digital Audio Basics]] ✅: sampling rate, Nyquist and aliasing, decibels, our +3 dB downmix bug
- [[Fourier Transform and STFT]] ✅: DFT maths, windows and leakage, the time-frequency trade-off
- [[Mel Scale and Mel Spectrogram]] ✅: why we warp frequency to match human hearing
- [[MFCC]] ✅: compact timbre fingerprint (DCT of the log-mel spectrum)
- [[Spectral Features]] ✅: centroid, bandwidth, rolloff, contrast, ZCR
- [[Tempo and Onsets]] ✅ · [[Tempogram]] ✅: spectral flux, autocorrelation, octave errors, rhythm profile
- [[Chroma]] ✅ · [[Tonnetz]] ✅: pitch classes, key-invariant harmony, harmonic relationships
- [[Key Estimation]] ✅: Krumhansl-Schmuckler profiles + Pearson correlation
- [[RMS Energy]] ✅: dynamics, dB statistics, dynamic range, crest factor
- [[Audio Windowing and Aggregation]] ✅: comparing full-length uploads with 30 s previews

## Track 2: Deep learning and embeddings (Task 5)
- [[Embeddings]] ✅: meaning as geometry, unit sphere, averaging + re-normalising
- [[Contrastive Learning]] ✅: InfoNCE loss, negatives, the learned temperature
- [[CLAP]] ✅: audio + text in one shared space; our chunking, pinning and lazy loading
- [[Zero-shot Classification]] ✅: genre from text prompts, prompt ensembling, softmax temperature
- [[Transformers and HTSAT]] ✅: self-attention maths, windowed (Swin) attention, the audio encoder inside CLAP

## Track 3: Similarity search and ML evaluation (Tasks 8, 12)
- [[Feature Normalisation]] ✅: z-scores, L2 norm, why centring makes cosines discriminative (measured: raw rhythm cos +1.000 for every pair → 0), stored catalog stats
- [[Cosine Similarity]] ✅: angle vs distance, ‖a−b‖² = 2 − 2cos on unit vectors, zero vectors
- [[kNN]] ✅: brute force as matrix-vector products, deterministic ties, duplicate releases, immutable index, measured sort cost
- [[Exact vs Approximate Nearest Neighbour Search]] ✅: HNSW and FAISS (IVF, PQ) mechanics, measured brute-force timings, why toggles rule out a single ANN index, when to go two-stage
- [[Late Fusion of Feature Groups]] ✅: how the toggles combine groups; early fusion lets CLAP take 78.5% of the weight (measured)
- [[Evaluating Recommenders]]: precision@k, genre consistency, the limits of offline metrics

## Track 4: Backend engineering (Tasks 1, 3, 6, 7, 8b, 9)
- [[HTTP and REST]] ✅: methods, safe vs idempotent, status codes, keep-alive pools, timeouts, streaming
- [[FastAPI Internals]] ✅: ASGI, the event loop, dependency injection, Pydantic, lifespan, liveness/readiness; thread pool, background startup, uploads and body limits, exception handlers and middleware order (Task 9)
- [[Rate Limiting]] ✅: token bucket maths, thread safety, injectable clocks, exponential backoff + full jitter, thundering herd; per-visitor buckets on the server (Task 9)
- [[Backpressure and Load Shedding]] ✅: Little's law, bounded queues, 503 busy, shed early (body caps), check order
- [[Caching (TTL and LRU)]] ✅: TTL, size bounds, FIFO vs LRU, hit ratio, unguessable keys
- [[Idempotency]] ✅: safe retries across HTTP, DB and downloads; check-then-act races
- [[Safe Downloads and SSRF]] ✅: finally-cleanup, size caps, SSRF allowlists
- [[Testing with Mocks]] ✅: respx, fakes for time/randomness, why live smoke tests still matter
- [[Ingestion Pipelines and Failure Handling]] ✅: skip-before-work, expected failures vs bugs, validate at the boundary, run logs, dependency injection with Protocols
- [[Background Jobs and Schedulers]] ✅: web app vs worker, cron syntax, ephemeral runners, caches, concurrency groups, stale runs, failure backoff
- [[Threads, the GIL and Parallel IO]] ✅: concurrency vs parallelism, the GIL, I/O- vs CPU-bound, max(D/N, A), oversubscription, thread pools and futures, thread-safety audits
- [[Incremental Crawling]] ✅: watermarks, adaptive revisit intervals, request budgets and priority, batching cost maths, convergence when a run is cut
- [[Configuration and Secrets]] ✅: 12-factor, pydantic-settings, fail fast
- [[Structured Logging]] ✅: event names + context, JSON lines, what to log

## Track 5: Databases (Tasks 2, 6, 7, 8, 8b)
- [[Relational Modelling]] ✅: keys (surrogate vs natural, composite), constraints, ON CONFLICT idempotency, normalisation, types
- [[SQLAlchemy ORM]] ✅: engine, pool, session, ACID, identity map, transaction-per-test
- [[Alembic Migrations]] ✅: versioned schema, op.f naming, drift detection
- [[pgvector]] ✅: float32 / `halfvec` storage, distance operators (worked maths), fixed vs flexible dims, exact vs ANN
- [[Fuzzy Search with pg_trgm]] ✅: trigrams, Jaccard similarity, GIN inverted index
- [[Indexes and Query Plans]] ✅: B-tree vs GIN vs ANN, expression indexes, EXPLAIN ANALYZE
- [[Upserts and ON CONFLICT]] ✅: arbiter index, `excluded`, DO NOTHING vs DO UPDATE + RETURNING, the MVCC `xmax` trick, mutation-checking tests
- [[Transaction Design]] ✅: transaction boundaries = one fact, short transactions, isolation levels, races and deadlocks, savepoints in tests
- [[Advisory Locks]] ✅: a mutex inside Postgres, try vs blocking, session vs transaction scope, why not a lock row, AUTOCOMMIT, poolers
- [[Floating-Point Precision]] ✅: float16 vs float32 (mantissa, exponent, unit roundoff), why cosine rankings survive 16-bit CLAP, range pitfalls
- [[Eviction Policies (LRU)]] ✅: FIFO vs LFU vs LRU, hysteresis (high/low watermarks), pinning, tombstones against thrashing, NULL in NOT conditions, why deletes don't shrink the database (MVCC, VACUUM)

## Track 6: Shipping (Tasks 10–12)
- [[Docker Compose for Local Dev]] ✅: images, containers, ports, volumes, healthchecks
- [[Docker and Multi-stage Builds]]
- [[Deploying on Hugging Face Spaces]]
- [[CI with GitHub Actions]] ✅: our workflow step by step, service containers, locked installs

## Recommended external resources
- *Fundamentals of Music Processing*, Meinard Müller: the textbook for chroma, tempo and the STFT
- librosa docs, "Tutorial" + "Feature extraction"
- CLAP paper: Wu et al. 2023, *Large-scale Contrastive Language-Audio Pretraining*
- CLIP paper: Radford et al. 2021 (the idea CLAP copies)
- *Designing Data-Intensive Applications*, Kleppmann: backend and DB thinking
- FastAPI docs, "Advanced User Guide"
