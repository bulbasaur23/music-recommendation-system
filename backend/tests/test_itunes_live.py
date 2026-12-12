"""Live smoke tests against the REAL iTunes API (network). Skipped by default.

Run with: uv run pytest -m slow tests/test_itunes_live.py
They catch Apple changing response formats, which mocked tests can't.
"""

import pytest

from app.itunes.client import ItunesClient

pytestmark = pytest.mark.slow


@pytest.fixture(scope="module")
def live_client():
    with ItunesClient(country="US") as client:
        yield client


def test_live_search_returns_playable_tracks(live_client):
    tracks = live_client.search("bohemian rhapsody queen", limit=5)
    assert tracks, "expected at least one result"
    assert all(str(t.preview_url).startswith("https://") for t in tracks)


def test_live_top_songs_then_lookup(live_client):
    ids = live_client.top_song_ids(21, limit=5)  # Rock
    assert len(ids) == 5
    assert len(live_client.lookup(ids)) >= 3  # some may lack previews


def test_live_preview_download_is_deleted_afterwards(live_client):
    track = live_client.search("blinding lights the weeknd", limit=1)[0]
    with live_client.download_preview(str(track.preview_url)) as path:
        size = path.stat().st_size
        assert size > 100_000  # ~1 MB AAC
    assert not path.exists()
