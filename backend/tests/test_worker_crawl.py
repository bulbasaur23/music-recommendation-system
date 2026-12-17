"""Worker: candidate selection, failure backoff, stale runs, the advisory lock, the
crawl end to end (fakes for iTunes + analysis, real test DB) and parallel batches."""

import os
import tempfile
import threading
import time
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from sqlalchemy import delete, func, select, text

from app.db.models import Artist, FailedIngest, FeatureStats, IngestRun, Track
from app.ingest.pipeline import Ingestor, Outcome, serialized
from app.itunes.client import ItunesError, ItunesUnavailableError
from app.itunes.models import ItunesAlbum
from app.worker.__main__ import build_parser, select_genres, summarise, write_github_summary
from app.worker.crawl import (
    CrawlReport,
    advisory_lock,
    close_stale_runs,
    crawl,
    excluded_ids,
    round_robin,
)
from app.worker.evict import EvictSettings
from app.worker.planner import PlanSettings
from tests.ingest_fakes import FakeAnalyzer, FakeItunes, fake_features, itrack

# ------------------------------------------------------------- selection


def test_round_robin_takes_rank_one_of_every_chart_first():
    charts = [[1, 2, 3], [10, 20], [100, 200, 300, 400]]
    assert round_robin(charts, limit=5, exclude=set()) == [1, 10, 100, 2, 20]


def test_round_robin_skips_excluded_and_duplicates_and_stops_when_charts_run_out():
    charts = [[1, 2, 3], [2, 4], [1, 5]]  # 1 and 2 appear in two charts
    assert round_robin(charts, limit=99, exclude={3}) == [1, 2, 4, 5]


# -------------------------------------------------------- failure backoff


def backoff_days(session, itunes_track_id: int) -> float:
    row = session.get(FailedIngest, itunes_track_id)
    return (row.next_retry_at - row.last_failed_at).total_seconds() / 86_400


def test_each_failure_doubles_the_wait(db_session_factory, ingestor):
    for _ in range(3):
        ingestor.record_failure(42, "AudioTooShortError: 1.2 s")
        with db_session_factory() as s:
            row = s.get(FailedIngest, 42)
            assert backoff_days(s, 42) == pytest.approx(2 ** (row.attempts - 1))
    with db_session_factory() as s:
        assert s.get(FailedIngest, 42).attempts == 3  # 1, 2, 4 days


def test_backoff_is_capped(db_session_factory, itunes, analyzer):
    ingestor = Ingestor(db_session_factory, itunes, analyzer, failure_backoff_max=timedelta(days=3))
    for _ in range(4):  # would be 1, 2, 4, 8 days
        ingestor.record_failure(42, "x")
    with db_session_factory() as s:
        assert backoff_days(s, 42) == pytest.approx(3)


def test_a_failed_ingest_is_remembered_and_a_later_success_clears_it(
    db_session_factory, itunes, ingestor
):
    itunes.fail["1.m4a"] = ItunesError("HTTP 404")
    assert ingestor.ingest_track(itrack(1)).outcome is Outcome.FAILED
    with db_session_factory() as s:
        assert "HTTP 404" in s.get(FailedIngest, 900_001).last_error

    del itunes.fail["1.m4a"]
    assert ingestor.ingest_track(itrack(1)).outcome is Outcome.ADDED
    with db_session_factory() as s:
        assert s.get(FailedIngest, 900_001) is None


def test_excluded_ids_are_stored_tracks_and_tracks_still_backing_off(db_session_factory, ingestor):
    ingestor.ingest_track(itrack(1))  # stored -> excluded
    ingestor.record_failure(900_002, "x")  # backing off -> excluded
    ingestor.record_failure(900_003, "x")  # backoff expired -> eligible again
    with db_session_factory.begin() as s:
        s.execute(
            text(
                "UPDATE failed_ingests SET next_retry_at = now() - interval '1 hour' WHERE "
                "itunes_track_id = 900003"
            )
        )

    assert excluded_ids(db_session_factory, [900_001, 900_002, 900_003, 900_004], 1) == {
        900_001,
        900_002,
    }


# ------------------------------------------------- outages vs bad tracks


