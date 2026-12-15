---
tags: [plan]
task: 8b
date: 2026-12-15
---
# Task 8b · Catalog growth and retention: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** the crawl grows the catalog artist by artist (new releases → charts → back catalog, originals only) and keeps it under a 50k-song cap by least-recently-used eviction.

**Architecture:** one crawl, one advisory lock, one report, as today. A new planner (`app/worker/planner.py`) builds the candidate list from three sources under one song budget and one request budget. Pure filtering lives in `app/worker/originals.py`, artist bookkeeping in `app/worker/artists.py`, eviction in `app/worker/evict.py`. Ingest is unchanged (`Ingestor.ingest_many`).

**Tech stack:** Python 3.11, SQLAlchemy 2.1 + psycopg 3, Alembic, Postgres 16 + pgvector, httpx + respx, pytest.

**Spec:** [[2026-12-15-task-8b-catalog-growth-design]] (`obsidian-vault/specs/2026-12-15-task-8b-catalog-growth-design.md`). Read it first.

## Global constraints
- Every iTunes call goes through `ItunesClient` (token bucket 20/min + retries). Audio is downloaded only via `download_preview` and never stored.
- Catalog writes go through `Ingestor`. One crawl at a time, under the advisory lock `crawl()` already takes.
- Schema changes only in **new** migration `0003_artists_and_retention.py`, with every constraint and index name wrapped in `op.f()`. `tests/test_db_schema.py::test_migrations_match_orm_models` must keep passing.
- Threads never share a DB session. CPU-heavy work never runs in `async def`.
- Settings defaults, verbatim from the spec:

  | Setting | Default |
  |---|---|
  | `catalog_cap` | 50,000 |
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
  | `protect_user_add_days` | 30 |
  | `protect_famous_top_songs` | 10 |
  | `backfill_recheck_days` | 30 |
  | `evicted_cooldown_days` | 180 |
  | `min_track_seconds` | 60 |
  | `plan_max_requests` | 60 |
  | `db_size_budget_mb` | 500 |
- Files are written with LF line endings (never PowerShell `Set-Content` or `[IO.File]`).
- Each task ends with `uv run ruff check . && uv run ruff format --check .` clean, plus the task's tests passing. The full suite (`uv run pytest`) runs at the end of Tasks 8, 9 and 11.

## Review focus
1. **Real titles that contain marker words as ordinary words** ("Live Forever", "Live and Let Die", "Mixed Up", "Remix Your Mind" as an album) must be **kept**: markers count only inside brackets, after " - ", or as a whole compilation/live album name. Pinned in Task 3.
2. **Apple results with missing fields** (no `releaseDate`, no `collectionId`, no `artistId`) must parse to `None` without crashing. A missing release date is never treated as "new". Pinned in Tasks 2 and 5.
3. **An artist id that returns nothing** (removed from the store) must not crash planning, and its `next_check_at` still advances. Pinned in Task 5.
4. **A catalog that is mostly protected:** eviction removes what it can, logs `eviction_short`, and never loops or fails. Pinned in Task 8.
5. **iTunes failing mid-plan** (`ItunesError` from an artist lookup): that source stops, the crawl continues with what it already has, and unchecked artists keep their old `next_check_at`. Pinned in Task 7.

---

### Task 1: Schema, models and settings

**Files:**
- Create: `backend/migrations/versions/0003_artists_and_retention.py`
- Modify: `backend/app/db/models.py`, `backend/app/core/config.py`, `backend/.env.example`
- Test: `backend/tests/test_db_schema.py`, `backend/tests/test_config.py`

**Interfaces (produces):**
- `Artist` (`artists`):

  | Column | Type |
  |---|---|
  | `itunes_artist_id` | BIGINT PK |
  | `name` | TEXT NOT NULL |
  | `genre` | TEXT NULL |
  | `famous` | BOOL NOT NULL, server default `false` |
  | `newest_release_date` | DATE NULL |
  | `next_check_at` | TIMESTAMPTZ NOT NULL, server default `now()` |
  | `backfill_checked_at` | TIMESTAMPTZ NULL |
  | `created_at` | TIMESTAMPTZ NOT NULL, server default `now()` |
