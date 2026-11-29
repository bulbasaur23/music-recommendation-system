"""Unit tests for iTunes Search API client.

Uses mocked HTTP responses to avoid hitting the real iTunes API.
"""

import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from pathlib import Path
import tempfile
import os

from ingestion.itunes_client import ItunesClient, ItunesTrack, get_itunes_client


@pytest.fixture
def mock_itunes_response():
    """Mock iTunes API JSON response."""
    return {
        "resultCount": 2,
        "results": [
            {
                "trackId": 123456789,
                "trackName": "Test Song One",
                "artistName": "Test Artist One",
                "collectionName": "Test Album One",
                "primaryGenreName": "Pop",
                "artworkUrl100": "https://example.com/artwork1.jpg",
                "previewUrl": "https://example.com/preview1.m4a",
                "trackPrice": 1.29,
                "currency": "USD",
                "releaseDate": "2024-01-15",
            },
            {
                "trackId": 987654321,
                "trackName": "Test Song Two",
                "artistName": "Test Artist Two",
                "collectionName": "Test Album Two",
                "primaryGenreName": "Rock",
                "artworkUrl100": "https://example.com/artwork2.jpg",
                "previewUrl": None,
                "trackPrice": 0.99,
                "currency": "USD",
                "releaseDate": "2023-06-20",
            },
        ],
    }


@pytest.fixture
def itunes_client():
    """Create ItunesClient with temp cache dir."""
    with tempfile.TemporaryDirectory() as tmpdir:
        client = ItunesClient(cache_dir=Path(tmpdir))
        yield client


@pytest.mark.asyncio
async def test_search_parses_results(itunes_client, mock_itunes_response):
    """search() should parse iTunes results into ItunesTrack objects."""
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value=mock_itunes_response)
        mock_get.return_value = mock_response

        tracks = await itunes_client.search(term="test song", limit=20)

        assert len(tracks) == 2
        assert tracks[0].track_id == 123456789
        assert tracks[0].track_name == "Test Song One"
        assert tracks[0].artist_name == "Test Artist One"
        assert tracks[0].genre == "Pop"
        assert tracks[0].preview_url == "https://example.com/preview1.m4a"
        assert tracks[0].source_id == "itunes_123456789"

        assert tracks[1].track_id == 987654321
        assert tracks[1].track_name == "Test Song Two"
        assert tracks[1].genre == "Rock"
        assert tracks[1].preview_url is None


@pytest.mark.asyncio
async def test_search_empty_results(itunes_client):
    """search() should return empty list when iTunes returns no results."""
    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.json = MagicMock(return_value={"resultCount": 0, "results": []})
        mock_get.return_value = mock_response

        tracks = await itunes_client.search(term="nonexistent song xyz", limit=20)

        assert tracks == []


@pytest.mark.asyncio
async def test_download_preview_caches_file(itunes_client):
    """download_preview() should save preview to cache dir."""
    preview_url = "https://example.com/preview1.m4a"
    fake_audio_content = b"fake audio data"

    with patch("httpx.AsyncClient.get", new_callable=AsyncMock) as mock_get:
        mock_response = MagicMock()
        mock_response.raise_for_status = MagicMock()
        mock_response.content = fake_audio_content
        mock_get.return_value = mock_response

        path = await itunes_client.download_preview(preview_url)

        assert path is not None
        assert path.exists()
        assert path.read_bytes() == fake_audio_content


@pytest.mark.asyncio
async def test_download_preview_returns_none_for_none(itunes_client):
    """download_preview() should return None for empty URL."""
    path = await itunes_client.download_preview("")
    assert path is None

    path = await itunes_client.download_preview(None)
    assert path is None


@pytest.mark.asyncio
async def test_download_preview_cache_hit(itunes_client, tmp_path):
    """download_preview() should return cached file without re-downloading."""
    import hashlib

    preview_url = "https://example.com/preview.m4a"
    url_hash = hashlib.sha256(preview_url.encode()).hexdigest()[:16]
    expected_cache = tmp_path / f"{url_hash}.m4a"

    # Create fake cached file at expected path
    expected_cache.write_bytes(b"cached audio")

    client = ItunesClient(cache_dir=tmp_path)
    path = await client.download_preview(preview_url)

    assert path == expected_cache
    assert path.read_bytes() == b"cached audio"


def test_track_to_dict():
    """ItunesTrack.to_dict() should return all fields."""
    track = ItunesTrack(
        track_id=111,
        track_name="Song",
        artist_name="Artist",
        collection_name="Album",
        genre="Jazz",
        artwork_url="https://example.com/art.jpg",
        preview_url="https://example.com/preview.m4a",
        track_price=1.29,
        currency="USD",
        release_date="2024-01-01",
    )

    d = track.to_dict()
    assert d["track_id"] == 111
    assert d["track_name"] == "Song"
    assert d["artist_name"] == "Artist"
    assert d["genre"] == "Jazz"
    assert d["source_id"] == "itunes_111"


def test_singleton():
    """get_itunes_client() should return the same instance."""
    import ingestion.itunes_client as itunes_mod
    itunes_mod._itunes_client = None

    c1 = itunes_mod.get_itunes_client()
    c2 = itunes_mod.get_itunes_client()
    assert c1 is c2