def test_an_unreachable_itunes_is_not_held_against_the_track(db_session_factory, itunes, ingestor):
    itunes.fail["1.m4a"] = ItunesUnavailableError("download failed after 4 attempts: DNS")
    result = ingestor.ingest_track(itrack(1))

    assert result.outcome is Outcome.FAILED and result.unavailable
    with db_session_factory() as s:
        assert s.get(FailedIngest, 900_001) is None  # no backoff: retried next run


def test_an_outage_trips_the_breaker_and_fails_the_run(db_session_factory, itunes, ingestor):
    for n in range(3, 40):  # tracks 1-2 work, then the network goes away
        itunes.fail[f"{n}.m4a"] = ItunesUnavailableError("DNS")

    with pytest.raises(ItunesUnavailableError, match="5 tracks in a row"):
        ingestor.ingest_many([itrack(i) for i in range(1, 40)])

    assert len(itunes.downloads) == 2 + 5  # stopped right after the 5th outage failure
    with db_session_factory() as s:
        run = s.scalars(select(IngestRun)).one()
        assert run.status == "failed" and "in a row" in run.error
        assert (run.tracks_added, run.tracks_failed) == (2, 5)


def test_scattered_network_failures_do_not_trip_the_breaker(itunes, ingestor):
    for n in (2, 3, 4, 5, 7, 8, 9, 10):  # 4 in a row, a success, 4 in a row
        itunes.fail[f"{n}.m4a"] = ItunesUnavailableError("reset")

    summary = ingestor.ingest_many([itrack(i) for i in range(1, 12)])

    assert (summary.added, summary.failed) == (3, 8)


# ----------------------------------------------------------- stale runs


def test_stale_running_runs_are_closed_but_fresh_ones_are_left(db_session_factory):
    with db_session_factory.begin() as s:
        s.add_all(
            [
                IngestRun(trigger="cron"),  # just started: alive
                IngestRun(trigger="cron", started_at=func.now() - timedelta(hours=3)),
                IngestRun(
                    trigger="cron", status="succeeded", started_at=func.now() - timedelta(hours=9)
                ),
            ]
        )

    assert close_stale_runs(db_session_factory, timedelta(hours=2)) == 1
    with db_session_factory() as s:
        statuses = sorted(s.scalars(select(IngestRun.status)))
        assert statuses == ["failed", "running", "succeeded"]
        failed = s.scalars(select(IngestRun).where(IngestRun.status == "failed")).one()
        assert failed.error.startswith("stale:") and failed.finished_at is not None


# ---------------------------------------------------------- advisory lock


def test_only_one_holder_of_the_crawl_lock(db_engine):
    with advisory_lock(db_engine) as first:
        assert first is True
        with advisory_lock(db_engine) as second:  # another connection = another crawl
            assert second is False
    with advisory_lock(db_engine) as again:  # released on exit
        assert again is True


# --------------------------------------------------------- crawl (fakes)


class FakeCharts(FakeItunes):
    """Charts per genre id, plus lookup over a catalog of ItunesTracks."""

    def __init__(self, charts: dict[int, list[int]], catalog: dict[int, object]) -> None:
        super().__init__(catalog)
        self.charts = charts
        self.chart_calls: list[int] = []
        self.store_calls: list[tuple[str | None, int]] = []

    def top_song_ids(
        self, genre_id: int, limit: int = 100, country: str | None = None
    ) -> list[int]:
        self.chart_calls.append(genre_id)
        self.store_calls.append((country, genre_id))
        chart = self.charts.get((country, genre_id), self.charts.get(genre_id))
        if chart is None:
            raise ItunesError("HTTP 500")
        return chart[:limit]

    def lookup(self, track_ids):
        return [self.catalog[i] for i in track_ids if i in self.catalog]


GENRES = {14: "Pop", 21: "Rock", 99: "Broken"}


@pytest.fixture
def charts_itunes() -> FakeCharts:
    pop = [900_001, 900_002, 900_003]
    rock = [900_011, 900_012]
    catalog = {i: itrack(i - 900_000) for i in pop + rock if i != 900_012}  # 12: no preview
    return FakeCharts({14: pop, 21: rock}, catalog)