- `EvictedTrack` (`evicted_tracks`): `itunes_track_id` BIGINT PK, `evicted_at` TIMESTAMPTZ NOT NULL, server default `now()`.
- `Track` gains:
  - `itunes_artist_id` BIGINT NULL, indexed (`ix_tracks_itunes_artist_id`), **no FK**;
  - `release_date` DATE NULL;
  - `last_charted_at` TIMESTAMPTZ NULL;
  - `artist_rank` SMALLINT NULL, with CHECK `artist_rank > 0` (name `artist_rank_positive`);
  - `last_used_at` TIMESTAMPTZ NULL.
- `Settings` gains every setting in the Global constraints table, with those defaults, as `Field(..., gt=0)`. The two fractions use `gt=0, le=1`. A validator requires `evict_target_fraction < evict_start_fraction`.

- [ ] **Step 1: Write failing tests.** In `test_db_schema.py`:
  - `test_artist_defaults`: insert `Artist(itunes_artist_id=1, name="A")`, flush, refresh → `famous is False`, `next_check_at` is not None, `newest_release_date is None`.
  - `test_artist_rank_must_be_positive`: a `Track` with `artist_rank=0` raises `IntegrityError` on flush.
  - `test_evicted_track_round_trip`.

  In `test_config.py`:
  - `test_retention_defaults`: `Settings().catalog_cap == 50_000 and Settings().evict_start_fraction == 0.95`;
  - `test_evict_target_must_be_below_start` raises `ValidationError`.
- [ ] **Step 2: Run them.** `cd backend && uv run pytest tests/test_db_schema.py tests/test_config.py -q`. Expected: FAIL (`Artist` cannot be imported).
- [ ] **Step 3: Implement** the models, the hand-written migration `0003` (revises `0002`; the downgrade drops what the upgrade adds), the settings, and the `.env.example` entries (commented, with defaults).
- [ ] **Step 4: Verify.**
  - `uv run alembic upgrade head && uv run alembic check` → "No new upgrade operations detected".
  - `uv run pytest tests/test_db_schema.py tests/test_config.py -q` → PASS, including `test_migrations_match_orm_models`.
- [ ] **Step 5: Commit:** `feat(8b): artists, evicted_tracks and retention columns (migration 0003)`.

### Task 2: iTunes models, client methods and stored artist metadata

**Files:**
- Modify: `backend/app/itunes/models.py`, `backend/app/itunes/client.py`, `backend/app/ingest/pipeline.py` (`METADATA_COLUMNS`, `_track_row`), `backend/tests/ingest_fakes.py`
- Test: `backend/tests/test_itunes_client.py`, `backend/tests/test_itunes_live.py` (slow), `backend/tests/test_ingest_pipeline.py`

**Interfaces (produces):**
- **`ItunesTrack` gains:**
  - `artist_id: int | None` (from `artistId`);
  - `release_date: date | None` (the first 10 characters of `releaseDate` → `date.fromisoformat`; `None` if missing or unparseable);
  - `collection_id: int | None` (from `collectionId`).
- **`ItunesAlbum(BaseModel)`:** `collection_id: int`, `name: str`, `artist_id: int`, `release_date: date | None`, `track_count: int | None`. Its `from_api(raw) -> ItunesAlbum | None` returns None unless `wrapperType == "collection"` and the ids are present.
- **`ItunesClient`:**
  - `artist_albums(artist_ids: Iterable[int], per_artist: int = 5) -> list[ItunesAlbum]`: lookup with `entity=album`, `sort=recent`, `limit=per_artist`.
  - `album_tracks(collection_ids: Iterable[int]) -> list[ItunesTrack]`: lookup with `entity=song`, `limit=200`.
  - `artist_top_songs(artist_ids: Iterable[int], per_artist: int) -> list[ItunesTrack]`: lookup with `entity=song`, `limit=per_artist`. Apple's order is kept: popularity, per artist.
  - All three batch their ids: `ARTIST_BATCH_SIZE` and `ALBUM_BATCH_SIZE` are module constants, set in Step 4.
  - **A new `api_calls: int` attribute**, incremented once per HTTP request in `_get_json` (not per retry). The planner uses it for the request budget.
- **`Ingestor`:** the stored `tracks` row gets `itunes_artist_id` and `release_date` from the `ItunesTrack`. Both are added to `METADATA_COLUMNS`, so a re-ingest refreshes them.
- **`FakeItunes`** gains the same three methods, backed by dicts (`albums_by_artist`, `tracks_by_album`, `top_by_artist`), plus `api_calls`.

