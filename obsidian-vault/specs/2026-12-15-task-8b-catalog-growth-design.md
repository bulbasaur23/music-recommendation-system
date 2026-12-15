---
tags: [spec]
task: 8b
status: implemented
date: 2026-12-15
---
# Task 8b · Catalog growth and retention: design

> Parent design: [[2026-12-10-music-recsys-design]] · Task note: [[Task 08b - Catalog growth and retention]] · Decided with the user on 2026-12-15.
> **Status: implemented** (2026-12-15, branch `task-8b-catalog-growth`). Deviations made during the build are in the task note's decisions table: songs cut by the run limit leave their artist due, a dry run moves no schedule, the eviction cooldown blocks only the back catalog, and chart songs are marked charted after ingest.

## Intent: why
The user wants recommendations that stay **current**: when an artist releases new music, it should become recommendable within days, not only when it happens to be on a genre chart. The catalog must also stay inside **Supabase's free 500 MB** for good.

Today the worker only reads 18 genre Top-Song charts. That tops out at about 1,800–3,600 distinct songs, and nothing is ever removed.

## Goals
1. **New releases** from known artists are found and added within about a day for famous artists, and within about a week for the rest.
2. **Originals only** (user): no remixes, DJ mixes, live or karaoke/instrumental versions, no very short spoken tracks, and no second copy of a song we already have.
3. **Per-artist depth** (user, option A):
   - **Famous artists:** a **curated list** of about 10 per seed genre, about 180 artists (user, option A). They get their **top 50** songs plus every new release in full.
     - **Not chart-based:** chart presence is seasonal (Frank Sinatra had 18 chart songs in mid-December), and counting chart songs rewards acts that flood a niche chart.
     - **Later (user, option C), depending on users:** switch to *usage-based* fame (the artists users search for and get recommended most) only once usage is enough to rank at least 10 artists per seed genre. Until then the curated list stays in charge. The exact threshold is decided when C is built, after Task 9 records usage.
   - **Everyone else:** their **top 10** songs plus every new release in full.
4. **Bounded size:** a catalog cap of **50,000 songs** (user). It is a **setting** (`MUSICREC_CATALOG_CAP`), not a constant in code, so raising it needs no code change:
   - **When the storage changes:** e.g. Supabase Pro (8 GB) or Oracle Always Free (200 GB); see the scaling decision in [[STATUS]].
   - **When the row shrink lands** (`halfvec` vectors + a trimmed `raw`): measured ≈ 3.1 KB/song, so a practical ceiling of ~120k on the free 500 MB, but only after a test shows rankings match the float32 ones on the real catalog.
   - **Before raising it:** re-measure bytes per song and check the database-size warning (§8) has headroom.
    From 95% full, the **least recently used** songs are evicted (user), and protected songs are never evicted. This includes **each famous artist's top 10** (user), so on a quiet site, where least-recently-used degenerates into "oldest added first", the classics added first are not the first to go.
5. **The stats stay correct:** `feature_stats` refresh whenever the catalog changed, including when eviction and additions leave the count unchanged.
6. **Visible size:** every crawl reports the database size and warns before the 500 MB limit is close.

## Non-goals
- Shrinking rows (`halfvec`, trimming `raw`). The user chose a 50k cap; the shrink is a later step, done when we approach the cap. The cap setting is then raised (Goal 4).
- "Related artists" discovery: the iTunes API has none. New artists come from the charts. Task 9 will also add artists of songs users search for.
- ~~Other countries' stores~~ **Changed 2026-12-15 (user): English-language songs only, option A.** The crawl reads the genre charts of the **US and UK** stores (`chart_countries`, default `["US", "GB"]`) for the 15 English-language genres (`CHART_GENRES` = `SEED_GENRES` minus Latin, K-Pop, World; `SEED_GENRES` itself stays as the CLAP genre-feature label set, so no `FEATURE_VERSION` bump). Songs whose title or artist uses a non-Latin script are rejected (`"script"`). The famous list drops those three genres (150 artists) and Andrea Bocelli (replaced by Philip Glass). Instrumentals stay. Rejected alternatives: detecting the sung language from audio (Whisper; ~150 MB model, +1–2 s/song) and filtering by artist origin country (MusicBrainz; would drop Drake, The Weeknd, AC/DC, Avicii). Measured: the UK Pop chart had 88 songs, 73 in the US store (lookups and previews stay `country=US`), 58 not on the US Pop chart.
- Moving off Postgres. MongoDB was considered and rejected: same 512 MB free limit, ~3× larger vectors by default, and a rewrite of Tasks 2/6/7/8.