def run_crawl(db_engine, db_session_factory, itunes, analyzer=None, **kwargs) -> CrawlReport:
    ingestor = Ingestor(db_session_factory, itunes, analyzer or FakeAnalyzer())
    return crawl(
        engine=db_engine,
        sessions=db_session_factory,
        itunes=itunes,
        ingestor=ingestor,
        **(
            {
                "genres": GENRES,
                "limit": 4,
                "temp_dir": Path(tempfile.mkdtemp()),
                "famous": (),
                "cfg": PlanSettings(),
                "evict_cfg": EvictSettings(),
            }
            | kwargs
        ),
    )


def test_crawl_ingests_round_robin_candidates_and_survives_a_broken_chart(
    db_engine, db_session_factory, charts_itunes
):
    report = run_crawl(db_engine, db_session_factory, charts_itunes, trigger="cron")

    assert report.charts_read == 2  # the "Broken" chart failed, the crawl went on
    # 900_012 has no preview: found by the chart lookup, so it takes no candidate slot
    assert report.candidates == [900_001, 900_011, 900_002, 900_003]
    assert report.no_preview == 1
    assert (report.summary.added, report.summary.failed) == (4, 0)
    with db_session_factory() as s:
        assert s.scalar(select(func.count()).select_from(Track)) == 4
        assert s.get(FailedIngest, 900_012) is not None  # backs off like any failure
        assert s.get(IngestRun, report.summary.run_id).trigger == "cron"


def test_the_next_crawl_continues_where_the_last_one_stopped(
    db_engine, db_session_factory, charts_itunes
):
    run_crawl(db_engine, db_session_factory, charts_itunes, limit=3)
    second = run_crawl(db_engine, db_session_factory, charts_itunes)

    # stored songs and the no-preview song (backing off) are not candidates again
    assert second.candidates == [900_003]
    assert second.summary.added == 1


def test_no_readable_chart_at_all_is_an_outage_not_an_empty_crawl(db_engine, db_session_factory):
    down = FakeCharts(charts={}, catalog={})  # every chart request fails

    with pytest.raises(ItunesError, match="none of the 3 genre charts"):
        run_crawl(db_engine, db_session_factory, down)


def test_crawl_deletes_audio_left_by_a_killed_crawl(
    db_engine, db_session_factory, charts_itunes, tmp_path
):
    orphan = tmp_path / "musicrec-killed.m4a"
    orphan.write_bytes(b"audio")
    os.utime(orphan, (0, 0))  # ancient

    report = run_crawl(db_engine, db_session_factory, charts_itunes, temp_dir=tmp_path)

    assert report.orphaned_previews_deleted == 1 and not orphan.exists()


def test_dry_run_reads_charts_but_ingests_nothing(db_engine, db_session_factory, charts_itunes):
    report = run_crawl(db_engine, db_session_factory, charts_itunes, dry_run=True)

    assert len(report.candidates) == 4
    assert report.summary is None
    assert charts_itunes.downloads == []


def test_a_crawl_that_adds_songs_recomputes_the_feature_stats(
    db_engine, db_session_factory, charts_itunes
):
    report = run_crawl(db_engine, db_session_factory, charts_itunes)

    assert report.stats_tracks == 4  # the 4 songs it added
    with db_session_factory() as s:
        rows = s.scalars(select(FeatureStats)).all()
        assert len(rows) == 6 and {r.n_tracks for r in rows} == {4}


def test_a_crawl_that_adds_nothing_leaves_the_stats_alone(
    db_engine, db_session_factory, charts_itunes
):
    report = run_crawl(db_engine, db_session_factory, charts_itunes, dry_run=True)

    assert report.stats_tracks == 0
    with db_session_factory() as s:
        assert s.scalar(select(func.count()).select_from(FeatureStats)) == 0


