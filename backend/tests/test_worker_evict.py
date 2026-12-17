"""Eviction (Task 8b): least recently used above 95% of the cap, protected songs kept."""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.db.models import Artist, EvictedTrack, Track, TrackFeatures, TrackMap
from app.similarity.stats import recompute_stats, stats_are_stale
from app.worker.__main__ import build_parser, evict_now, map_now
from app.worker.crawl import advisory_lock
from app.worker.evict import EvictSettings, evict
from tests.ingest_fakes import itrack

NOW = datetime(2026, 12, 15, 12, tzinfo=UTC)
CAP10 = EvictSettings(catalog_cap=10)  # starts above 9.5 songs, trims to 9
FAMOUS, OTHER = 886834, 262836961


def song(
    ingestor, sessions, n: int, *, age_days: float = 5, used_days: float | None = None, **columns
) -> None:
    """Store song n (900_000 + n) with features, added `age_days` ago."""
    ingestor.ingest_track(itrack(n), source=columns.pop("source", "worker"))
    with sessions.begin() as s:
        track = s.scalar(select(Track).where(Track.itunes_track_id == 900_000 + n))
        track.created_at = NOW - timedelta(days=age_days)
        track.last_used_at = None if used_days is None else NOW - timedelta(days=used_days)
        for name, value in columns.items():
            setattr(track, name, value)


def fill(ingestor, sessions, count: int, start: int = 1) -> None:
    for n in range(start, start + count):
        song(ingestor, sessions, n)


def stored(sessions) -> set[int]:
    with sessions() as s:
        return {i - 900_000 for i in s.scalars(select(Track.itunes_track_id))}


def artists(sessions) -> None:
    with sessions.begin() as s:
        s.add(Artist(itunes_artist_id=FAMOUS, name="Ozzy Osbourne", famous=True))
        s.add(Artist(itunes_artist_id=OTHER, name="Adele", famous=False))


def run(sessions, cfg=CAP10, **kw):
    return evict(sessions, now=NOW, cfg=cfg, **kw)


def test_nothing_is_evicted_below_95_percent(db_session_factory, ingestor):
    fill(ingestor, db_session_factory, 9)

    report = run(db_session_factory)

    assert (report.catalog_before, report.evicted) == (9, 0)
    assert len(stored(db_session_factory)) == 9


def test_eviction_trims_to_90_percent_least_recently_used_first(db_session_factory, ingestor):
    song(ingestor, db_session_factory, 1, age_days=100, used_days=1)  # oldest, but used yesterday
    song(ingestor, db_session_factory, 2, age_days=50)
    song(ingestor, db_session_factory, 3, age_days=40)
    fill(ingestor, db_session_factory, 8, start=4)  # 11 songs: 2 over the target of 9

    report = run(db_session_factory)

    assert (report.catalog_before, report.target, report.evicted, report.short_by) == (11, 9, 2, 0)
    assert stored(db_session_factory) == {1} | set(range(4, 12))


PROTECTIONS = {
    "charted in the last 14 days": dict(age_days=100, last_charted_at=NOW - timedelta(days=13)),
    "released in the last 90 days": dict(
        age_days=100, release_date=(NOW - timedelta(days=89)).date()
    ),
    "added by a user in the last 30 days": dict(age_days=29, source="on_demand"),
    "a famous artist's top 10": dict(age_days=100, artist_rank=10, ranked_for_artist_id=FAMOUS),
}
EXPIRED = {
    "charted in the last 14 days": dict(age_days=100, last_charted_at=NOW - timedelta(days=15)),
    "released in the last 90 days": dict(
        age_days=100, release_date=(NOW - timedelta(days=91)).date()
    ),
    "added by a user in the last 30 days": dict(age_days=31, source="on_demand"),
    "a famous artist's top 10": dict(age_days=100, artist_rank=11, ranked_for_artist_id=FAMOUS),
}


