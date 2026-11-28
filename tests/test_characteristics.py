"""Unit tests for librosa characteristics analyzer."""

import numpy as np
import pytest
import tempfile
import os
import torchaudio
import torch

from features.characteristics import CharacteristicsAnalyzer, ANALYSIS_SAMPLE_RATE


@pytest.fixture
def dummy_audio_file():
    """Create a temporary dummy WAV file for testing."""
    sample_rate = 22050
    duration = 2  # seconds
    t = torch.linspace(0, duration, int(sample_rate * duration))
    # Mix of frequencies to make analysis interesting
    waveform = (
        0.5 * torch.sin(2 * 3.14159 * 440 * t)   # A4 note
        + 0.3 * torch.sin(2 * 3.14159 * 880 * t)  # A5 harmonic
    )
    waveform = waveform.unsqueeze(0)  # [1, samples]

    tmp = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)
    torchaudio.save(tmp.name, waveform, sample_rate)
    yield tmp.name
    os.unlink(tmp.name)


def test_analyze_returns_all_groups(dummy_audio_file):
    """analyze() should return all four characteristic groups."""
    analyzer = CharacteristicsAnalyzer()
    result = analyzer.analyze(dummy_audio_file)

    assert "timbre" in result
    assert "harmony" in result
    assert "dynamics" in result
    assert "rhythm" in result


def test_timbre_features(dummy_audio_file):
    """Timbre should contain MFCC, spectral centroid, brightness, ZCR, rolloff."""
    analyzer = CharacteristicsAnalyzer()
    timbre = analyzer.analyze(dummy_audio_file)["timbre"]

    assert "mfcc_mean" in timbre
    assert "mfcc_std" in timbre
    assert "spectral_centroid_mean" in timbre
    assert "spectral_brightness_normalized" in timbre
    assert "zero_crossing_rate_mean" in timbre
    assert "spectral_rolloff_mean" in timbre
    assert len(timbre["mfcc_mean"]) == 13  # 13 MFCC coefficients
    assert len(timbre["mfcc_std"]) == 13


def test_brightness_normalized_range(dummy_audio_file):
    """Brightness should be between 0 and 1."""
    analyzer = CharacteristicsAnalyzer()
    timbre = analyzer.analyze(dummy_audio_file)["timbre"]
    brightness = timbre["spectral_brightness_normalized"]
    assert 0.0 <= brightness <= 1.0


def test_harmony_features(dummy_audio_file):
    """Harmony should contain chroma, key, harmonic ratio."""
    analyzer = CharacteristicsAnalyzer()
    harmony = analyzer.analyze(dummy_audio_file)["harmony"]

    assert "chroma_mean" in harmony
    assert "chroma_std" in harmony
    assert "estimated_key" in harmony
    assert "key_index" in harmony
    assert "harmonic_ratio" in harmony
    assert len(harmony["chroma_mean"]) == 12  # 12 pitch classes
    assert 0 <= harmony["key_index"] <= 11


def test_dynamics_features(dummy_audio_file):
    """Dynamics should contain RMS, peak-to-RMS, dynamic range, loudness."""
    analyzer = CharacteristicsAnalyzer()
    dynamics = analyzer.analyze(dummy_audio_file)["dynamics"]

    assert "rms_mean" in dynamics
    assert "rms_std" in dynamics
    assert "peak_to_rms_ratio" in dynamics
    assert "dynamic_range_db" in dynamics
    assert "loudness_normalized" in dynamics
    assert 0.0 <= dynamics["loudness_normalized"] <= 1.0


def test_rhythm_features(dummy_audio_file):
    """Rhythm should contain tempo, onset strength, beat count."""
    analyzer = CharacteristicsAnalyzer()
    rhythm = analyzer.analyze(dummy_audio_file)["rhythm"]

    assert "tempo_bpm" in rhythm
    assert "tempo_normalized" in rhythm
    assert "onset_strength_mean" in rhythm
    assert "beat_count" in rhythm
    assert 0.0 <= rhythm["tempo_normalized"] <= 1.0


def test_tempo_normalized_range(dummy_audio_file):
    """Tempo normalized should be between 0 and 1."""
    analyzer = CharacteristicsAnalyzer()
    rhythm = analyzer.analyze(dummy_audio_file)["rhythm"]
    assert 0.0 <= rhythm["tempo_normalized"] <= 1.0


def test_file_not_found():
    """Missing file should raise FileNotFoundError."""
    analyzer = CharacteristicsAnalyzer()
    with pytest.raises(FileNotFoundError):
        analyzer.analyze("nonexistent_file.wav")


def test_get_filter_subcategories():
    """get_filter_subcategories should return 4 groups with subcategories."""
    analyzer = CharacteristicsAnalyzer()
    subcats = analyzer.get_filter_subcategories()

    assert "timbre" in subcats
    assert "harmony" in subcats
    assert "dynamics" in subcats
    assert "rhythm" in subcats
    assert len(subcats["timbre"]) > 0
    assert len(subcats["harmony"]) > 0
    assert len(subcats["dynamics"]) > 0
    assert len(subcats["rhythm"]) > 0


def test_singleton():
    """get_analyzer() should return the same instance."""
    from features.characteristics import get_analyzer, _analyzer

    import features.characteristics as ch
    ch._analyzer = None

    a1 = ch.get_analyzer()
    a2 = ch.get_analyzer()
    assert a1 is a2


def test_sample_rate_constant():
    """Default analysis sample rate should be 22050 Hz."""
    assert ANALYSIS_SAMPLE_RATE == 22050