def test_a_crawl_that_crashes_after_storing_songs_still_refreshes_the_stats(
    db_engine, db_session_factory, charts_itunes
):
    # 900_001 and 900_011 are stored, then a bug (not an expected failure) aborts the run
    charts_itunes.fail["2.m4a"] = RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):
        run_crawl(db_engine, db_session_factory, charts_itunes)

    with db_session_factory() as s:
        rows = s.scalars(select(FeatureStats)).all()
        assert len(rows) == 6 and {r.n_tracks for r in rows} == {2}


def test_a_failing_stats_refresh_never_hides_the_crawls_own_error(
    db_engine, db_session_factory, charts_itunes, monkeypatch
):
    def refresh_also_fails(*args, **kwargs):
        raise ConnectionError("database went away")

    monkeypatch.setattr("app.worker.crawl.refresh_stats_if_stale", refresh_also_fails)
    charts_itunes.fail["2.m4a"] = RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):  # the real cause, not the refresh error
        run_crawl(db_engine, db_session_factory, charts_itunes)


def test_a_crawl_with_nothing_new_repairs_stale_stats_and_leaves_fresh_ones(
    db_engine, db_session_factory, charts_itunes
):
    run_crawl(db_engine, db_session_factory, charts_itunes, limit=10)  # takes every candidate
    with db_session_factory() as s:  # as if a killed crawl had stored songs but no stats
        s.execute(delete(FeatureStats))
        s.commit()

    repaired = run_crawl(db_engine, db_session_factory, charts_itunes)
    fresh = run_crawl(db_engine, db_session_factory, charts_itunes)

    assert repaired.candidates == [] and repaired.stats_tracks == 4
    assert fresh.stats_tracks == 0  # already up to date: not recomputed


def test_a_second_crawl_is_locked_out(db_engine, db_session_factory, charts_itunes):
    with advisory_lock(db_engine):  # a crawl is already running elsewhere
        report = run_crawl(db_engine, db_session_factory, charts_itunes)

    assert report.locked_out is True
    assert charts_itunes.chart_calls == []  # didn't even read the charts


# ------------------------------------------------------ parallel batches


class SlowItunes(FakeItunes):
    """Downloads take 0.2 s and record how many overlap."""

    def __init__(self) -> None:
        super().__init__()
        self.active = 0
        self.max_active = 0
        self._lock = threading.Lock()

    @contextmanager
    def download_preview(self, url):
        with self._lock:
            self.active += 1
            self.max_active = max(self.max_active, self.active)
        try:
            time.sleep(0.2)
            with super().download_preview(url) as path:
                yield path
        finally:
            with self._lock:
                self.active -= 1


def test_parallel_batch_overlaps_downloads_but_analyses_one_at_a_time(committing_sessions):
    itunes = SlowItunes()
    itunes.fail["3.m4a"] = ItunesError("HTTP 404")
    running = {"now": 0, "max": 0}

    def analyze(path: Path):
        running["now"] += 1
        running["max"] = max(running["max"], running["now"])
        time.sleep(0.02)
        running["now"] -= 1
        return fake_features(seed=int(path.stem))

    ingestor = Ingestor(committing_sessions, itunes, serialized(analyze))
    start = time.perf_counter()
    summary = ingestor.ingest_many([itrack(i) for i in range(1, 9)], workers=4)
    elapsed = time.perf_counter() - start

    assert (summary.added, summary.failed) == (7, 1)
    assert itunes.max_active == 4  # downloads overlapped
    assert running["max"] == 1  # analysis never did
    assert elapsed < 8 * 0.2  # faster than one at a time
    with committing_sessions() as s:
        run = s.get(IngestRun, summary.run_id)
        assert (run.status, run.tracks_added, run.tracks_failed) == ("succeeded", 7, 1)


def test_unexpected_error_in_a_worker_thread_aborts_the_parallel_run(committing_sessions):
    analyzer = FakeAnalyzer()
    analyzer.results["2.m4a"] = RuntimeError("bug")
    ingestor = Ingestor(committing_sessions, FakeItunes(), analyzer)

    with pytest.raises(RuntimeError, match="bug"):
        ingestor.ingest_many([itrack(i) for i in range(1, 30)], workers=2)

    with committing_sessions() as s:
        run = s.scalars(select(IngestRun)).one()
        assert run.status == "failed" and run.error == "RuntimeError: bug"
        # pending tracks were cancelled: far fewer than 29 were ingested
        assert s.scalar(select(func.count()).select_from(Track)) < 29


