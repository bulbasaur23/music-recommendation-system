"""Pytest configuration and shared fixtures."""

import pytest
import os
import tempfile
import torchaudio
import torch


@pytest.fixture
def dummy_audio_file():
    """Create a temporary dummy WAV file for testing."""
    sample_rate = 44100
    duration = 2  # seconds
    t = torch.linspace(0, duration, int(sample_rate * duration))
    waveform = 0.5 * torch.sin(2 * 3.14159 * 440 * t)  # 440 Hz sine wave
    waveform = waveform.unsqueeze(0)  # [1, samples]

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    torchaudio.save(tmp.name, waveform, sample_rate)
    yield tmp.name
    os.unlink(tmp.name)