- [ ] **Step 1: Write failing tests** (respx, as in the existing file):
  - `test_lookup_parses_artist_id_release_date_and_collection`: expect `artist_id == 886834`, `release_date == date(1980, 9, 12)`, `collection_id == 42`.
  - `test_missing_release_date_and_ids_parse_as_none` (review focus 2).
  - `test_artist_albums_requests_recent_albums_per_artist`: assert the query has `entity=album`, `sort=recent`, `limit=5`, and comma-joined ids. Results parse to `ItunesAlbum`, and track and artist rows are skipped.
  - `test_album_tracks_batches_collection_ids`.
  - `test_artist_top_songs_keeps_apples_order`.
  - `test_api_calls_counts_http_requests_not_retries`: one 503 then a 200 → `api_calls == 1`.
  - In `test_ingest_pipeline.py`: `test_stored_track_keeps_artist_id_and_release_date`.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_itunes_client.py tests/test_ingest_pipeline.py -q` → FAIL.
- [ ] **Step 3: Implement** the models, the client methods and the ingest columns.
- [ ] **Step 4: Measure the batch sizes live.**
  - Add `test_artist_and_album_lookups_accept_large_batches` to `test_itunes_live.py` (`@pytest.mark.slow`). It looks up 50 known artist ids at once and 50 known album ids at once, and asserts every id is answered.
  - Run it: `uv run pytest -m slow tests/test_itunes_live.py -k batches -q`.
  - Set `ARTIST_BATCH_SIZE` and `ALBUM_BATCH_SIZE` to the largest size that passes (try 50, then 100). Write the measured value in a comment.
- [ ] **Step 5: Verify.** `uv run pytest tests/test_itunes_client.py tests/test_ingest_pipeline.py -q` → PASS.
- [ ] **Step 6: Commit:** `feat(8b): artist/album lookups, artist id and release date on tracks`.

### Task 3: Originals filter (pure functions)

**Files:**
- Create: `backend/app/worker/originals.py`
- Test: `backend/tests/test_worker_originals.py`

**Interfaces (produces):**
- `album_is_original(name: str) -> bool`
- `track_rejection(track: ItunesTrack, artist_id: int | None, min_seconds: int) -> str | None`. It returns a reason (`"marker"`, `"short"` or `"other_artist"`) or `None`.
  - `"other_artist"` applies only when `artist_id` is given and differs.
  - `"short"` applies when `duration_ms` is known and below `min_seconds × 1000`.
- `pick_originals(tracks: Iterable[ItunesTrack], *, artist_id: int | None, min_seconds: int, known_keys: Collection[str] = ()) -> tuple[list[ItunesTrack], Counter[str]]`:
  - drops rejected tracks, and tracks whose `song_key` is in `known_keys` (reason `"duplicate"`);
  - within the input, keeps one track per `song_key`: the earliest `release_date`, with `None` treated as latest, and ties broken by lower `itunes_track_id`;
  - the output is in **the order each key first appeared**, so popularity order survives.

**Marker rule (decides review focus 1):** a marker counts only in
- the contents of a `(...)` or `[...]` group;
- a trailing `" - ..."` suffix;
- for albums, the **whole name**.

The non-original markers (casefolded, word-bounded) are:
- `live` alone, or `live (at|from|in|on) …`;
- anything containing `remix`;
- `mix` / `mixed` (alone or at the end, e.g. "Club Mix", "[Mixed]");
- `dj mix`, `karaoke`, `instrumental`, `a cappella`, `commentary`, `interview`, `voice memo`.

Whole album names are also rejected when they contain `greatest hits`, `best of`, `the essential`, `essentials`, `collection`, `anthology`, `tribute`, `sessions` or `playlist`, or start with `live at|from|in|on`. Anniversary, deluxe and expanded editions are **kept**.

- [ ] **Step 1: Write failing tests** (real titles from recon, parametrised):
  - **Albums rejected:** "Back To The Beginning (Live)", "Gods Of Rock N Roll (Stripped Down Orchestral Mix) [feat. Steve Stevens] - Single", "Greatest Hits", "The Essential Ozzy Osbourne", "Live at Wembley '86".
  - **Albums kept:** "Patient Number 9", "No More Tears (30th Anniversary Expanded Edition)", "Crack Cocaine - Single", "Live Forever - Single".
  - **Tracks rejected:**
    - "Rolling in the Deep (Remix) [Mixed]" → `"marker"`;
    - "Ozzy Thanks The Fans (Live From Back To The Beginning)" → `"marker"`;
    - a 45-second track → `"short"`;
    - another artist's track → `"other_artist"`.
  - **Tracks kept:** "Live Forever", "Live and Let Die", "Mixed Up", "Hello", "Bohemian Rhapsody - Remastered 2011".
  - **`test_pick_originals_keeps_earliest_release_and_first_seen_order`.**
  - **`test_pick_originals_counts_duplicates_of_known_songs`.**
- [ ] **Step 2: Run them.** `uv run pytest tests/test_worker_originals.py -q` → FAIL (module missing).
- [ ] **Step 3: Implement** `originals.py`. Reuse `app.similarity.catalog.song_key` for keys.
- [ ] **Step 4: Verify.** The same command → PASS.
- [ ] **Step 5: Mutation-check:**
  - make `album_is_original` always return `True` → a test fails;
  - apply the track markers to the bare title → "Live Forever" fails;
  - restore both.
- [ ] **Step 6: Commit:** `feat(8b): originals-only filter for albums and tracks`.

### Task 4: Curated famous list, artist bookkeeping, backfilling existing tracks

**Files:**
- Create: `backend/app/itunes/famous_artists.py`, `backend/app/worker/artists.py`
- Test: `backend/tests/test_worker_artists.py`

**Interfaces (produces):**
- **`famous_artists.py`:**
  - `class FamousArtist(NamedTuple): itunes_artist_id: int; name: str; genre: str` (`genre` ∈ `SEED_GENRES.values()`);
  - `FAMOUS_ARTISTS: tuple[FamousArtist, ...]`.
- **`artists.py`:**
  - `sync_famous(session: Session, famous: Iterable[FamousArtist]) -> int`: upserts every entry with `famous=true`, name and genre (`next_check_at` keeps its default for new rows), and sets `famous=false` on artists not in the list. Returns how many rows are famous.
  - `register_artists(session: Session, tracks: Iterable[ItunesTrack]) -> int`: inserts an `artists` row (name, genre = `itunes_genre`) for every distinct `artist_id` not yet known, with `ON CONFLICT DO NOTHING`. Returns the number inserted. Tracks with `artist_id=None` are ignored.
  - `class TrackLookup(Protocol): def lookup(self, track_ids: Iterable[int]) -> list[ItunesTrack]: ...`, defined in `artists.py`. Both `ItunesClient` and `FakeItunes` fit it.
  - `backfill_track_artists(sessions: sessionmaker[Session], itunes: TrackLookup) -> int`: tracks with `itunes_artist_id IS NULL` → `itunes.lookup(ids)` → update `itunes_artist_id` and `release_date`, then `register_artists`. Returns the tracks updated.
  - `mark_charted(session: Session, itunes_track_ids: Collection[int], now: datetime) -> int`: sets `last_charted_at`.

- [ ] **Step 1: Draft the list (user checkpoint).**
  - Write the draft names, about 10 per seed genre (180), in a scratchpad script that resolves each name with a `musicArtist` search through `ItunesClient` (≈180 calls, ~9 min at 20/min).
  - Print name → id → Apple primary genre.
  - **Show the table to the user, and apply their edits before writing the file.** Ids are fixed in the file, never resolved at runtime.
- [ ] **Step 2: Write failing tests:**
  - `test_famous_list_covers_every_seed_genre` (8–12 each, 150–200 total, unique ids, valid genres);
  - `test_sync_famous_sets_and_clears_the_flag`;
  - `test_register_artists_adds_only_new_ones`;
  - `test_backfill_fills_artist_id_and_release_date_for_old_tracks` (FakeItunes lookup);
  - `test_backfill_ignores_tracks_apple_no_longer_returns` (review focus 2);
  - `test_mark_charted_sets_last_charted_at`.
- [ ] **Step 3: Run them.** `uv run pytest tests/test_worker_artists.py -q` → FAIL.
- [ ] **Step 4: Implement** both modules.
- [ ] **Step 5: Verify.** The same command → PASS.
- [ ] **Step 6: Commit:** `feat(8b): curated famous artists, artist registry and artist backfill`.

### Task 5: Planner, part 1: new releases

**Files:**
- Create: `backend/app/worker/planner.py`
- Test: `backend/tests/test_worker_planner.py`

**Interfaces (produces):**
- `class CatalogSource(Protocol)`: `top_song_ids`, `lookup`, `artist_albums`, `album_tracks`, `artist_top_songs`, `api_calls: int`. Matches `ItunesClient` and `FakeItunes`.
- `@dataclass(frozen=True) class PlanSettings` holds the planner fields from the settings table. `PlanSettings.from_settings(settings)`.
- `class RequestBudget`:
  - `__init__(self, source: CatalogSource, max_requests: int)`;
  - `remaining -> int`, computed as `max_requests - (source.api_calls - start)`.
- `plan_releases(session: Session, itunes: CatalogSource, *, now: datetime, cfg: PlanSettings, known_keys: Collection[str], budget: RequestBudget) -> tuple[list[ItunesTrack], Counter[str]]`.

**Rules (from the spec):**
- **Due artists:** `next_check_at <= now`, ordered by `famous DESC, next_check_at, itunes_artist_id`. They're processed in batches of `ARTIST_BATCH_SIZE` while `budget.remaining > 0`.
- **Album pass:** `artist_albums(batch, per_artist=5)`. Then, per artist:
  - `baseline = newest_release_date`, or `now.date() - 90 days` when it's NULL (first check);
  - albums that are original and have `release_date > baseline` have their tracklists fetched (`album_tracks`, batched);
  - the tracks go through `pick_originals(artist_id=…, known_keys=…)`.
- **Artist update:**
  - `newest_release_date = max(existing, newest release_date among the original albums returned)`. It's updated even when the album is older than the window, so the next check only counts newer ones.
  - `next_check_at = now + (30 d if newest_release_date is None or older than now - 365 d; else 1 d if famous; else 7 d)`.
  - An artist with no albums returned (review focus 3) still gets `next_check_at` advanced.

- [ ] **Step 1: Write failing tests** (test DB + `FakeItunes`, fixed `now`):
  - `test_first_check_takes_only_albums_from_the_last_90_days`;
  - `test_later_checks_take_only_albums_newer_than_the_last_seen`;
  - `test_live_albums_are_skipped_without_fetching_their_tracks` (assert `album_tracks` is never called for them);
  - `test_next_check_is_daily_for_famous_weekly_for_others_monthly_for_inactive`;
  - `test_famous_artists_are_checked_first_when_the_budget_is_short`;
  - `test_an_artist_apple_returns_nothing_for_still_gets_rescheduled`;
  - `test_tracks_already_in_the_catalog_are_not_planned_again`.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_worker_planner.py -q` → FAIL.