## Anti-goals: failure even if it "works"
- The catalog fills with remixes, live versions or duplicate releases.
- A crawl breaks the iTunes rate limit (~20 requests/min) or the 60-minute Actions job limit.
- Eviction removes songs people actually use, or songs that are on the charts or newly released.
- **Thrashing:** a song is evicted, then re-added by the next crawl, then evicted again.
- Stale normalisation stats after evictions.

## Constraints
- Every iTunes call goes through `ItunesClient` (token bucket + retries). Audio is downloaded only via `download_preview` and never stored.
- Catalog writes go through `Ingestor`. One crawl at a time: the advisory lock is already taken by `crawl()`.
- Schema changes only via a new Alembic migration (**0003**), with names wrapped in `op.f()`.
- The Actions job has a 60-minute timeout. Ingest takes about 5–10 s per track with 4 workers, so 300 tracks ≈ 25–50 min. **Planning must stay within a few minutes.**

## What the live recon showed (2026-12-15, through `ItunesClient`)
- **Artist ids:** `lookup?id=<trackId>` returns `artistId`. `ItunesTrack` drops it today.
- **Songs in popularity order:** `lookup?id=<artistId>&entity=song&limit=200` returns the artist's songs by popularity. Ozzy: "Iron Man", "Mama, I'm Coming Home", "No More Tears", … So "top N" is one request.
- **Albums, newest first:** `lookup?id=<artistId>&entity=album&sort=recent&limit=N` lists albums newest first, each with `collectionName`, `releaseDate`, `trackCount`.
- **Album names carry the filter signal:**
  - "Back To The Beginning (Live)"
  - "Gods Of Rock N Roll (Stripped Down Orchestral Mix)"
  - "… (40th Anniversary Expanded Edition)"
  - "Crack Cocaine - Single"
- **Several ids per request:** `lookup?id=a1,a2,a3&entity=song&limit=5` gives **5 per artist**. Several album ids in one lookup give each album's full tracklist (16 + 1 + 1 as listed).
- **"Recent" is noisy:**
  - Adele's newest tracks were DJ-mix remixes ("… (Remix) [Mixed]").
  - Ozzy's newest were a live album with spoken tracks ("Ozzy Thanks The Fans").
  - Ozzy's 200 tracks hold only 139 distinct titles.
- **Discography sizes** (distinct originals, album route + filters + `song_key`):

  | Artist | Distinct originals |
  |---|---|
  | Metallica | 387 |
  | Beatles | 356 |
  | Drake | 351+ |
  | Taylor Swift | 284+ |
  | BTS | 225 |
  | Ed Sheeran | 184 |
  | Bad Bunny | 142 |
  | Adele | 50 |

  The average is ~250. Full discographies for 200 artists would fill the whole cap, which is why the user chose option A.
- **`musicArtist`** gives only id, name and genre. That's useful for finding an artist by name, not for crawling.
- **Storage:** ≈ 6.0 KB per song measured, so 500 MB ≈ 80k songs in theory. 50k leaves room for Postgres's own needs.

## Approaches considered
| Approach | Trade-off | Chosen? |
|---|---|---|
| **1. One crawl with a planner** | One cron job, one lock, one report; the budget is shared across sources. The crawl does more, so planning lives in its own module of plain, testable functions | ✅ user |
| 2. A separate job per source (`crawl charts`, `crawl releases`, `crawl backfill`, `evict`) | Each is simple; but fixed budget shares, four workflows, all competing for one lock, and eviction must coordinate with all | |
| 3. A work-queue table filled by planners and drained by ingest | Inspectable, and Task 9 could enqueue; but a stateful table and lifecycle we don't need yet. It can grow out of 1 later | |

## Design

### 1. Data (migration 0003)
**`artists`:** one row per iTunes artist we track.

