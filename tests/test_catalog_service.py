"""Unit tests for catalog service."""

import pytest
from unittest.mock import MagicMock, patch
from sqlalchemy.orm import Session

from catalog.service import CatalogService
from ingestion.itunes_client import ItunesTrack
from db.models import Track, TrackEmbedding, AudioFingerprint


@pytest.fixture
def mock_db_session():
    """Mock SQLAlchemy session."""
    return MagicMock(spec=Session)


@pytest.fixture
def mock_services():
    """Mock all external services."""
    with patch("catalog.service.get_itunes_client") as mock_itunes, \
         patch("catalog.service.get_fingerprinter") as mock_fp, \
         patch("catalog.service.get_clap_service") as mock_clap, \
         patch("catalog.service.get_analyzer") as mock_analyzer:
        
        mock_itunes.return_value = MagicMock()
        mock_fp.return_value = MagicMock()
        mock_clap.return_value = MagicMock()
        mock_analyzer.return_value = MagicMock()
        
        yield {
            "itunes": mock_itunes.return_value,
            "fingerprinter": mock_fp.return_value,
            "clap": mock_clap.return_value,
            "analyzer": mock_analyzer.return_value,
        }


def test_catalog_service_init(mock_db_session, mock_services):
    """CatalogService should initialize with all dependencies."""
    service = CatalogService(db=mock_db_session)
    assert service.db == mock_db_session
    assert service.itunes_client == mock_services["itunes"]
    assert service.fingerprinter == mock_services["fingerprinter"]
    assert service.clap_service == mock_services["clap"]
    assert service.analyzer == mock_services["analyzer"]


def test_track_exists_by_source_id(mock_db_session, mock_services):
    """_track_exists_by_source_id should query Track table."""
    service = CatalogService(db=mock_db_session)
    mock_db_session.query.return_value.filter.return_value.first.return_value = None
    
    result = service._track_exists_by_source_id("itunes_123")
    assert result is False
    mock_db_session.query.assert_called_with(Track)


def test_fingerprint_exists(mock_db_session, mock_services):
    """_fingerprint_exists should query AudioFingerprint table."""
    service = CatalogService(db=mock_db_session)
    mock_db_session.query.return_value.filter.return_value.first.return_value = None
    
    result = service._fingerprint_exists("abc123")
    assert result is False
    mock_db_session.query.assert_called_with(AudioFingerprint)


def test_ingest_itunes_track_already_exists(mock_db_session, mock_services):
    """ingest_itunes_track should skip if track already exists."""
    service = CatalogService(db=mock_db_session)
    mock_db_session.query.return_value.filter.return_value.first.return_value = Track(id="existing-id")
    
    track = ItunesTrack(
        track_id=123,
        track_name="Test Song",
        artist_name="Test Artist",
        collection_name=None,
        genre="Pop",
        artwork_url=None,
        preview_url=None,
        track_price=None,
        currency=None,
        release_date=None,
    )
    
    result = service.ingest_itunes_track(track)
    assert result["status"] == "skipped"
    assert result["reason"] == "already_exists"


def test_get_tracks_with_embeddings(mock_db_session, mock_services):
    """get_tracks_with_embeddings should join Track and TrackEmbedding."""
    service = CatalogService(db=mock_db_session)
    
    mock_track = MagicMock(spec=Track)
    mock_track.id = "track-uuid"
    mock_track.title = "Song"
    mock_track.artist = "Artist"
    mock_track.genre = "Pop"
    mock_track.artwork_url = None
    mock_track.preview_url = None
    
    mock_embedding = MagicMock(spec=TrackEmbedding)
    mock_embedding.embedding = [0.1, 0.2, 0.3]
    mock_embedding.characteristic_json = {"timbre": {}}
    
    mock_db_session.query.return_value.join.return_value.limit.return_value.all.return_value = [
        (mock_track, mock_embedding)
    ]
    
    results = service.get_tracks_with_embeddings()
    assert len(results) == 1
    assert results[0]["track_id"] == "track-uuid"
    assert results[0]["title"] == "Song"
    assert results[0]["embedding"] == [0.1, 0.2, 0.3]