@pytest.mark.parametrize("rule", list(PROTECTIONS))
def test_each_protection_rule_keeps_its_songs(db_session_factory, ingestor, rule):
    artists(db_session_factory)
    song(ingestor, db_session_factory, 1, **PROTECTIONS[rule])  # first in line otherwise
    song(ingestor, db_session_factory, 2, **EXPIRED[rule])  # just outside the rule
    song(ingestor, db_session_factory, 3, age_days=20)
    fill(ingestor, db_session_factory, 8, start=4)

    run(db_session_factory)

    assert stored(db_session_factory) == {1} | set(range(4, 12))  # 2 and 3 went


def test_a_famous_artists_top_10_survive_even_if_oldest_and_never_used(
    db_session_factory, ingestor
):
    artists(db_session_factory)
    for n in range(1, 11):  # the catalog's first ten songs: the quiet-site case
        song(
            ingestor,
            db_session_factory,
            n,
            age_days=400,
            artist_rank=n,
            ranked_for_artist_id=FAMOUS,
        )
    fill(ingestor, db_session_factory, 2, start=11)

    report = run(db_session_factory)

    assert report.evicted == 2
    assert stored(db_session_factory) == set(range(1, 11))


def test_a_non_famous_artists_top_10_can_be_evicted(db_session_factory, ingestor):
    artists(db_session_factory)
    song(ingestor, db_session_factory, 1, age_days=100, artist_rank=1, ranked_for_artist_id=OTHER)
    fill(ingestor, db_session_factory, 9, start=2)

    run(db_session_factory)

    assert 1 not in stored(db_session_factory)


def test_evicted_songs_are_recorded_and_their_features_deleted(db_session_factory, ingestor):
    song(ingestor, db_session_factory, 1, age_days=100)
    fill(ingestor, db_session_factory, 9, start=2)

    run(db_session_factory)

    with db_session_factory() as s:
        assert s.get(EvictedTrack, 900_001).evicted_at == NOW
        assert s.scalar(select(func.count()).select_from(TrackFeatures)) == 9


def test_a_song_evicted_twice_keeps_one_record_with_the_latest_time(db_session_factory, ingestor):
    with db_session_factory.begin() as s:
        s.add(EvictedTrack(itunes_track_id=900_001, evicted_at=NOW - timedelta(days=300)))
    song(ingestor, db_session_factory, 1, age_days=100)  # came back via a chart, unused again
    fill(ingestor, db_session_factory, 9, start=2)

    run(db_session_factory)

    with db_session_factory() as s:
        assert s.get(EvictedTrack, 900_001).evicted_at == NOW


def test_a_mostly_protected_catalog_evicts_what_it_can(db_session_factory, ingestor):
    for n in range(1, 11):
        song(ingestor, db_session_factory, n, last_charted_at=NOW - timedelta(days=1))
    song(ingestor, db_session_factory, 11)  # the only unprotected song

    report = run(db_session_factory)

    assert (report.evicted, report.short_by) == (1, 1)
    assert stored(db_session_factory) == set(range(1, 11))


def test_dry_run_reports_without_deleting(db_session_factory, ingestor):
    song(ingestor, db_session_factory, 1, age_days=100)
    fill(ingestor, db_session_factory, 9, start=2)

    report = run(db_session_factory, dry_run=True)

    assert report.evicted == 1 and report.sample == ["Artist - Song 1"]
    assert len(stored(db_session_factory)) == 10
    with db_session_factory() as s:
        assert s.scalar(select(func.count()).select_from(EvictedTrack)) == 0


def test_songs_at_an_old_feature_version_are_not_counted_or_evicted(db_session_factory, ingestor):
    fill(ingestor, db_session_factory, 10)

    report = run(db_session_factory, feature_version=999)  # as if FEATURE_VERSION were bumped

    assert (report.catalog_before, report.evicted) == (0, 0)