# ------------------------------------------------------------------ CLI


def test_cli_parses_crawl_options():
    args = build_parser().parse_args(
        ["crawl", "--limit", "300", "--workers", "4", "--genres", "Rock", "Metal", "--dry-run"]
    )
    assert (args.limit, args.workers, args.genres, args.dry_run) == (
        300,
        4,
        ["Rock", "Metal"],
        True,
    )
    assert select_genres(["rock", "METAL"]) == {21: "Rock", 1153: "Metal"}
    with pytest.raises(SystemExit):
        select_genres(["K-Pop"])  # not an English-language chart genre
    with pytest.raises(SystemExit, match="unknown genre"):
        select_genres(["Polka"])


def test_cli_has_a_stats_command():
    assert build_parser().parse_args(["stats"]).command == "stats"


def test_summary_counts_error_kinds_and_is_written_for_github(tmp_path, monkeypatch):
    from app.ingest.pipeline import IngestResult, RunSummary

    run = RunSummary(run_id=7)
    run.record(IngestResult(1, Outcome.ADDED, track_id=1, seconds=2.0))
    run.record(IngestResult(2, Outcome.FAILED, error="AudioDecodeError: bad", seconds=1.0))
    run.record(IngestResult(3, Outcome.FAILED, error="AudioDecodeError: worse", seconds=1.0))
    result = summarise(CrawlReport(charts_read=18, candidates=[1, 2, 3], summary=run))

    assert result["errors"] == {"AudioDecodeError": 2}
    assert result["mean_seconds_per_track"] == pytest.approx(1.33)

    target = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(target))
    write_github_summary(result)
    assert "| added | 1 |" in target.read_text(encoding="utf-8")


def test_charts_are_read_from_every_store_and_merged(db_engine, db_session_factory):
    us_pop, gb_pop = [900_001, 900_002], [900_002, 900_003]  # 900_002 charts in both
    itunes = FakeCharts(
        {("US", 14): us_pop, ("GB", 14): gb_pop},
        {i: itrack(i - 900_000) for i in (900_001, 900_002, 900_003)},
    )
    report = run_crawl(
        db_engine,
        db_session_factory,
        itunes,
        genres={14: "Pop"},
        countries=("US", "GB"),
        dry_run=True,
        limit=10,
    )
    assert itunes.store_calls == [("US", 14), ("GB", 14)]
    assert report.charts_read == 2
    assert sorted(report.candidates) == [900_001, 900_002, 900_003]  # no duplicates


# ------------------------------------------- Task 8b: releases, charts, back catalog

ACT = 7001  # the chart act's iTunes artist id


def act(n: int, title: str, **kw):
    return itrack(n, title=title, artist="Chart Act", artist_id=ACT, **kw)


@pytest.fixture
def planning_itunes() -> FakeCharts:
    """A Pop chart of two songs by one act, which also has a new single and a back catalog."""
    today = date.today()
    chart = {i: act(i - 900_000, f"Song {i - 900_000}") for i in (900_001, 900_002)}
    itunes = FakeCharts({14: list(chart)}, chart)
    itunes.albums_by_artist[ACT] = [
        ItunesAlbum(
            collection_id=50,
            name="Fresh - Single",
            artist_id=ACT,
            artist="Chart Act",
            release_date=today - timedelta(days=5),
            track_count=1,
        )
    ]
    itunes.tracks_by_album = {50: [act(50, "Fresh", collection_id=50)]}
    itunes.top_by_artist[ACT] = [act(60, "Classic A"), chart[900_001], act(61, "Classic B")]
    return itunes


def test_candidates_fill_the_budget_releases_then_charts_then_catalog(
    db_engine, db_session_factory, planning_itunes
):
    report = run_crawl(db_engine, db_session_factory, planning_itunes, genres={14: "Pop"})

    # limit 4: the new single, both chart songs, then the back catalog's first missing song
    assert report.candidates == [900_050, 900_001, 900_002, 900_060]
    assert report.summary.added == 4
    with db_session_factory() as s:
        ranks = {t.title: t.artist_rank for t in s.scalars(select(Track))}
        artist = s.get(Artist, ACT)
    assert ranks == {"Fresh": None, "Song 1": 2, "Song 2": None, "Classic A": 1}
    assert artist.next_check_at > datetime.now(UTC)  # release check done
    assert artist.backfill_checked_at is None  # "Classic B" was cut: back catalog stays due