- [ ] **Step 3: Implement** `CatalogSource`, `PlanSettings`, `RequestBudget` and `plan_releases`.
- [ ] **Step 4: Verify.** The same command → PASS.
- [ ] **Step 5: Commit:** `feat(8b): planner finds new original releases per artist`.

### Task 6: Planner, part 2: back catalog and artist ranks

**Files:**
- Modify: `backend/app/worker/planner.py`
- Test: `backend/tests/test_worker_planner.py`

**Interfaces (produces):**
- `plan_catalog(session: Session, itunes: CatalogSource, *, now: datetime, cfg: PlanSettings, catalog_keys: Mapping[str, int], excluded_ids: Collection[int], budget: RequestBudget) -> tuple[list[ItunesTrack], dict[int, int], Counter[str]]`.
  - It returns the tracks to ingest and `ranks: {itunes_track_id: rank}` for those tracks.
  - `catalog_keys` maps `song_key` → `tracks.id` for stored songs.
- `apply_ranks(session: Session, artist_id: int, ranked_track_ids: Mapping[int, int]) -> None`: sets `artist_rank` on the artist's stored tracks (by `tracks.id`) and clears it on that artist's other tracks.
  - **Amended 2026-12-15 (collaborations):** `apply_ranks(session, artist_id, top_keys: Sequence[str]) -> int` resolves the top list's song keys against all stored tracks (a joint song is filed under the co-artist's id), sets `artist_rank` + `ranked_for_artist_id = artist_id`, and clears both on tracks whose `ranked_for_artist_id = artist_id` that left the list. `plan_catalog` returns `top_lists: dict[int, list[str]]` instead of per-track ranks. `artist_albums`/`artist_top_songs` return `dict[requested_artist_id, list]`; `pick_originals(..., artist_name=)` accepts joint credits.

