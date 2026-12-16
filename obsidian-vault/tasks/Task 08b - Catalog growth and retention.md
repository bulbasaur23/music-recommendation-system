---
tags: [task]
task: 8b
status: done
date: 2026-12-15
commits: [bbc5a1a, ff83824, 8aa559c, cba4c77, ff5a8bc, 88904f1, f8d8e4f, c0974a5, 18a9749, 95ed94a, 8fae04c]
tests: 385 passed + 11 slow
---
# Task 08b · Catalog growth and retention

> [[Task Log]] · ← [[Task 08 - Similarity engine]] · next → [[Task 08c - Half-precision CLAP storage]]
> Design: `specs/2026-12-15-task-8b-catalog-growth-design.md` · Plan: `plans/2026-12-15-task-8b-catalog-growth.md`

## Goal
Keep recommendations fresh as artists release new music, and keep the catalog inside Supabase's free 500 MB. Each crawl now grows the catalog from three sources under one budget: new releases first, then the US and UK charts, then each artist's best-known songs. Once the catalog is near its 50,000-song cap, the least recently used songs make room.

## What was built
```
crawl (one run, under the advisory lock)
 ├─ sync the curated famous list (150 artists)          app/worker/artists.py
 ├─ backfill artist id + release date of old tracks
 ├─ read 15 English-language genre charts × US + UK      app/worker/crawl.py
 │    └─ look up the new chart songs once → register new artists; no preview → back off
 ├─ plan (one request budget: 60 iTunes calls; one song limit: 300)
 │    1. new releases: due artists' newest albums, originals only, whole   app/worker/planner.py
 │    2. chart songs: round-robin across genres, originals only            app/worker/originals.py
 │    3. back catalog: top 50 (famous) / top 10 (others) the catalog lacks
 ├─ ingest (parallel downloads, one analysis at a time)  app/ingest/pipeline.py
 ├─ mark chart songs charted · write each artist's popularity ranks
 ├─ evict least recently used songs above 95% of the cap  app/worker/evict.py
 ├─ refresh feature_stats if stale (count changed OR features newer than the stats)
 └─ report catalog size + database bytes (warn above 90% of 500 MB)
```

| File | Role |
|---|---|
| `migrations/versions/0003_artists_and_retention.py` | `artists`, `evicted_tracks`; `tracks` gains `itunes_artist_id`, `release_date`, `last_charted_at`, `artist_rank`, `last_used_at` |
| `migrations/versions/0004_rank_owner.py` | `tracks.ranked_for_artist_id`: whose top list a rank belongs to (joint songs) |
| `app/itunes/client.py` | `artist_albums`, `album_tracks`, `artist_top_songs` (batched, grouped by requested artist); `top_song_ids(country=)` |
| `app/itunes/models.py` | `ItunesAlbum`, `clean_text` (strips invisible characters), artist id / release date / collection id on tracks |
| `app/itunes/famous_artists.py` | the curated famous list: 150 artists, 10 per English-language genre |
| `app/itunes/genres.py` | `CHART_GENRES` = the 15 English-language seed genres (Latin, K-Pop, World dropped) |
| `app/worker/originals.py` | originals-only filter: markers (live, remix, DJ mix, karaoke…), short tracks, non-Latin script, other artists' songs, duplicates |
| `app/worker/artists.py` | famous-list sync, artist registry, artist backfill, chart marks |
| `app/worker/planner.py` | `plan_releases`, `plan_catalog`, `apply_ranks`, `RequestBudget`, `PlanSettings` |
| `app/worker/evict.py` | `evict`, `EvictSettings`, `EvictionReport` |
| `app/worker/crawl.py`, `__main__.py` | the wiring above; `evict [--dry-run]` CLI; new report fields |
| `app/similarity/stats.py` | `stats_are_stale` also checks timestamps |

