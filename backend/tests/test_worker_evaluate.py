"""`python -m app.worker evaluate` against the test database: reads, never writes."""

import json

import numpy as np
import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_VERSION
from app.db.models import Track, TrackFeatures
from app.worker.evaluate import load_songs, read_only, run

SONGS = 40  # 20 per genre: more than the 10 matches, so a perfect score is possible


@pytest.fixture
def catalog(committing_sessions):
    rng = np.random.default_rng(1)
    with committing_sessions.begin() as s:
        for i in range(SONGS):
            jazz = i % 2
            track = Track(
                itunes_track_id=i + 1,
                title=f"Song {i}",
                artist=f"Artist {i // 4}",
                itunes_artist_id=None if i < 4 else i // 4,
                itunes_genre="Jazz" if jazz else "Rock",
                preview_url="https://example.test/p.m4a",
                source="worker",
            )
            groups = {
                g: (rng.standard_normal(d) * 0.1 + (3 * jazz - 1.5) * (np.arange(d) % 2)).tolist()
                for g, d in GROUP_DIMS.items()
            }
            track.features.append(TrackFeatures(feature_version=FEATURE_VERSION, raw={}, **groups))
            s.add(track)
    return committing_sessions


def test_the_report_comes_from_the_stored_catalog(catalog, tmp_path):
    out = tmp_path / "report.json"
    report = run(catalog, out=out)
    assert report["songs"] == SONGS
    assert report["genre_agreement"]["all six"]["score"] > 0.9  # two clearly different sounds
    assert json.loads(out.read_text(encoding="utf-8")) == report


def test_songs_line_up_with_the_index_rows(catalog):
    index, songs, _ = load_songs(catalog)
    with catalog() as s:
        for row, track_id in enumerate(index.track_ids):
            track = s.get(Track, int(track_id))
            assert songs.genres[row] == track.itunes_genre
    assert songs.artists[0] == songs.artists[1] != songs.artists[4]  # by name without an id


def test_the_session_cannot_write(catalog):
    with pytest.raises(DBAPIError, match="read-only"), read_only(catalog) as s:
        s.execute(text("DELETE FROM tracks"))


def test_stored_songs_that_break_a_newer_rule_are_listed_and_kept(catalog):
    assert run(catalog)["rule_breakers"] == []
    with catalog.begin() as session:
        track = session.query(Track).order_by(Track.id).first()
        track.title, track.artist = "One (January 1988 Demo)", "Metallica"
        before = session.query(Track).count()

    assert run(catalog)["rule_breakers"] == ["marker: One (January 1988 Demo) | Metallica"]
    with catalog() as session:
        assert session.query(Track).count() == before


def test_the_weights_are_tested_only_when_asked(catalog):
    assert "weights" not in run(catalog)
    assert set(run(catalog, weights=True)["weights"]) >= {"weights", "gains", "passes"}


def test_the_numbers_can_be_read_from_the_runs_public_page(monkeypatch, capsys):
    """The summary needs a GitHub sign-in; notices don't. Newlines and % must be escaped."""
    from app.worker.evaluate import notice

    monkeypatch.delenv("GITHUB_ACTIONS", raising=False)  # CI itself runs on GitHub
    notice("Weights", "| a | 5% |\n| b | 6% |")
    assert capsys.readouterr().out == ""  # not on GitHub: nothing
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    notice("Weights", "| a | 5% |\n| b | 6% |")
    assert capsys.readouterr().out == "::notice title=Weights::| a | 5%25 |%0A| b | 6%25 |\n"
