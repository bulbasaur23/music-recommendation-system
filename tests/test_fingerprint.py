"""Unit tests for audio fingerprinting."""

import numpy as np
import pytest
import tempfile
import os
import torchaudio
import torch

from ingestion.fingerprint import AudioFingerprinter, FINGERPRINT_DIM, get_fingerprinter


@pytest.fixture
def dummy_audio_file():
    """Create a temporary dummy WAV file for testing."""
    sample_rate = 22050
    duration = 2  # seconds
    t = torch.linspace(0, duration, int(sample_rate * duration))
    waveform = (
        0.5 * torch.sin(2 * 3.14159 * 440 * t)   # A4 note
        + 0.3 * torch.sin(2 * 3.14159 * 880 * t)  # A5 harmonic
    )
    waveform = waveform.unsqueeze(0)  # [1, samples]

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    torchaudio.save(tmp.name, waveform, sample_rate)
    yield tmp.name
    os.unlink(tmp.name)


@pytest.fixture
def different_audio_file():
    """Create a different audio file for testing non-duplicate detection."""
    sample_rate = 22050
    duration = 2  # seconds
    t = torch.linspace(0, duration, int(sample_rate * duration))
    waveform = 0.7 * torch.sin(2 * 3.14159 * 200 * t)  # Different pitch
    waveform = waveform.unsqueeze(0)  # [1, samples]

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    torchaudio.save(tmp.name, waveform, sample_rate)
    yield tmp.name
    os.unlink(tmp.name)


def test_fingerprint_generation(dummy_audio_file):
    """Fingerprint should be a non-empty SHA-256 hex string."""
    fingerprinter = AudioFingerprinter()
    fp_hash = fingerprinter.generate_fingerprint(dummy_audio_file)

    assert isinstance(fp_hash, str)
    assert len(fp_hash) == 64  # SHA-256 hex length
    assert all(c in "0123456789abcdef" for c in fp_hash)


def test_fingerprint_deterministic(dummy_audio_file):
    """Same audio file should produce the same fingerprint hash."""
    fingerprinter = AudioFingerprinter()
    fp1 = fingerprinter.generate_fingerprint(dummy_audio_file)
    fp2 = fingerprinter.generate_fingerprint(dummy_audio_file)
    assert fp1 == fp2


def test_different_audio_different_fingerprint(dummy_audio_file, different_audio_file):
    """Different audio should (very likely) produce different fingerprints."""
    fingerprinter = AudioFingerprinter()
    fp1 = fingerprinter.generate_fingerprint(dummy_audio_file)
    fp2 = fingerprinter.generate_fingerprint(different_audio_file)
    assert fp1 != fp2


def test_fingerprint_vector_dimension(dummy_audio_file):
    """Raw fingerprint vector should have the expected dimension."""
    fingerprinter = AudioFingerprinter()
    vector = fingerprinter.generate_fingerprint_vector(dummy_audio_file)

    assert vector.shape == (FINGERPRINT_DIM,)
    assert vector.dtype == np.float32


def test_fingerprint_vector_normalized(dummy_audio_file):
    """Fingerprint vector should be L2-normalized."""
    fingerprinter = AudioFingerprinter()
    vector = fingerprinter.generate_fingerprint_vector(dummy_audio_file)
    norm = np.linalg.norm(vector)
    assert np.isclose(norm, 1.0, atol=1e-5)


def test_file_not_found():
    """Missing file should raise FileNotFoundError."""
    fingerprinter = AudioFingerprinter()
    with pytest.raises(FileNotFoundError):
        fingerprinter.generate_fingerprint("nonexistent_file.wav")


def test_singleton():
    """get_fingerprinter() should return the same instance."""
    import ingestion.fingerprint as fp_mod
    fp_mod._fingerprinter = None

    f1 = fp_mod.get_fingerprinter()
    f2 = fp_mod.get_fingerprinter()
    assert f1 is f2


def test_fingerprint_dimension_constant():
    """Fingerprint dimension should be 64."""
    assert FINGERPRINT_DIM == 64