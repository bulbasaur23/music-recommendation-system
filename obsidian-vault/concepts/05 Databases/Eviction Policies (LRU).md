---
tags: [concept, track/database]
track: database
task: 8b
status: written
---
# Eviction Policies (LRU)

> Track 5: Databases · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 8b (`app/worker/evict.py`)
> 📒 Learned in: [[Task 08b - Catalog growth and retention]]

## Intuition
A bookshelf has room for 100 books. To add one when it's full, one must go. Which one?
- **FIFO** (first in, first out): the one that's been on the shelf longest. Simple, but it throws out a classic you read every week.
- **LFU** (least frequently used): the one read the fewest times. Good long-term, but a book read 50 times five years ago stays forever.
- **LRU** (least recently used): the one you haven't touched for the longest. A book you used yesterday is safe, however old it is.

LRU is the usual default (CPU caches, Redis, browsers), because **what was used recently is likely to be used again soon**. That property is called *temporal locality*.

Our catalog is that shelf: the free database holds about 50,000 songs (`catalog_cap`). New releases and chart songs keep arriving, so something must go.

## The mechanism
**Recency.** Each song's "last used" is `COALESCE(last_used_at, created_at)`. Task 9 sets `last_used_at` whenever a song is a search hit, a query or a recommendation. Until then, or for a song never used, it falls back to when the song was added. Eviction deletes in ascending order of that value, with `id` as the tie-break.
- **Cold-start consequence:** with no usage yet, LRU degrades to FIFO ("oldest added goes first").

**Hysteresis (high and low watermarks).** Eviction starts above **95%** of the cap and deletes down to **90%**.
- Worked example at a cap of 50,000: start above 47,500 → delete down to 45,000 = 2,500 songs.
- At ~300 new songs per crawl, the next eviction comes ~8 crawls (2 days) later.
- With one threshold (start = target), every crawl at the cap would run a small eviction: more work, and a stats refresh every time.

**Pinning (protected songs).** Never evicted, whatever their recency:

| Rule | Window | Why |
|---|---|---|
| on a chart | last 14 days | people are looking for these right now |
| released | last 90 days | the "fresh" in fresh recommendations |
| added by a user | last 30 days | someone just asked for it |
| a famous artist's top 10 | while famous | on a quiet site LRU = FIFO, and famous artists' classics are added first, so they would go first |

**Anti-thrashing (tombstones).** Each evicted id is written to `evicted_tracks`. Back-catalog planning skips those ids for 180 days, so a song isn't deleted and re-added in a loop. Charts, new releases and user searches can still bring it back, because those are real signals that it matters.

**Batched deletes.** Deletes run 1,000 songs per transaction. Each transaction:
- upserts the ids into `evicted_tracks`;
- deletes the `tracks` rows (their `track_features` go with them, `ON DELETE CASCADE`).

Short transactions keep locks brief and the write-ahead log per commit small.

## Why the database stays the same size
Postgres doesn't overwrite or shrink on delete (MVCC: every row version stays until no transaction can see it). A deleted row becomes a **dead tuple**:
- **VACUUM** (autovacuum runs it in the background) marks that space free *inside the table's files*;
- the next inserts reuse it;
- the file on disk doesn't shrink (only `VACUUM FULL` does that, and it locks the table).

So at steady state (evict 2,500, then add 2,500 over the next crawls) the database stays about the same size. That is what the free tier's 500 MB limit needs. The crawl reports `pg_database_size()` and warns above 90% of the budget.

## In this project
`evict(sessions, now=, cfg=EvictSettings, dry_run=)` in `app/worker/evict.py`:
- **counts** songs with features at the current `FEATURE_VERSION`;
- **selects** the `n − target` least recently used unprotected songs in one query;
- **deletes** them in batches;
- **reports** `short_by` when too many songs are protected.

The crawl calls it after ingest and ranks, and before the stats refresh. `python -m app.worker evict --dry-run` previews the result: it prints the count and the first 10 songs that would go.

## Pitfalls
- **SQL's three-valued logic.** `NOT (last_charted_at >= x OR …)` is **NULL**, not true, when `last_charted_at` is NULL, and `WHERE NULL` drops the row. Unguarded, that rule would have made every never-charted song unevictable. Each branch is now written `col IS NOT NULL AND col >= x`, and `famous IS TRUE` is false (never NULL) when no artist row is joined. Removing the guards made 11 tests fail.
- **Mostly protected catalogs.** If almost everything is protected, eviction can't reach the target. It deletes what it can, logs `eviction_short`, and reports `short_by`. The fix then is a policy one (shorter windows or a bigger cap), not a silent failure.
- **Stale statistics after a swap.** Evicting 300 songs and adding 300 keeps the count unchanged, so a count-based staleness check would never fire. The stats now also refresh when any features were stored after they were computed. See [[Feature Normalisation]].
- **New songs without their protection.** Chart songs ingested in a crawl were first marked as charted *before* the ingest. The new ones had no `last_charted_at`, so the same crawl's eviction could delete them. Marking now happens after ingest.
- **Protection keyed on the wrong identity.** "Is on a chart" was matched by iTunes track id, but every release of a song (single, album, deluxe) has its own id. When the chart listed the single and we stored the album copy, the copy stayed evictable while the song charted. A protection rule must match the same identity the catalog dedupes on: here `song_key` (artist + title), not the release id.

## Exercise
The cap is 1,000 and the catalog holds 960 songs; 880 of them are protected. How many songs does eviction try to delete, how many does it delete, and what is `short_by`? Which single setting change would let it reach the target, and what does that change cost the users?

## Connects to
- [[Incremental Crawling]]: what fills the shelf
- [[Transaction Design]]: why deletes run in batches
- [[Upserts and ON CONFLICT]]: recording evictions in `evicted_tracks`
- [[Indexes and Query Plans]]: the ordered victim query (an expression index on `COALESCE(last_used_at, created_at)` if it ever gets slow)
- [[Feature Normalisation]]: the stats that must refresh after a swap
- [[Advisory Locks]]: `evict` never runs during a crawl's ingest