## Concepts
- [[Incremental Crawling]] (new): watermarks, adaptive revisit intervals, one request budget, convergence when a run is cut.
- [[Eviction Policies (LRU)]] (new): LRU vs FIFO/LFU, 95/90 hysteresis, pinned songs, tombstones against thrashing, MVCC space reuse.
- [[Feature Normalisation]]: the stats must refresh after an evict-and-add swap at the same count.
- [[Upserts and ON CONFLICT]]: artist registration (`DO NOTHING … RETURNING`), famous sync and eviction records (`DO UPDATE`).
- [[Transaction Design]]: planning never holds a transaction across network calls; deletes run 1,000 per transaction.
- [[Rate Limiting]]: planning has its own 60-request budget on top of the token bucket.

## Decisions and their logic
**Yours (2026-12-15):**

| Decision | Alternatives considered | Why this one |
|---|---|---|
| **Originals only** | originals + remixes; everything Apple lists | storage is the limit, so every near-duplicate takes a slot from a different song |
| **Famous artists: top 50 + every new release; others: top 10 + every new release** | full discographies for 200 (≈ 50k songs, the whole cap); 40 full discographies | measured ~250 originals per famous artist; variety of artists matters most for "sounds like" discovery |
| **Cap 50,000 songs, as a setting** | 150,000 (needs `halfvec` + trimmed `raw`, ~120k is the real free ceiling) | ~6 KB/song measured; 50k leaves room for Postgres to work. `halfvec` waits until we're near the cap |
| **One crawl with a planner** | a job per source; a work-queue table | one lock, one shared budget, one report; a queue can grow out of it later if Task 9 needs one |
| **Stay on Postgres + pgvector** | MongoDB Atlas (512 MB free) | same size limit, larger rows by default, and a rewrite of Tasks 2/6/7/8 for nothing |
| **Least recently used eviction, famous artists' top 10 protected** | pure LRU | on a quiet site LRU = "oldest added goes first", which would delete the classics first |
| **Curated famous list now; usage-based fame later** | chart-based fame (seasonal: Sinatra in December, content farms) | stable and explainable; usage takes over once it can rank ≥ 10 artists per genre |
| **English-language catalog via US + UK charts** | artists born/based in the UK/US (MusicBrainz) | keeps Drake, AC/DC, Avicii; drops the Latin, K-Pop and World genres; non-Latin-script titles rejected; instrumentals kept |
| **Stats stale when features are newer than the stats** | count only | at the cap, evict-and-add keeps the count unchanged |
| **Scaling path:** Oracle Always Free / Pinecone / Qdrant if the catalog outgrows Supabase free | paying now | not needed under 50k |

**Mine (open to correction):**

| Decision | Alternatives considered | Why this one |
|---|---|---|
| New releases by the **album** route; back catalog by the **song** route | songs only (`sort=recent`) | album names reveal live/remix releases before any track is fetched; only the song route has popularity order |
| Batches of 50 artists, 100 albums per lookup | one id per request | measured live: no truncation at 100 × 20 songs; 100/100 albums answered |
| Fetch 3× the target per artist | exactly the target | the top rows include features on others' songs, live versions and duplicate releases |
| An artist is rescheduled only when all its planned songs fit | always reschedule | otherwise songs cut by the run's limit are lost (see errors) |
| Exclusions per source: the 180-day cooldown blocks only the back catalog (matched on every release id of the song) | block evicted songs everywhere | the spec lets charts, new releases and user searches bring a song back |
| A dry run records facts (artists, chart dates) but no schedule, backoff, ingest or ranks | a fully read-only dry run | a dry run on an empty registry would otherwise plan nothing |
| Hysteresis 95% → 90%, deletes 1,000 per transaction | one threshold; one big delete | eviction every ~8 crawls instead of every crawl; short locks |
| Remasters and re-issues count as originals, also as new releases (user, 2026-12-16) | skip them in the new-releases step | they're real versions of the song; `song_key` already keeps only one copy of each song, so a remaster gets in only when we don't hold the song yet |