**Rules:**
- **Artists:** those with `backfill_checked_at IS NULL OR < now - 30 d`, famous first, then `created_at`.
  - Famous artists use target 50 (`per_artist=150`), the others target 10 (`per_artist=30`); 3x because features take slots, in separate batches.
- **The top list:** `pick_originals(..., known_keys=())` → the first `target` keys.
  - Keys already stored get their rank via `apply_ranks`, matched through `catalog_keys`.
  - The others are returned for ingest unless their id is in `excluded_ids` (backing off, or evicted within the last `evicted_cooldown_days`).
- **Then:** set `backfill_checked_at = now`.
- **Ranks for newly stored songs** are written by the crawl after ingest (Task 7) from the returned `ranks`.

- [ ] **Step 1: Write failing tests:**
  - `test_back_catalog_plans_the_top_10_missing_originals_in_popularity_order`;
  - `test_famous_artists_get_their_top_50`;
  - `test_songs_already_stored_under_another_release_get_their_rank_not_a_second_copy`;
  - `test_songs_in_eviction_cooldown_or_backoff_are_not_planned`;
  - `test_ranks_are_cleared_for_songs_that_left_the_top_list`;
  - `test_an_artist_is_rechecked_only_after_30_days`.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_worker_planner.py -q` → FAIL.
- [ ] **Step 3: Implement** `plan_catalog` and `apply_ranks`.
- [ ] **Step 4: Verify.** The same command → PASS.
- [ ] **Step 5: Commit:** `feat(8b): back-catalog planning with per-artist popularity ranks`.

### Task 7: Wire the planner into the crawl

**Files:**
- Modify: `backend/app/worker/crawl.py`, `backend/app/worker/__main__.py` (`summarise`), `backend/tests/test_worker_crawl.py` (`FakeCharts` gains the new methods through `FakeItunes`)
- Test: `backend/tests/test_worker_crawl.py`

**Interfaces:**
- **Consumes:** Tasks 2–6.
- **Produces:**
  - `crawl(..., itunes: CatalogSource, cfg: PlanSettings | None = None, ...)`: the `ChartSource` protocol is replaced by `CatalogSource`, and `cfg=None` means `PlanSettings.from_settings(get_settings())`.
  - `CrawlReport` gains:
    - `candidates_by_reason: dict[str, int]` (keys `release`, `chart`, `catalog`);
    - `rejected: dict[str, int]`;
    - `new_artists: int`;
    - `plan_api_calls: int`.
  - `candidates` stays a `list[int]`.

**`_crawl_locked` order:**
1. close stale runs, sweep orphans (as now);
2. `sync_famous(FAMOUS_ARTISTS)`;
3. `backfill_track_artists`;
4. read the charts (as now, including the "none readable" outage) → `itunes.lookup(all chart ids)` once → `register_artists`, `mark_charted`, and chart ids missing from the lookup → `record_failure` (the existing `no_preview` behaviour);
5. `RequestBudget(itunes, cfg.plan_max_requests)` starts **after** step 4;
6. compute the excluded ids: stored, backing off, and evicted within 180 days;
7. `plan_releases`;
8. chart candidates: the existing `round_robin` order → `pick_originals(artist_id=None, known_keys=…)`;
9. `plan_catalog`;
10. merge **releases → charts → catalog**, de-duplicated by id and `song_key`, cut to `limit`;
11. dry run → stop;
12. `ingest_many`;
13. `apply_ranks` for stored catalog candidates.

**Error handling (review focus 5):** an `ItunesError` raised inside `plan_releases` or `plan_catalog` is logged (`plan_source_failed`). That source stops, and the crawl continues. Artists not yet processed keep their `next_check_at`.

- [ ] **Step 1: Write failing tests:**
  - `test_candidates_fill_the_budget_releases_then_charts_then_catalog`;
  - `test_report_counts_candidates_by_reason_and_rejections`;
  - `test_old_tracks_get_their_artist_backfilled_on_the_next_crawl`;
  - `test_an_itunes_error_in_artist_planning_keeps_the_chart_candidates` (review focus 5);
  - `test_dry_run_plans_but_writes_no_tracks`.

  Keep every existing crawl test passing, adapting only the fakes.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_worker_crawl.py -q` → FAIL.
