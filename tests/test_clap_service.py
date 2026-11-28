"""Unit tests for CLAP embedding service.

These tests mock the heavy CLAP model to avoid downloading ~300MB during CI.
"""

import numpy as np
import pytest
import torch
from unittest.mock import MagicMock, patch

from embedding.clap_service import CLAPEmbeddingService, EMBEDDING_DIM, CLAP_SAMPLE_RATE


@pytest.fixture
def mock_clap_service():
    """Create a CLAPEmbeddingService with mocked model/processor."""
    service = CLAPEmbeddingService(load_model=False)

    # Mock model
    mock_model = MagicMock()
    mock_model.eval.return_value = None
    mock_model.to.return_value = mock_model

    # Mock audio features output: [1, 512]
    mock_audio_features = torch.randn(1, EMBEDDING_DIM)
    mock_model.get_audio_features.return_value = mock_audio_features

    # Mock text features output: [1, 512]
    mock_text_features = torch.randn(1, EMBEDDING_DIM)
    mock_model.get_text_features.return_value = mock_text_features

    # Mock processor
    mock_processor = MagicMock()
    mock_processor.return_value = {
        "input_features": torch.randn(1, 1, 1024),
        "attention_mask": torch.ones(1, 1024),
    }

    service.model = mock_model
    service.processor = mock_processor
    service._loaded = True
    service.device = "cpu"

    return service


def test_embedding_dimension(mock_clap_service):
    """Embeddings should be 512-dimensional."""
    embedding = mock_clap_service.embed_audio("tests/fixtures/dummy.wav")
    assert embedding.shape == (EMBEDDING_DIM,)
    assert embedding.dtype == np.float32


def test_text_embedding_dimension(mock_clap_service):
    """Text embeddings should be 512-dimensional."""
    embedding = mock_clap_service.embed_text("upbeat jazz")
    assert embedding.shape == (EMBEDDING_DIM,)
    assert embedding.dtype == np.float32


def test_embedding_is_normalized(mock_clap_service):
    """CLAP embeddings should be L2-normalized (unit norm)."""
    embedding = mock_clap_service.embed_audio("tests/fixtures/dummy.wav")
    norm = np.linalg.norm(embedding)
    assert np.isclose(norm, 1.0, atol=1e-5), f"Embedding norm is {norm}, expected ~1.0"


def test_cosine_similarity(mock_clap_service):
    """Cosine similarity of identical embeddings should be ~1.0."""
    emb = np.random.randn(EMBEDDING_DIM).astype(np.float32)
    emb = emb / np.linalg.norm(emb)
    sim = mock_clap_service.cosine_similarity(emb, emb)
    assert np.isclose(sim, 1.0, atol=1e-5)


def test_empty_text_raises(mock_clap_service):
    """Empty text query should raise ValueError."""
    with pytest.raises(ValueError):
        mock_clap_service.embed_text("")

    with pytest.raises(ValueError):
        mock_clap_service.embed_text("   ")


def test_sample_rate_constant():
    """CLAP expects 48 kHz audio."""
    assert CLAP_SAMPLE_RATE == 48000


def test_singleton_instance():
    """get_clap_service should return the same instance."""
    from embedding.clap_service import get_clap_service, _clap_service

    # Reset singleton for test
    import embedding.clap_service as cs
    cs._clap_service = None

    svc1 = cs.get_clap_service()
    svc2 = cs.get_clap_service()
    assert svc1 is svc2