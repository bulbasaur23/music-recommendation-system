"""Ingestion pipeline logic against the real test database.

iTunes and the analyser are fakes here (no network, ffmpeg or model), so these
tests are about the pipeline's own guarantees: idempotency, atomicity,
versioning, failure isolation and the run log. The real download + analysis path
is covered end to end in test_ingest_e2e.py.
"""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np
import pytest
from sqlalchemy import func, select

from app.audio.analyze import GROUP_DIMS
from app.audio.errors import AudioTooShortError
from app.audio.features import FEATURE_VERSION, AudioFeatures
from app.db.models import IngestRun, Track, TrackFeatures
from app.ingest.pipeline import (
    FeatureValidationError,
    Ingestor,
    Outcome,
    validate_features,
)
from app.itunes.client import ItunesError
from app.itunes.models import ItunesTrack


def itrack(n: int, **overrides) -> ItunesTrack:
    fields = {
        "itunes_track_id": 900_000 + n,
        "title": f"Song {n}",
        "artist": "Artist",
        "album": "Album",
        "itunes_genre": "Pop",
        "duration_ms": 200_000,
        "preview_url": f"https://audio-ssl.itunes.apple.com/previews/{n}.m4a",
        "artwork_url": "https://is1-ssl.mzstatic.com/image/thumb/a/600x600bb.jpg",
        "track_view_url": "https://music.apple.com/us/album/x?i=1",
    }
    return ItunesTrack(**(fields | overrides))


def fake_features(seed: int = 0, version: int = FEATURE_VERSION) -> AudioFeatures:
    rng = np.random.default_rng(seed)
    groups = {g: rng.standard_normal(dim).astype(np.float32) for g, dim in GROUP_DIMS.items()}
    return AudioFeatures(groups=groups, raw={"tempo_bpm": 120.0, "key": "C major"}, version=version)


class FakeItunes:
    """Records downloads; `fail` maps a preview file name to the error to raise."""

    def __init__(self, catalog: dict[int, ItunesTrack] | None = None) -> None:
        self.catalog = catalog or {}
        self.fail: dict[str, Exception] = {}
        self.downloads: list[str] = []
        self.lookups: list[int] = []
        self.during_download = None  # optional hook, runs while the "file" exists

    def lookup_one(self, track_id: int) -> ItunesTrack | None:
        self.lookups.append(track_id)
        return self.catalog.get(track_id)

    @contextmanager
    def download_preview(self, url: str) -> Iterator[Path]:
        self.downloads.append(url)
        name = url.rsplit("/", 1)[1]
        if name in self.fail:
            raise self.fail[name]
        if self.during_download:
            self.during_download()
        yield Path(name)


class FakeAnalyzer:
    """Returns deterministic features per file; `results` overrides per file name."""

    def __init__(self, version: int = FEATURE_VERSION) -> None:
        self.version = version
        self.results: dict[str, AudioFeatures | Exception] = {}
        self.calls: list[str] = []

    def __call__(self, path: Path) -> AudioFeatures:
        self.calls.append(path.name)
        result = self.results.get(path.name)
        if isinstance(result, Exception):
            raise result
        return result or fake_features(seed=len(self.calls), version=self.version)


@pytest.fixture
def itunes() -> FakeItunes:
    return FakeItunes()


@pytest.fixture
def analyzer() -> FakeAnalyzer:
    return FakeAnalyzer()


@pytest.fixture
def ingestor(db_session_factory, itunes, analyzer) -> Ingestor:
    return Ingestor(db_session_factory, itunes, analyzer)


def count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model))


# ------------------------------------------------------------- one track


def test_new_track_is_added_with_all_six_feature_groups(ingestor, db_session_factory, analyzer):
    analyzer.results["1.m4a"] = expected = fake_features(seed=42)

    result = ingestor.ingest_track(itrack(1))

    assert result.outcome is Outcome.ADDED
    with db_session_factory() as s:
        track = s.get(Track, result.track_id)
        assert (track.itunes_track_id, track.title, track.source) == (900_001, "Song 1", "worker")
        assert track.preview_url == "https://audio-ssl.itunes.apple.com/previews/1.m4a"
        row = s.get(TrackFeatures, (result.track_id, FEATURE_VERSION))
        for group, dim in GROUP_DIMS.items():
            stored = np.asarray(getattr(row, group))
            assert stored.shape == (dim,)
            np.testing.assert_allclose(stored, expected.groups[group], rtol=1e-6)
        assert row.raw == {"tempo_bpm": 120.0, "key": "C major"}