- [ ] **Step 3: Implement** the wiring and `summarise` fields.
- [ ] **Step 4: Verify.** `uv run pytest -q` (full suite) → PASS; ruff clean.
- [ ] **Step 5: Commit:** `feat(8b): crawl plans new releases, charts and back catalog under one budget`.

### Task 8: Eviction

**Files:**
- Create: `backend/app/worker/evict.py`
- Modify: `backend/app/worker/crawl.py`, `backend/app/worker/__main__.py` (new subcommand `evict --dry-run`)
- Test: `backend/tests/test_worker_evict.py`, `backend/tests/test_worker_crawl.py`

**Interfaces (produces):**
- `@dataclass(frozen=True) class EvictSettings` holds the cap, the fractions and the protection windows. `EvictSettings.from_settings(settings)`.
- `@dataclass class EvictionReport`: `catalog_before: int`, `evicted: int`, `target: int`, `short_by: int`, `sample: list[str]` (first 10 "artist - title", for dry runs).
- `evict(sessions: sessionmaker[Session], *, now: datetime, cfg: EvictSettings, feature_version: int = FEATURE_VERSION, dry_run: bool = False) -> EvictionReport`.
- `CrawlReport.evicted: int`.

**Rules:**
- `n = count of tracks with features at feature_version`. If `n <= start_fraction × cap`, nothing happens.
- Otherwise evict `n − floor(target_fraction × cap)` tracks, ordered by `COALESCE(last_used_at, created_at), id`, **excluding** protected ones:
  - `last_charted_at >= now − 14 d`;
  - `release_date >= (now − 90 d).date()`;
  - `source = 'on_demand' AND created_at >= now − 30 d`;
  - `artist_rank <= 10 AND` the artist in `ranked_for_artist_id` is `famous`.