def test_report_counts_candidates_by_reason_and_rejections(
    db_engine, db_session_factory, planning_itunes
):
    planning_itunes.charts[14].append(900_003)
    planning_itunes.catalog[900_003] = act(3, "Song 1 (Live)")

    report = run_crawl(db_engine, db_session_factory, planning_itunes, genres={14: "Pop"})

    assert report.candidates_by_reason == {"release": 1, "chart": 2, "catalog": 1}
    assert report.rejected["marker"] == 1  # the live version
    assert report.rejected["over_limit"] == 1  # "Classic B"
    assert report.new_artists == 1
    assert report.plan_api_calls == 3  # albums, the single's tracklist, top songs
    result = summarise(report)
    assert result["candidates_by_reason"] == {"release": 1, "chart": 2, "catalog": 1}
    assert result["new_artists"] == 1


def test_old_tracks_get_their_artist_backfilled_on_the_next_crawl(
    db_engine, db_session_factory, planning_itunes
):
    with db_session_factory.begin() as s:  # stored before Task 8b: no artist id
        s.add(
            Track(
                itunes_track_id=900_009,
                title="Old",
                artist="Chart Act",
                preview_url="https://audio-ssl.itunes.apple.com/previews/9.m4a",
                source="worker",
            )
        )
    planning_itunes.catalog[900_009] = act(9, "Old")

    run_crawl(db_engine, db_session_factory, planning_itunes, genres={14: "Pop"}, dry_run=True)

    with db_session_factory() as s:
        assert (
            s.scalar(select(Track.itunes_artist_id).where(Track.itunes_track_id == 900_009)) == ACT
        )
        assert s.get(Artist, ACT) is not None


def test_an_itunes_error_in_artist_planning_keeps_the_chart_candidates(
    db_engine, db_session_factory, planning_itunes
):
    planning_itunes.artist_errors = ItunesError("HTTP 503 after 4 attempts")

    report = run_crawl(db_engine, db_session_factory, planning_itunes, genres={14: "Pop"})

    assert report.candidates == [900_001, 900_002]
    assert report.rejected["itunes_error"] == 2  # releases and back catalog both stopped
    with db_session_factory() as s:
        artist = s.get(Artist, ACT)
    assert artist.next_check_at <= datetime.now(UTC)  # still due: checked next crawl
    assert artist.backfill_checked_at is None


def test_dry_run_plans_but_writes_no_tracks(db_engine, db_session_factory, planning_itunes):
    planning_itunes.charts[14].append(900_004)  # no preview: would back off in a real run

    report = run_crawl(
        db_engine, db_session_factory, planning_itunes, genres={14: "Pop"}, dry_run=True
    )

    assert report.candidates == [900_050, 900_001, 900_002, 900_060]
    assert report.summary is None and planning_itunes.downloads == []
    with db_session_factory() as s:
        assert s.scalar(select(func.count()).select_from(Track)) == 0
        assert s.scalar(select(func.count()).select_from(FailedIngest)) == 0
        artist = s.get(Artist, ACT)
    assert artist.next_check_at <= datetime.now(UTC) and artist.backfill_checked_at is None


def test_stored_songs_still_on_a_chart_are_marked_charted(
    db_engine, db_session_factory, planning_itunes
):
    run_crawl(db_engine, db_session_factory, planning_itunes, genres={14: "Pop"})
    before = datetime.now(UTC)
    run_crawl(db_engine, db_session_factory, planning_itunes, genres={14: "Pop"}, dry_run=True)

    with db_session_factory() as s:
        charted = dict(s.execute(select(Track.title, Track.last_charted_at)).all())
    assert charted["Song 1"] >= before and charted["Song 2"] >= before
    assert charted["Fresh"] is None  # not on a chart