def test_ingesting_again_is_skipped_without_downloading(ingestor, itunes, db_session_factory):
    first = ingestor.ingest_track(itrack(1))
    second = ingestor.ingest_track(itrack(1))

    assert second.outcome is Outcome.SKIPPED
    assert second.track_id == first.track_id
    assert len(itunes.downloads) == 1  # the expensive part ran once
    with db_session_factory() as s:
        assert count(s, Track) == 1
        assert count(s, TrackFeatures) == 1


def test_feature_version_bump_reextracts_and_keeps_the_old_row(
    db_session_factory, itunes, ingestor
):
    v1 = ingestor.ingest_track(itrack(1))
    v2_ingestor = Ingestor(db_session_factory, itunes, FakeAnalyzer(version=2), feature_version=2)

    v2 = v2_ingestor.ingest_track(itrack(1))

    assert v2.outcome is Outcome.REEXTRACTED
    assert v2.track_id == v1.track_id  # same track row, new feature row
    with db_session_factory() as s:
        versions = s.scalars(select(TrackFeatures.feature_version).order_by("feature_version"))
        assert list(versions) == [1, 2]


def test_rewrite_refreshes_metadata_but_keeps_the_original_source(
    db_session_factory, itunes, ingestor
):
    ingestor.ingest_track(itrack(1), source="on_demand")
    v2_ingestor = Ingestor(db_session_factory, itunes, FakeAnalyzer(version=2), feature_version=2)
    new_url = "https://audio-ssl.itunes.apple.com/previews/1.m4a?v=2"

    result = v2_ingestor.ingest_track(itrack(1, title="Song 1 (Remaster)", preview_url=new_url))

    with db_session_factory() as s:
        track = s.get(Track, result.track_id)
        assert track.title == "Song 1 (Remaster)"  # Apple's metadata changes: refresh it
        assert track.preview_url == new_url
        assert track.source == "on_demand"  # first writer wins


def test_racing_workers_do_not_duplicate_or_crash(db_session_factory, analyzer):
    """Worker A passes the "already stored?" check, then worker B ingests the same
    song while A is still downloading. A's write must hit ON CONFLICT, not an error."""
    itunes = FakeItunes()
    worker_a = Ingestor(db_session_factory, itunes, analyzer)
    worker_b = Ingestor(db_session_factory, FakeItunes(), analyzer)
    b_results = []
    itunes.during_download = lambda: b_results.append(worker_b.ingest_track(itrack(1)))

    a_result = worker_a.ingest_track(itrack(1))

    assert b_results[0].outcome is Outcome.ADDED
    assert a_result.outcome is Outcome.REEXTRACTED  # upserted over B's identical work
    assert a_result.track_id == b_results[0].track_id
    with db_session_factory() as s:
        assert count(s, Track) == 1
        assert count(s, TrackFeatures) == 1


def test_a_failure_while_storing_leaves_no_half_written_track(
    ingestor, analyzer, db_session_factory
):
    """Atomicity: the track INSERT succeeds, the features INSERT fails -> both roll back."""
    bad = fake_features()
    bad.raw["oops"] = object()  # can't be serialised to JSON
    analyzer.results["1.m4a"] = bad

    with pytest.raises(TypeError):  # unexpected error: propagates, not swallowed
        ingestor.ingest_track(itrack(1))

    with db_session_factory() as s:
        assert count(s, Track) == 0
        assert count(s, TrackFeatures) == 0


@pytest.mark.parametrize(
    ("make_error", "where"),
    [
        (lambda: ItunesError("HTTP 404"), "download"),
        (lambda: AudioTooShortError("only 1.2 s of audio"), "analysis"),
    ],
)
def test_expected_failures_fail_only_that_track(
    ingestor, itunes, analyzer, db_session_factory, make_error, where
):
    (itunes.fail if where == "download" else analyzer.results)["1.m4a"] = make_error()

    result = ingestor.ingest_track(itrack(1))

    assert result.outcome is Outcome.FAILED
    assert result.track_id is None
    assert type(make_error()).__name__ in result.error
    with db_session_factory() as s:
        assert count(s, Track) == 0