- Deletes run in batches of 1,000, one transaction each. Every evicted id is upserted into `evicted_tracks`.
- If too few unprotected tracks exist: evict them all, set `short_by`, and log `eviction_short` (review focus 4).
- The crawl calls `evict` after `apply_ranks` (not on dry runs). The stats refresh still runs after it.

- [ ] **Step 1: Write failing tests** (fill a small catalog with `cap=10` in `EvictSettings`):
  - `test_nothing_is_evicted_below_95_percent`;
  - `test_eviction_trims_to_90_percent_least_recently_used_first`;
  - `test_each_protection_rule_keeps_its_songs` (parametrised over the 4 rules);
  - `test_a_famous_artists_top_10_survive_even_if_oldest_and_never_used`;
  - `test_a_non_famous_artists_top_10_can_be_evicted`;
  - `test_evicted_songs_are_recorded_and_their_features_deleted`;
  - `test_a_mostly_protected_catalog_evicts_what_it_can` (review focus 4);
  - `test_dry_run_reports_without_deleting`;
  - `test_cli_has_an_evict_command`;
  - a crawl-level `test_a_crawl_over_the_cap_evicts_then_refreshes_stats`.
- [ ] **Step 2: Run them.** `uv run pytest tests/test_worker_evict.py tests/test_worker_crawl.py -q` → FAIL.
- [ ] **Step 3: Implement** `evict.py`, the crawl call and the CLI (`python -m app.worker evict --dry-run` prints the `EvictionReport` as JSON).
- [ ] **Step 4: Verify.** `uv run pytest -q` → PASS.
- [ ] **Step 5: Mutation-check:**
  - drop the famous-top-10 clause → its test fails;
  - order by `created_at` only → the LRU test fails;
  - restore both.
- [ ] **Step 6: Commit:** `feat(8b): least-recently-used eviction above 95% of the catalog cap`.

### Task 9: Stronger stats staleness and database-size monitoring

**Files:**
- Modify: `backend/app/similarity/stats.py` (`stats_are_stale`), `backend/app/worker/crawl.py`, `backend/app/worker/__main__.py` (`summarise`, `write_github_summary`)
- Test: `backend/tests/test_similarity_store.py`, `backend/tests/test_worker_crawl.py`