def test_a_crawl_over_the_cap_evicts_then_refreshes_stats(
    db_engine, db_session_factory, charts_itunes
):
    old = Ingestor(db_session_factory, charts_itunes, FakeAnalyzer())
    for n in (70, 71):  # two songs nobody has used for a year
        old.ingest_track(itrack(n))
    with db_session_factory.begin() as s:
        for t in s.scalars(select(Track)):
            t.created_at = datetime.now(UTC) - timedelta(days=365)

    # the crawl adds 4 chart songs: 6 > 95% of 5, so trim to 4
    report = run_crawl(
        db_engine, db_session_factory, charts_itunes, evict_cfg=EvictSettings(catalog_cap=5)
    )

    assert report.evicted == 2
    with db_session_factory() as s:
        titles = set(s.scalars(select(Track.title)))
        assert titles == {"Song 1", "Song 11", "Song 2", "Song 3"}  # new chart songs: protected
        assert all(s.scalars(select(Track.last_charted_at)))
    assert report.stats_tracks == 4


def test_crawl_reports_catalog_size_and_database_bytes(
    db_engine, db_session_factory, charts_itunes
):
    report = run_crawl(db_engine, db_session_factory, charts_itunes)

    assert report.catalog_tracks == 4
    assert report.db_bytes > 1_000_000  # an empty Postgres database is already ~7 MB
    assert report.db_size_warning is False  # far below the 500 MB budget
    result = summarise(report)
    assert result["catalog_tracks"] == 4 and result["db_mb"] > 1


def test_summary_warns_when_the_database_nears_its_budget(
    db_engine, db_session_factory, charts_itunes, tmp_path, monkeypatch
):
    report = run_crawl(
        db_engine,
        db_session_factory,
        charts_itunes,
        dry_run=True,
        evict_cfg=EvictSettings(db_size_budget_mb=1),
    )

    assert report.db_size_warning is True
    target = tmp_path / "summary.md"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(target))
    write_github_summary(summarise(report))
    assert "Database size" in target.read_text(encoding="utf-8")


def test_a_crawl_that_dies_during_ingest_leaves_release_artists_due(
    db_engine, db_session_factory, planning_itunes
):
    planning_itunes.fail["50.m4a"] = RuntimeError("killed mid-ingest")  # the new single

    with pytest.raises(RuntimeError, match="killed"):
        run_crawl(db_engine, db_session_factory, planning_itunes, genres={14: "Pop"})

    with db_session_factory() as s:
        artist = s.get(Artist, ACT)
    assert artist.next_check_at <= datetime.now(UTC)  # the next crawl plans the single again
    assert artist.newest_release_date is None


def test_a_lookup_error_while_backfilling_artists_does_not_stop_the_crawl(
    db_engine, db_session_factory, planning_itunes
):
    with db_session_factory.begin() as s:  # stored before Task 8b: no artist id
        s.add(
            Track(
                itunes_track_id=900_009,
                title="Old",
                artist="Chart Act",
                preview_url="https://audio-ssl.itunes.apple.com/previews/9.m4a",
                source="worker",
            )
        )
    real_lookup = planning_itunes.lookup

    def lookup(ids):
        ids = list(ids)
        if 900_009 in ids:
            raise ItunesError("HTTP 503 after 4 attempts")
        return real_lookup(ids)

    planning_itunes.lookup = lookup

    report = run_crawl(db_engine, db_session_factory, planning_itunes, genres={14: "Pop"})

    assert report.candidates == [900_050, 900_001, 900_002, 900_060]  # the crawl carried on
    with db_session_factory() as s:  # retried next crawl
        assert (
            s.scalar(select(Track.itunes_artist_id).where(Track.itunes_track_id == 900_009)) is None
        )


