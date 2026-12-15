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


def test_artist_and_album_lookups_accept_full_batches(live_client):
    """Apple must answer every id of a full batch (no silent truncation)."""
    from app.itunes.client import ALBUM_BATCH_SIZE, ARTIST_BATCH_SIZE

    tracks = live_client.lookup(live_client.top_song_ids(14, limit=200))  # Pop chart
    artists = list(dict.fromkeys(t.artist_id for t in tracks if t.artist_id))[:ARTIST_BATCH_SIZE]
    albums = list(dict.fromkeys(t.collection_id for t in tracks if t.collection_id))
    assert len(artists) >= 30 and len(albums) >= 30

    top = live_client.artist_top_songs(artists, per_artist=20)  # grouped by requested artist
    answered = {artist_id for artist_id, songs in top.items() if songs}
    # a few artists can have only preview-less songs; truncation would lose many
    assert len(answered & set(artists)) >= 0.9 * len(artists)

    albums = albums[:ALBUM_BATCH_SIZE]
    seen = {t.collection_id for t in live_client.album_tracks(albums)}
    assert len(seen & set(albums)) >= 0.9 * len(albums)