| Column | Meaning |
|---|---|
| `itunes_artist_id` BIGINT PK | Apple's `artistId` |
| `name` TEXT | latest seen |
| `genre` TEXT NULL | Apple's `primaryGenreName` (display and analysis only) |
| `famous` BOOL NOT NULL DEFAULT false | true if on the curated list; synced from the file at the start of each crawl |
| `newest_release_date` DATE NULL | newest *original* release already handled; albums at or before this date are not "new" |
| `next_check_at` TIMESTAMPTZ NOT NULL | when to look for new releases again |
| `backfill_checked_at` TIMESTAMPTZ NULL | when the artist's top songs were last compared with the catalog. Re-checked every **30 days**, because popularity shifts *(builder-check call: replaces a stored counter, see §4.5)* |
| `created_at` | |

**The curated list:** `app/itunes/famous_artists.py`, one entry per artist: `(itunes_artist_id, name, seed_genre)`, about 10 per seed genre.
- **Drafted by Claude, reviewed and edited by the user** before it is merged.
- **Ids are fixed in the file**, resolved once with a `musicArtist` search and checked by name. Searching by name at runtime could match the wrong artist.
- **A test** checks that every seed genre has entries, the ids are unique, and the count is about 180.
- **Syncing:** each crawl upserts these into `artists` (`famous = true`, `next_check_at = now` for new rows) and sets `famous = false` on artists removed from the file.