def test_unusable_features_are_rejected_before_writing(ingestor, analyzer, db_session_factory):
    nan = fake_features()
    nan.groups["rhythm"][3] = np.nan
    analyzer.results["1.m4a"] = nan

    result = ingestor.ingest_track(itrack(1))

    assert result.outcome is Outcome.FAILED
    assert "rhythm" in result.error
    with db_session_factory() as s:
        assert count(s, Track) == 0


def test_validate_features_checks_version_groups_sizes_and_values():
    validate_features(fake_features(), FEATURE_VERSION)  # a good one passes

    wrong_version = fake_features(version=FEATURE_VERSION + 1)
    missing = fake_features()
    del missing.groups["clap"]
    wrong_size = fake_features()
    wrong_size.groups["genre"] = np.ones(3, dtype=np.float32)
    infinite = fake_features()
    infinite.groups["timbre"][0] = np.inf

    for bad, message in [
        (wrong_version, "version"),
        (missing, "clap"),
        (wrong_size, "genre"),
        (infinite, "timbre"),
    ]:
        with pytest.raises(FeatureValidationError, match=message):
            validate_features(bad, FEATURE_VERSION)


# ------------------------------------------------------------ by iTunes id


def test_ingest_by_id_looks_up_then_ingests(db_session_factory, analyzer):
    itunes = FakeItunes(catalog={900_001: itrack(1)})
    ingestor = Ingestor(db_session_factory, itunes, analyzer)

    result = ingestor.ingest_by_id(900_001)

    assert result.outcome is Outcome.ADDED
    with db_session_factory() as s:
        assert s.get(Track, result.track_id).source == "on_demand"


def test_ingest_by_id_unknown_to_itunes_is_not_found(ingestor, itunes):
    result = ingestor.ingest_by_id(123)

    assert result.outcome is Outcome.NOT_FOUND
    assert itunes.downloads == []


def test_ingest_by_id_for_a_stored_track_skips_the_api_call(db_session_factory, analyzer):
    itunes = FakeItunes(catalog={900_001: itrack(1)})
    ingestor = Ingestor(db_session_factory, itunes, analyzer)
    ingestor.ingest_by_id(900_001)

    again = ingestor.ingest_by_id(900_001)

    assert again.outcome is Outcome.SKIPPED
    assert itunes.lookups == [900_001]  # only the first call used the iTunes quota


def test_ingest_by_id_reports_an_itunes_outage_as_failed(ingestor, itunes):
    def broken(track_id):
        raise ItunesError("lookup failed after 4 attempts")

    itunes.lookup_one = broken

    result = ingestor.ingest_by_id(123)

    assert result.outcome is Outcome.FAILED
    assert "ItunesError" in result.error


# ------------------------------------------------------------- batches


def test_batch_continues_past_failures_and_logs_the_run(ingestor, itunes, db_session_factory):
    ingestor.ingest_track(itrack(1))  # already stored -> skipped in the batch
    itunes.fail["3.m4a"] = ItunesError("HTTP 404")

    summary = ingestor.ingest_many([itrack(1), itrack(2), itrack(3), itrack(4)], trigger="cron")

    assert [r.outcome for r in summary.results] == [
        Outcome.SKIPPED,
        Outcome.ADDED,
        Outcome.FAILED,
        Outcome.ADDED,
    ]
    assert (summary.added, summary.skipped, summary.failed) == (2, 1, 1)
    with db_session_factory() as s:
        run = s.get(IngestRun, summary.run_id)
        assert (run.trigger, run.status, run.error) == ("cron", "succeeded", None)
        assert (run.tracks_added, run.tracks_skipped, run.tracks_failed) == (2, 1, 1)
        assert run.finished_at is not None
        assert count(s, Track) == 3


def test_unexpected_error_aborts_the_run_and_marks_it_failed(
    ingestor, analyzer, db_session_factory
):
    analyzer.results["2.m4a"] = RuntimeError("bug in the extractor")

    with pytest.raises(RuntimeError, match="bug in the extractor"):
        ingestor.ingest_many([itrack(1), itrack(2), itrack(3)])

    with db_session_factory() as s:
        run = s.scalars(select(IngestRun)).one()
        assert run.status == "failed"
        assert run.error == "RuntimeError: bug in the extractor"
        assert (run.tracks_added, run.tracks_failed) == (1, 0)  # progress before the abort
        assert run.finished_at is not None
        assert count(s, Track) == 1  # track 1 committed, track 3 never started