## Errors and problems faced
| # | Symptom | Root cause | Fix | Lesson |
|---|---|---|---|---|
| 1 | The famous-list resolution script crashed printing an artist name | a LEFT-TO-RIGHT MARK (U+200E) in a look-alike profile "‎The ‎Weeknd ‎", printed to a cp1252 console | `PYTHONIOENCODING=utf-8` for the script; `clean_text` strips Unicode format characters from all Apple text; a look-alike guard rejects such profiles | Apple's text can contain invisible characters: clean at the boundary |
| 2 | The resumed resolution misread its own progress file | the file had been written in cp1252 and was read as UTF-8 | converted it; every file is now written with explicit UTF-8 | always name the encoding when writing files on Windows |
| 3 | A background run was killed for low memory and lost all its progress | `grep` buffers its output to a file, so nothing was on disk when the process died | each resolved artist is appended to a results file immediately; the retry resumed from there | long jobs persist progress per item, not at the end |
| 4 | I told you collaborations live under separate ids like "Kanye West & JAY-Z" | a guess, not checked against raw data | raw rows showed a joint song is filed under the *first-credited* artist's id, and artist lookups include features on others' songs → `credits_artist` matches every credited name | inspect raw data before explaining it |
| 5 | 8 famous artists got 0 top songs at first (Kanye, Nicki Minaj, Frank Ocean…) | their top rows were features and joint songs filed under other ids | joint credits now count for every credited artist; the rank owner is stored in `ranked_for_artist_id` | |
| 6 | Planned release songs cut by the run limit would never come back | the release watermark moved past them; back-catalog artists were marked "checked" for 30 days | `max_tracks`: an artist is rescheduled only when all its songs fit; the first that doesn't is taken in part and stays due | a watermark advances only over work actually done |
| 7 | A dry run would make the next real run skip artists | planning rescheduled artists even on dry runs | `dry_run=True` writes no schedule | a dry run must not change what later runs do |
| 8 | New chart artists might not be due in the crawl that found them | `next_check_at` came from the database's `now()`, compared with Python's clock; Docker's VM clock can drift | the crawl's `now` is passed to every insert | compare timestamps from one clock |
| 9 | Chart songs added by a crawl had no eviction protection in that same crawl | `mark_charted` ran before ingest, when the new songs didn't exist yet | marked after ingest; a crawl test and a mutation check pin it | order side effects after what they describe |
| 10 | `session.get(TrackFeatures, id)` failed in a test | `track_features` has a composite primary key `(track_id, feature_version)` | `session.get(TrackFeatures, (id, FEATURE_VERSION))` | |
| 11 | A mutation check reported a misleading result | Windows Python can't read Git Bash's `/tmp`, so the "mutation" re-ran the previous one | re-ran with `sed` | verify a mutation was applied before trusting its result |
| 12 | Two planner tests set the batch size on the fake, which had no effect | the planner batches artists itself | `PlanSettings.artist_batch_size` | |
| 14 | The live 30-song crawl stored 11 Elton John "(Apple Music Live)" tracks, a Whitney Houston "Symphonic" re-recording, and a 2003 song from a new EP | the live marker only matched "Live" at the start of a label; "symphonic"/"orchestral" weren't markers; a new release's tracks were trusted to be new | the marker now matches the word "live" anywhere in a label, and album names ending in "Live"; added symphonic/orchestral; tracks whose own release date is not after the watermark are rejected (`not_new`). Re-judged offline, the fixed filter rejects all 13 | check real output by eye: the unit tests only covered the label shapes I had imagined |
| 15 | `pytest -m slow` failed: `'int' object has no attribute 'artist_id'` | the live batch test still treated `artist_top_songs` as a list; the collaboration fix made it a dict keyed by requested artist, and slow tests don't run in the normal suite | the test reads the dict | after changing a return type, run the slow tests too |
| 16 | Final review: if a run died mid-ingest (job timeout, circuit breaker), its planned new releases were lost for good | the planners moved each artist's watermark (`newest_release_date`) and `next_check_at` at *planning* time, before any song was stored; the unstored songs were then never "new" again | the planners take a `deferred` list; the crawl runs those schedule writes only after `ingest_many` returns, so a dead run leaves its artists due (`test_a_crawl_that_dies_during_ingest_leaves_release_artists_due`) | a bookmark moves only after the work it marks is done (the same rule as a queue's ack-after-processing) |
| 17 | Final review: an artist Apple left out of a batched top-songs answer lost all its ranks and was marked checked | no rows was read as "an empty top list"; `apply_ranks(..., [])` then cleared the ranks, right before eviction, so a quiet site's famous classics lost protection. Famous batches also asked for 50 × 150 ≈ 7,500 rows, about 3× the largest response ever measured | no rows = no answer: no top list, ranks stay, artist stays due (`unanswered`); batches are cut so ids × per-id limit ≤ `MAX_LOOKUP_ROWS` (2,400) (famous: 16 artists per call) | absence of data is not data; and never rely on an API size you haven't measured |
| 18 | Final review: a joint song's famous protection could be taken by a non-famous co-artist | `ranked_for_artist_id` has one owner and the last writer won; famous artists are planned first, so the non-famous co-artist always wrote last ("Under Pressure": Queen & Bowie) | a rank changes hands only to a stronger claim: famous beats non-famous, then the better rank (`test_a_famous_artists_rank_is_not_taken_over_by_a_non_famous_co_artist`) | with one owner column, define who wins a conflict explicitly; the default is whoever happens to write last |
| 19 | Final review: my error-14 fix rejected real songs: albums "Long Live", "We Live - Single"; titles "(Can't Live Without Your) Love and Affection", `Theme (From "Live and Let Die")`, Bach's "Air (From Orchestral Suite No. 3)" | the live marker matched "live" anywhere in a label; album names ending in "live" were all rejected; "From …" labels name a source, not a version | labels match "live" only as their first or last word; labels starting "from " are never markers; album rule only for named live series (Apple Music Live, BBC Radio 1 Live…). Re-checked: all 13 live leaks still rejected | a fix for leaks needs false-positive tests in the same commit; I wrote only the leaks |
| 20 | Final review: a pre-order album (future release date) could move a famous artist's watermark past its own album | the newest album date was taken with no cap at today; on release day the album's date equalled the watermark, so it was never "new" | albums dated after today are ignored for both planning and the watermark (`test_future_pre_order_albums_are_ignored`) | clamp external timestamps to now before using them as a high-water mark |
| 21 | The user's 50-song crawl (2026-12-16) stored "Giant Steps (226 bpm – Live from The Tiberi Tapes)", a live recording | labels were split only on a hyphen " - "; Apple also writes en/em dashes, so "Live from …" never became a label of its own. `song_key` had the same gap ("– Remastered 2011" didn't merge with the original) | en and em dashes are folded to " - " in `originals._labels` and `catalog._clean` (3 reject cases, 3 keep cases, 3 `song_key` cases; dropping the fold fails 3 tests) | normalise punctuation variants before parsing text you don't control |
| 13 | The plan predicted that "Live Forever" would break when markers were checked on the bare title | a wrong prediction: "Remix Your Mind" was what broke | kept the test; the plan was wrong, not the code | |