**`tracks` gains:**
- `itunes_artist_id` BIGINT NULL (indexed; no FK, because on-demand songs may come from artists we don't track);
- `release_date` DATE NULL;
- `last_charted_at` TIMESTAMPTZ NULL: set for stored tracks whenever they appear on a chart *(builder-check call: protection must not depend on every chart being readable in one run)*;
- `artist_rank` SMALLINT NULL: the song's position in its artist's popularity list (1 = most popular), set by the back-catalog check (§4.5) and refreshed with it every 30 days. Songs that drop out of the list get NULL. Used for the top-10 protection;
- `ranked_for_artist_id` BIGINT NULL (migration 0004): whose top list gave that rank. A joint song ("Eslabon Armado & Peso Pluma") is filed under the first-credited artist's id but can be in a co-artist's top list.
- `last_used_at` TIMESTAMPTZ NULL. This is set by the API in Task 9 when a song is a search hit, a query or a recommendation. Until then it is NULL, and eviction uses `COALESCE(last_used_at, created_at)`.

**`evicted_tracks`:** `itunes_track_id` BIGINT PK, `evicted_at`. It prevents thrashing: back-catalog planning skips songs evicted in the last **180 days**. Charts, new releases and on-demand searches may still bring a song back, because those are real demand.

**Existing 308 tracks:** at the start of a crawl, tracks with a NULL `itunes_artist_id` are looked up in batches (≈3 requests today) to fill in the artist id and release date and create the `artists` rows.

### 2. iTunes client additions (`app/itunes/`)
- `ItunesTrack` gains `artist_id`, `release_date`, `collection_id`, `collection_name`.
- A new `ItunesAlbum` model: `collection_id`, `name`, `artist_id`, `release_date`, `track_count`.
- `artist_albums(artist_ids, per_artist, recent=True)` → albums.
- `album_tracks(collection_ids)` → tracks.
- `artist_top_songs(artist_ids, per_artist)` → tracks in Apple's popularity order.
- All of them batch ids. **Verify live** how many artist or album ids one lookup accepts; tracks use 150 today.
- A slow live test per new method, as for the existing ones.

### 3. Originals filter (`app/worker/originals.py`: pure functions, no I/O)
- **Album rejected** if its name matches (case-insensitive) live / remix / mix / mixed / DJ mix / karaoke / instrumental / greatest hits / best of / hits / collection / anthology / essentials / tribute / sessions / playlist.
  - Anniversary, deluxe and expanded editions are **kept** but deduplicated. Their bonus demos and live takes are removed by the track rules.
- **Track rejected** if:
  - its title matches the same markers, or "commentary", "interview", "voice memo";
  - it is shorter than **60 s**;
  - its artist isn't the artist being crawled. This drops other artists' songs that feature them, and compilation tracks.
- **Duplicates:** `song_key` (Task 8) against the catalog's keys. Within one plan, the copy with the **earliest `release_date`** is kept, which is usually the original album.
- Every rejection is counted by reason in the crawl report, so the rules can be tuned from real runs.
- The starting regexes come from the recon script. The tests use the real titles above.

### 4. The planner (`app/worker/planner.py`)
The budget is the crawl's `--limit` (default 300). A **request budget** per plan (default 60 iTunes calls ≈ 3 min at 20/min) keeps planning short. Sources stop when it runs out. It covers the **artist work** (steps 3 and 5 and their lookups). The 18 chart reads and the chart-track artist lookups (≈ 30 calls) happen every run anyway and are not counted *(builder-check call)*.

1. **Charts** (as now): read the 18 charts. Then:
   - look up chart tracks without a known artist (batched);
   - create `artists` rows for new artists, with `next_check_at = now` and `newest_release_date` = NULL.
2. **Famous set:** `artists.famous = true`, synced from the curated list at the start of the crawl.
3. **New releases:**
   - **Which artists:** those with `next_check_at ≤ now`, famous first, then oldest `next_check_at` first, as many as the request budget allows.
   - **Which albums count:** `artist_albums(recent, per_artist=5)` → albums with `release_date > newest_release_date` that pass the album filter.
     - First check of a new artist: only albums from the last **90 days** count as new. The rest is back catalog, so we don't treat a whole discography as "new".
   - **Tracks:** fetch the tracklists, apply the track filter, take **all** remaining tracks.
   - **Update the artist:**
     - `newest_release_date`;
     - `next_check_at` = now + **1 day** (famous), **7 days** (others), or **30 days** if the artist's newest release is more than 365 days old.
4. **Chart songs:** the existing round-robin candidates, through the track filter and dedupe.
5. **Back catalog.** The rule is: an artist's **top `target` originals** (50 famous, 10 others), in Apple's popularity order, should be in the catalog.
   - **Which artists:** those whose `backfill_checked_at` is NULL or older than 30 days, famous first, then oldest `created_at` first.
   - **Fetching:** `artist_top_songs(per_artist = target × 2)`, then the filter. The first `target` distinct originals are the artist's top list.
   - **Queued:** the ones not yet stored, minus songs backing off and songs evicted within 180 days.
   - **Then:** set `backfill_checked_at`, and write `artist_rank` + `ranked_for_artist_id` (1…target) on the artist's stored songs in the list, clearing it on the artist's songs no longer in it.
   - **Collaborations (measured 2026-12-15):** a batched artist lookup lists each requested artist's row, then its results, so rows are grouped by position, not by their own `artistId`. A song counts for an artist if it is filed under their id **or** its credit names them among several artists ("KAROL G & Peso Pluma"). Features on someone else's song ("Beyoncé - Ego [feat. Kanye West]") stay with the main artist. A single-name credit that merely reads like the artist (a look-alike profile) is rejected. Features take result slots (Kanye's top 6: 5 features), so the planner fetches 3x the target.
   - **Why no counter:** a stored count drifts (evictions, new releases, songs added through other sources), but this rule recomputes the truth each time. New releases are extra: they don't use up the top-N slots *(builder-check call)*.
6. **Fill the budget in order:** new releases → chart songs → back catalog (a quarter of each run (`chart_share`, 0.25) is kept for chart songs, because they are offered only while they chart; a share the charts can't fill goes back to the others; added after the final review, user), de-duplicated across sources, skipping ids already stored or backing off (as today). Each candidate keeps its **reason**, recorded in the report.

### 5. Ingest
This is unchanged: `Ingestor.ingest_many(workers=4)`. After ingest, the stored rows get `itunes_artist_id` and `release_date` from the candidate's metadata (the `Ingestor` upsert writes the new `ItunesTrack` fields).

### 6. Eviction (`app/worker/evict.py`)
It runs inside the crawl, after ingest and before the stats refresh. There is also a CLI: `python -m app.worker evict --dry-run`.

1. **When:** if the catalog size (tracks with features at `FEATURE_VERSION`) is > **95%** of `catalog_cap`, delete down to **90%**.
2. **Never evict (protected):**
   - songs with `last_charted_at` in the last **14 days**;
   - songs with a `release_date` in the last **90 days**;
   - `source = 'on_demand'` songs added in the last **30 days**;
   - **each famous artist's top 10:** `artist_rank ≤ 10` and the artist in `ranked_for_artist_id` is famous (about 1,800 songs, under 4% of the cap). An artist removed from the curated list loses the protection, and the songs then compete on least-recently-used like any other (user).
3. **Order:** `COALESCE(last_used_at, created_at)` ascending, then `id`. This is least recently used, not oldest released.
4. **Delete** the `tracks` rows (features cascade), and record them in `evicted_tracks`.
6. **Bulk deletes** run in one transaction per batch of ~1,000.

### 7. Stats staleness (stronger)
`stats_are_stale` returns true if the stats are missing, **or** `n_tracks` ≠ the song count, **or** any `track_features.created_at` is later than the stats' `computed_at`. After an eviction the crawl always recomputes. Removal-only and swap cases are both covered.

### 8. Size monitoring
- The report gains `catalog_tracks`, `evicted`, `db_bytes` (`pg_database_size(current_database())`), candidates by reason, and rejections by reason.
- If `db_bytes > 0.9 × db_size_budget`, log a warning and put a line in the GitHub step summary.

### 9. Settings (`MUSICREC_…`; defaults)
| Setting | Default |
|---|---|
| `catalog_cap` | 50,000 (raise per Goal 4) |
| `evict_start_fraction` | 0.95 |
| `evict_target_fraction` | 0.90 |
| `famous_top_songs` | 50 |
| `other_top_songs` | 10 |
| `release_check_days_famous` | 1 |
| `release_check_days_other` | 7 |
| `release_check_days_inactive` | 30 |
| `inactive_after_days` | 365 |
| `new_artist_release_window_days` | 90 |
| `protect_recent_release_days` | 90 |
| `protect_charted_days` | 14 |
| `protect_famous_top_songs` | 10 |
| `backfill_recheck_days` | 30 |
| `protect_user_add_days` | 30 |
| `evicted_cooldown_days` | 180 |
| `min_track_seconds` | 60 |
| `plan_max_requests` | 60 |
| `db_size_budget_mb` | 500 |
| `chart_share` | 0.25 |

## Testing and verification
- **TDD**, as for every task.
  - **Filter functions:** tested with the real titles from recon.
  - **The planner:** tested with fake clients covering priority order, the request budget, the first-check 90-day window, next-check scheduling, and syncing the curated famous list.
  - **Eviction:** tested against the test DB, covering protection rules (including a famous artist's top 10 surviving while it is the oldest-added and never used), LRU order, cooldown and the stats refresh.
  - **The migration:** `alembic check`.
  - **Mutation checks** on the protection rules and the filter.
- **Live:** slow tests for the new client methods. Then a small real crawl on the dev DB with `--limit 30`, with the report checked by hand: reasons, rejections, artists created, db size.
- **Eviction on real data:** with a tiny `catalog_cap` (e.g. 250) on the dev DB, confirm the right songs go, with a dry run first.

## Hand-offs
- **Task 9:**
  - set `tracks.last_used_at` for search hits, queries and recommendations. Batch the updates, because a page of 10 recommendations must not cost 10 writes;
  - create or refresh `artists` rows for songs users add on demand;
  - record usage per artist. That is what a later switch to **usage-based fame** (option C) will rank by.

### Text from Apple
Invisible format characters (zero-width spaces, left-to-right marks, BOMs) are stripped from every title, artist, album and genre where Apple's data enters (`clean_text` in `app/itunes/models.py`), with NFC normalisation. Found live: a look-alike profile named "\u200eThe \u200eWeeknd \u200e".

## Left to the builder
- The exact regex lists (start from recon and tune from the rejection counts).
- Batch sizes, after the live max-ids check.
- The split of the request budget between sources if the budget is tight.
- Whether `evict` and planning get separate CLI subcommands, beyond `evict --dry-run`.

## Connects to
- [[2026-12-10-music-recsys-design]]
- [[STATUS]]
- [[Task 08 - Similarity engine]]