def test_cli_has_an_evict_command():
    args = build_parser().parse_args(["evict", "--dry-run"])
    assert args.command == "evict" and args.dry_run is True


def test_the_evict_command_refreshes_stale_stats(db_session_factory, ingestor):
    fill(ingestor, db_session_factory, 10)
    recompute_stats(db_session_factory)

    result = evict_now(db_session_factory, now=NOW, cfg=CAP10, dry_run=False)

    assert (result["evicted"], result["stats_tracks"]) == (1, 9)
    with db_session_factory() as s:
        assert not stats_are_stale(s)


def test_an_evict_dry_run_leaves_the_stats_alone(db_session_factory, ingestor):
    fill(ingestor, db_session_factory, 10)
    recompute_stats(db_session_factory)
    song(ingestor, db_session_factory, 11)  # the stats are now stale

    result = evict_now(db_session_factory, now=NOW, cfg=CAP10, dry_run=True)

    assert (result["evicted"], result["stats_tracks"], result["dry_run"]) == (2, 0, True)
    with db_session_factory() as s:
        assert stats_are_stale(s)  # a dry run writes nothing, stats included


def test_evict_settings_default_matches_settings():
    # EvictSettings is also built without Settings (tests, scripts); both defaults must agree.
    from app.core.config import Settings

    assert EvictSettings().catalog_cap == Settings(_env_file=None).catalog_cap == 80_000


# ------------------------------------------------------------------ song map (Task 10)


CAP12 = EvictSettings(catalog_cap=12)  # 12 songs: above 11.4, trims to 10


def test_evict_now_refreshes_the_map(db_session_factory, ingestor):
    fill(ingestor, db_session_factory, 12)
    recompute_stats(db_session_factory)

    result = evict_now(db_session_factory, now=NOW, cfg=CAP12, dry_run=False)

    assert result["map_tracks"] == 12 - result["evicted"] >= 10
    with db_session_factory() as s:
        assert s.scalar(select(func.count()).select_from(TrackMap)) == result["map_tracks"]


def test_evict_dry_run_leaves_the_map_alone(db_session_factory, ingestor):
    fill(ingestor, db_session_factory, 12)
    recompute_stats(db_session_factory)

    result = evict_now(db_session_factory, now=NOW, cfg=CAP12, dry_run=True)

    assert result["map_tracks"] == 0
    with db_session_factory() as s:
        assert s.scalar(select(func.count()).select_from(TrackMap)) == 0


def test_evict_survives_map_failure(db_session_factory, ingestor, monkeypatch, caplog):
    fill(ingestor, db_session_factory, 12)
    recompute_stats(db_session_factory)

    def out_of_memory(*args, **kwargs):
        raise MemoryError

    monkeypatch.setattr("app.similarity.map_store.recompute_map", out_of_memory)
    result = evict_now(db_session_factory, now=NOW, cfg=CAP12, dry_run=False)

    assert result["evicted"] > 0 and result["map_tracks"] == 0
    assert "map_refresh_failed" in caplog.text


def test_map_command_lays_out_the_catalog(db_session_factory, ingestor):
    args = build_parser().parse_args(["map"])
    assert args.command == "map"
    fill(ingestor, db_session_factory, 11)
    recompute_stats(db_session_factory)

    assert map_now(db_session_factory) == {"map_tracks": 11}


def test_map_command_skips_while_a_crawl_holds_the_lock(db_engine, db_session_factory, ingestor):
    """Review minor 2: two recomputes at once raced (duplicate key / foreign key errors)."""
    fill(ingestor, db_session_factory, 11)
    recompute_stats(db_session_factory)

    with advisory_lock(db_engine):  # a crawl or eviction is running elsewhere
        assert map_now(db_session_factory, engine=db_engine) == {"locked_out": True}
    with db_session_factory() as s:
        assert s.scalar(select(func.count()).select_from(TrackMap)) == 0

    assert map_now(db_session_factory, engine=db_engine) == {"map_tracks": 11}