## Verification
- **Slow live tests:** 11 passed (after error 15).
- **After the review (user's calls):** `evict` on its own now refreshes stale stats (`test_the_evict_command_refreshes_stale_stats`, `test_an_evict_dry_run_leaves_the_stats_alone`; both mutation-checked); an artist's stored name stays as Apple first gave it, joint credits included; the exact label "Original Mix" counts as an original; the eviction cooldown checks every release id of a song; a lookup error while backfilling artist ids is logged and the crawl carries on; only artists of chart songs that pass the filter are registered; a charting song is marked charted whichever release of it we store; **25% of each run is reserved for chart songs** (`chart_share`; unused share goes back to releases; tests for overflowing releases, an unused share and a zero share, three mutations caught) (matched by `song_key`, so the album copy is protected while the single charts) (tests for each, each mutation-checked; one weak test, which a looser "Original Mix" rule would also have passed, was strengthened).
- **Final whole-branch review** (fresh reviewer, Opus): no critical, 5 important (errors 16–20, all fixed test-first, each mutation-checked), 8 minor (deferred; listed in STATUS).
- **Suite:** 385 passed, 11 slow deselected; ruff clean; `alembic check` clean; migrations 0003/0004 applied to the dev DB (0003 down/up round trip kept all 308 tracks).
- **Mutation checks**, every one caught:
  - **originals filter:** album filter off; markers on the bare title;
  - **artists:** look-alike guard off; grouping by row id; script check on the title only;
  - **planner:** no famous-first ordering; no album ownership check; no 90-day floor; clearing other artists' ranks; ignoring exclusions; matching by id only;
  - **crawl:** charts before releases; a dry run that backs off; no ranks; no chart marks; the catalog ignoring the room left;
  - **eviction:** famous clause dropped or always true; ordering by `created_at` only; no NULL guards (11 tests fail); chart marks before ingest;
  - **stats:** no timestamp check; `>=` instead of `>`.
- **Live run on the dev DB (2026-12-15):**
  - **Dry run** (`crawl --limit 30 --dry-run`, ~3 min):
    - **Artists:** all 308 old tracks got their artist id (0 left NULL); 1,467 artists registered (150 famous, 1,111 new from the charts).
    - **Requests:** 30 charts read; planning spent **2 of 60** requests.
    - **Candidates:** 30, all new releases (famous artists come first, and they filled the limit).
    - **Rejected:** 68 marked (live/remix…), 27 other artists' songs, 25 duplicates, 6 non-Latin script, 2 short, 1,804 over the limit.
    - **No preview:** 168 chart ids weren't playable in the US store; they back off.
  - **Real crawl** (`crawl --limit 30`, ~6 min):
    - **Result:** 30 added, 0 failed, 15.4 s per song (CLAP on CPU); stats refreshed for 338 songs; database **11.1 MB** (no warning).
    - **Retries:** 6 preview downloads were cut short by Apple's server and succeeded on retry (the known truncation from Task 7).
    - **By eye:** 13 of the 30 were not originals → error 14, fixed.
    - **Known limit:** "Songs In The Key Of Life - The EP" (Stevie Wonder) and "Infinite EP" (Eminem) re-package old songs with new dates. No name rule catches them; it's acceptable, since they are still those artists' real songs.
  - **Eviction preview** (`MUSICREC_CATALOG_CAP=250 evict --dry-run`):
    - 83 needed, 60 evictable, `short_by` 23: 234 of the 308 songs are on a current chart, so they're protected.
    - The first in line are leftovers from the old Latin charts and unused Christmas songs.
    - No famous top-10 song is among them. (A weak check: no ranks existed yet at that point.)
  - **The 13 non-original songs stored before the fix** are still in the dev DB. Eviction will remove them over time; they were not deleted by hand.

## Hand-offs to later tasks
- **Task 9 (API):**
  - set `tracks.last_used_at` when a song is a search hit, a query or a recommendation (batch the updates; one per request is plenty);
  - register `artists` rows for songs users add on demand;
  - count per-artist usage, so fame can later come from usage (option C) once it can rank ≥ 10 artists per genre.
- **Task 11 (deploy):** the cron's `--limit` and `MUSICREC_CATALOG_CAP` on Supabase; watch `db_mb` in the job summary.
- **Near the cap:** measure `halfvec` (16-bit vectors) and a trimmed `raw`, about 2× more songs.

## Connects to
- [[Task Log]]
- [[Incremental Crawling]] · [[Eviction Policies (LRU)]] · [[Feature Normalisation]] · [[Upserts and ON CONFLICT]] · [[Transaction Design]] · [[Rate Limiting]]