def test_only_artists_of_chart_songs_that_pass_the_filter_are_registered(
    db_engine, db_session_factory, planning_itunes
):
    for n, title, artist_id in ((3, "사랑", 7002), (4, "Hit (Club Remix)", 7003)):
        planning_itunes.charts[14].append(900_000 + n)
        planning_itunes.catalog[900_000 + n] = itrack(
            n, title=title, artist=f"Act {artist_id}", artist_id=artist_id
        )

    report = run_crawl(
        db_engine, db_session_factory, planning_itunes, genres={14: "Pop"}, dry_run=True
    )

    assert report.new_artists == 1  # Chart Act only
    with db_session_factory() as s:
        assert s.get(Artist, 7002) is None and s.get(Artist, 7003) is None


def test_a_charting_song_stored_under_another_release_id_is_marked_charted(
    db_engine, db_session_factory, planning_itunes
):
    # the album copy, stored earlier from the back catalog
    Ingestor(db_session_factory, planning_itunes, FakeAnalyzer()).ingest_track(act(101, "Song 1"))
    before = datetime.now(UTC)

    report = run_crawl(
        db_engine, db_session_factory, planning_itunes, genres={14: "Pop"}, dry_run=True
    )

    assert 900_001 not in report.candidates  # the chart's single is the same song
    with db_session_factory() as s:
        charted = s.scalar(select(Track.last_charted_at).where(Track.itunes_track_id == 900_101))
    assert charted is not None and charted >= before  # protected from eviction while charting


def big_single(itunes: FakeCharts, songs: int) -> None:
    """The act's new release has `songs` tracks: more than a small run can take."""
    itunes.tracks_by_album = {
        50: [act(50 + i, f"Fresh {i}", collection_id=50) for i in range(songs)]
    }


def test_chart_songs_keep_their_share_of_a_run_when_releases_overflow(
    db_engine, db_session_factory, planning_itunes
):
    big_single(planning_itunes, 6)

    report = run_crawl(
        db_engine,
        db_session_factory,
        planning_itunes,
        genres={14: "Pop"},
        cfg=PlanSettings(chart_share=0.5),
        dry_run=True,
    )

    # limit 4, half reserved for charts: 2 new releases, then both chart songs
    assert report.candidates_by_reason == {"release": 2, "chart": 2}
    with db_session_factory() as s:  # the cut releases wait for the next crawl
        assert s.get(Artist, ACT).next_check_at <= datetime.now(UTC)


def test_an_unused_chart_share_goes_back_to_new_releases(
    db_engine, db_session_factory, planning_itunes
):
    big_single(planning_itunes, 6)
    planning_itunes.charts[14] = [900_001]  # one chart song for a reserve of two

    report = run_crawl(
        db_engine,
        db_session_factory,
        planning_itunes,
        genres={14: "Pop"},
        cfg=PlanSettings(chart_share=0.5),
        dry_run=True,
    )

    assert report.candidates_by_reason == {"release": 3, "chart": 1}


def test_a_zero_chart_share_keeps_releases_first(db_engine, db_session_factory, planning_itunes):
    big_single(planning_itunes, 6)

    report = run_crawl(
        db_engine,
        db_session_factory,
        planning_itunes,
        genres={14: "Pop"},
        cfg=PlanSettings(chart_share=0.0),
        dry_run=True,
    )

    assert report.candidates_by_reason == {"release": 4}


# ------------------------------------------------------------------ song map (Task 10)


def _prefill(sessions, count: int) -> None:
    from tests.test_map_store import add_song

    with sessions() as s:
        for n in range(1, count + 1):
            add_song(s, n)
        s.commit()


def test_crawl_refreshes_the_map(db_engine, db_session_factory, charts_itunes):
    _prefill(db_session_factory, 8)

    report = run_crawl(db_engine, db_session_factory, charts_itunes)

    assert report.map_tracks == 12  # 8 already stored + the 4 it added
    assert summarise(report)["map_tracks"] == 12


def test_crawl_survives_map_failure(
    db_engine, db_session_factory, charts_itunes, monkeypatch, caplog
):
    _prefill(db_session_factory, 8)

    def out_of_memory(*args, **kwargs):
        raise MemoryError

    monkeypatch.setattr("app.similarity.map_store.recompute_map", out_of_memory)
    report = run_crawl(db_engine, db_session_factory, charts_itunes)

    assert report.stats_tracks == 12 and report.map_tracks == 0
    assert "map_refresh_failed" in caplog.text
