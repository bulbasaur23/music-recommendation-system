---
tags: [concept, track/backend]
track: backend
task: 8b
status: written
---
# Incremental Crawling

> Track 4: Backend · Back to [[MENTOR]] · [[Concept Map]] · Used in Task 8b (`app/worker/planner.py`, `app/worker/crawl.py`)
> 📒 Learned in: [[Task 08b - Catalog growth and retention]]

## Intuition
A record shop doesn't re-read every label's whole catalogue each morning. It keeps a list of artists, notes **when each one last released something**, and checks the busy ones often and the quiet ones rarely. When something new appears, it orders just that.

**Incremental crawling** works the same way. Instead of re-reading a whole source on every run, each run asks only "what changed since I last looked?", for the parts most likely to have changed, within a fixed budget of requests. Three ideas carry it:
1. **A watermark per item:** the newest thing already seen (`artists.newest_release_date`).
2. **A revisit schedule per item:** when to look again (`artists.next_check_at`).
3. **A budget and a priority order:** what to do first when there isn't time for everything.

## The mechanism
**Watermark.** On each check the planner asks Apple for an artist's 5 newest albums (`sort=recent`). Only albums released **after** the watermark are new, and only their tracklists are fetched. The watermark then moves up to the newest original album seen.
- **First check:** there is no watermark yet, so "new" means the last 90 days. Older songs come in through the back catalog instead, by popularity, not by date.
- **Which albums count:** a live album, a remix compilation or a "Greatest Hits" never moves the watermark, because it isn't a new song.

**Adaptive revisit intervals.** Web crawlers revisit a page at a rate matched to how often it changes; we do the same per artist.

| Artist | Next check | Why |
|---|---|---|
| Famous (curated list, 150) | 1 day | releases matter most, and they release often |
| Others | 7 days | most artists release a few times a year |
| Inactive (nothing in 365 days, or nothing known) | 30 days | almost never changes; checking daily wastes requests |

**Batching and cost.** One `lookup` request carries up to 50 artist ids, so a check costs about 2 requests per 50 artists: one for the albums, one for the new albums' tracklists. Worked example for 150 famous artists and 1,000 others:
- famous, daily: 150 / 50 = 3 batches → ≈ 6 requests per day;
- others, weekly: 1,000 / 7 ≈ 143 a day → 3 batches → ≈ 6 requests per day;
- **≈ 12 requests a day** to keep 1,150 artists current. Re-reading their full catalogues would take hundreds.

At the iTunes limit of about 20 requests a minute, the per-run planning budget (`plan_max_requests = 60`) is about 3 minutes.

**Priority under a budget.** Each run fills at most `limit` songs (300) in a fixed order: **new releases → chart songs → back catalog**. Famous artists come first within each source. Whatever doesn't fit waits for the next run.

**Perishable work gets a reserved share.** A pure priority order starves the lower sources whenever the top one has a backlog (on the first crawls, 90 days of releases from 1,467 artists). That is harmless for work that waits: a cut release keeps its artist due. It is harmful for work that expires: a chart song is offered only while it charts. So `chart_share` (0.25) keeps a quarter of each run for chart songs, and what they can't fill goes back to the others. With `limit` = 300: `reserve = min(⌊300 × 0.25⌋, chart songs available)` = up to 75, so releases get at least 225. Operating systems schedule the same way: strict priority starves low-priority jobs, so schedulers guarantee each class a minimum share.

## In this project
- `plan_releases`: due artists (`next_check_at <= now`), famous first, in batches of 50 while the budget lasts.
- `plan_catalog`: each artist's top 10 (famous: top 50) by Apple's popularity order, rechecked every 30 days. It recomputes "what's missing" each time rather than keeping a counter that would drift.
- `crawl`: merges the three sources, de-duplicates by id and by `song_key`, then ingests.
- **Measured on the dev DB (Task 10):** see the task note for `plan_api_calls`, the number of candidates by source, and the rejections.

## Pitfalls
- **A watermark that moves past work you didn't do.** Our first version moved an artist's watermark even when the run's limit cut some of its new songs; those songs would never have been planned again. The fix: an artist is rescheduled only when **all** its songs fit. The first one that doesn't fit is taken in part and stays due. The next run re-checks it, finds the stored songs already known, and takes the rest. It converges.
- **A dry run that changes the schedule.** If a dry run rescheduled artists, the next real run would skip them. The planners take `dry_run=True` and then write nothing to the schedule.
- **Two clocks.** New artists got `next_check_at` from the database's `now()`, but the crawl compared it with Python's clock. Docker's VM clock can drift from the host's, so a new artist might not be due in the very crawl that found it. We now pass the crawl's own `now` everywhere.
- **Watermarks from the wrong things.** A look-alike profile ("‎The ‎Weeknd ‎" with invisible characters) or another act's album in an artist's lookup would move the watermark wrongly. Albums must belong to the artist (`is_by_artist`) and be originals.
- **Failure mid-run.** An `ItunesError` stops that source only. Finished batches keep their results, and unchecked artists stay due.

## Exercise
An artist was last checked on 1 March with watermark 10 February. On 8 March Apple lists: a single (5 March), a live album (6 March) and a deluxe re-issue of an old album (released 2019). Which tracklists are fetched? What is the watermark afterwards, and when is the artist due next (it isn't famous)? Now suppose the run's limit cuts the single's second song: what happens to the watermark and the schedule?

## Connects to
- [[Background Jobs and Schedulers]]: the cron that runs each crawl
- [[Rate Limiting]]: the request budget is spent through the token bucket
- [[Idempotency]]: a cut or failed run is simply run again and converges
- [[Ingestion Pipelines and Failure Handling]]: what happens to each planned song
- [[Eviction Policies (LRU)]]: what comes in here goes out there when the catalog is full
- [[Upserts and ON CONFLICT]]: artist registration and famous-list sync