**Interfaces (produces):**
- `stats_are_stale` is also true when `max(track_features.created_at) > min(feature_stats.computed_at)` at that version.
- `database_size_bytes(session: Session) -> int` (`pg_database_size(current_database())`) in `app/worker/crawl.py`.
- `CrawlReport` gains `catalog_tracks: int`, `db_bytes: int` and `db_size_warning: bool` (`db_bytes > 0.9 × db_size_budget_mb × 1024²`).

- [ ] **Step 1: Write failing tests:**
  - `test_a_swap_at_the_same_count_makes_the_stats_stale`: delete 1 track, add 1, then set its `track_features.created_at` to `computed_at + 1 s` → stale;
  - `test_crawl_reports_catalog_size_and_database_bytes`;
  - `test_summary_warns_when_the_database_nears_its_budget` (`db_size_budget_mb` tiny → the GitHub summary contains "Database size").
- [ ] **Step 2: Run them.** `uv run pytest tests/test_similarity_store.py tests/test_worker_crawl.py -q` → FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Verify.** The same command → PASS.
- [ ] **Step 5: Commit:** `feat(8b): stats stale after a same-size swap; crawl reports database size`.

### Task 10: Live verification on the dev DB

There are no new code files here. Results go into the task note (Task 11).

- [ ] **Step 1:** `docker compose up -d --wait db`, then `cd backend && uv run alembic upgrade head`. Check free RAM first: the PC is shared with gaming. Ask the user before a run longer than a few minutes.
- [ ] **Step 2:** `uv run python -m app.worker crawl --limit 30 --dry-run`. Record:
  - `candidates_by_reason`, `rejected`, `new_artists`, `plan_api_calls` (≤ 60);
  - that the 308 old tracks got an artist id: `SELECT count(*) FROM tracks WHERE itunes_artist_id IS NULL` → 0.
- [ ] **Step 3:** `uv run python -m app.worker crawl --limit 30`. Record the added count, the reasons, `db_bytes`, and five sample titles per reason. Check by eye that none is a remix, live or DJ-mix track.
- [ ] **Step 4:** `MUSICREC_CATALOG_CAP=250 uv run python -m app.worker evict --dry-run`. Check that the sample shows the oldest unused, unprotected songs, and that no famous artist's rank ≤ 10 song is in it.
- [ ] **Step 5:** `uv run pytest -m slow -q` → the live tests pass. Record any that hit the network flakily.

### Task 11: Documentation and the task note

**Files:**
- Create: `obsidian-vault/tasks/Task 08b - Catalog growth and retention.md` (from `templates/Task Template.md`); concept notes `obsidian-vault/concepts/04 Backend/Incremental Crawling.md` and `obsidian-vault/concepts/05 Databases/Eviction Policies (LRU).md` (from the Concept Template)
- Modify:
  - `obsidian-vault/STATUS.md`: task row 8b, current task, decisions, how-to-run (`evict --dry-run`);
  - `obsidian-vault/Task Log.md`: row and lessons;
  - `obsidian-vault/Concept Map.md`: index rows, diagram nodes, counts;
  - `obsidian-vault/MENTOR.md`;
  - `CLAUDE.md`: layout for `app/worker/{planner,originals,artists,evict}.py` and `app/itunes/famous_artists.py`; hard rule "catalog size changes only via crawl/evict";
  - `README.md`: the commands;
  - the spec's status line.

- [ ] **Step 1:** Write the task note.
  - Goal, what was built (a diagram of the crawl order), concepts, decisions with alternatives (everything the user decided on 2026-12-15, from the spec), errors (symptom → cause → fix → lesson), verification (Task 10 numbers).
  - Hand-offs: Task 9 (`last_used_at` batching, `artists` rows for on-demand adds, per-artist usage for fame option C).
- [ ] **Step 2:** Write the two concept notes in depth (intuition, mechanism with numbers from Task 10, in this project, pitfalls, exercise, connects to), and update the hubs listed above.
- [ ] **Step 3:** Verify:
  - `uv run pytest -q` → PASS;
  - ruff clean;
  - `alembic check` clean;
  - `git ls-files --eol` shows no CRLF in the changed files.
- [ ] **Step 4: Commit:** `docs(8b): task note, concepts and hubs for catalog growth and retention`.
