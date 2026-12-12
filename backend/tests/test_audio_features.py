"""Feature extraction on synthetic signals whose musical properties are known."""

import numpy as np
import pytest

from app.audio.errors import AudioTooShortError
from app.audio.features import FEATURE_DIMS, FEATURE_NAMES, FEATURE_VERSION, extract_features
from tests.audio_signals import (
    A_MINOR_PROGRESSION,
    C_MAJOR_PROGRESSION,
    SR,
    chord,
    click_track,
    progression,
    tone,
    transpose,
    white_noise,
)


def feature(features, group: str, name: str) -> float:
    return float(features.groups[group][FEATURE_NAMES[group].index(name)])


def cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b)))


# ---------------------------------------------------------------- structure


def test_every_group_has_documented_size_names_and_dtype():
    features = extract_features([tone(440, 10)], SR)

    assert set(features.groups) == {"timbre", "rhythm", "harmony", "dynamics"}
    for group, vector in features.groups.items():
        assert vector.shape == (FEATURE_DIMS[group],) == (len(FEATURE_NAMES[group]),)
        assert vector.dtype == np.float32
        assert np.all(np.isfinite(vector))
    assert FEATURE_DIMS == {"timbre": 55, "rhythm": 21, "harmony": 38, "dynamics": 8}
    assert features.version == FEATURE_VERSION
    assert features.raw["n_windows"] == 1


# ------------------------------------------------------------------- rhythm


@pytest.mark.parametrize("bpm", [90, 120, 140])
def test_click_track_tempo_is_detected(bpm):
    features = extract_features([click_track(bpm)], SR)
    # Tempo is quantised by the onset frame rate (43 frames/s): 120 BPM -> 117.5
    assert features.raw["tempo_bpm"] == pytest.approx(bpm, rel=0.04)


def test_metronome_beats_are_regular():
    features = extract_features([click_track(120)], SR)
    assert feature(features, "rhythm", "beat_interval_cv") < 0.05


# ------------------------------------------------------------------ harmony


def test_a440_peaks_at_pitch_class_a():
    features = extract_features([tone(440, 10)], SR)
    assert int(np.argmax(features.raw["chroma_mean"])) == 9  # C=0 ... A=9


def test_c_major_progression_is_c_major():
    features = extract_features([progression(C_MAJOR_PROGRESSION)], SR)
    assert features.raw["key"] == "C major"
    assert feature(features, "harmony", "mode_major") == 1.0


def test_a_minor_progression_is_a_minor():
    features = extract_features([progression(A_MINOR_PROGRESSION)], SR)
    assert features.raw["key"] == "A minor"
    assert feature(features, "harmony", "mode_major") == 0.0


def test_harmony_is_key_invariant():
    """The same progression in C and in D: different keys, same harmonic colour."""
    in_c = extract_features([progression(C_MAJOR_PROGRESSION)], SR)
    in_d = extract_features([progression(transpose(C_MAJOR_PROGRESSION, 2))], SR)

    assert in_d.raw["key"] == "D major"
    raw_chroma_similarity = cosine(
        np.array(in_c.raw["chroma_mean"]), np.array(in_d.raw["chroma_mean"])
    )
    harmony_similarity = cosine(in_c.groups["harmony"], in_d.groups["harmony"])
    assert harmony_similarity > 0.99  # rotated: nearly identical
    assert raw_chroma_similarity < 0.8  # unrotated: clearly different


# ------------------------------------------------------------------- timbre


def test_noise_is_brighter_and_noisier_than_a_low_tone():
    noise = extract_features([white_noise(10)], SR)
    low = extract_features([tone(220, 10)], SR)

    assert feature(noise, "timbre", "centroid_mean") > 5 * feature(low, "timbre", "centroid_mean")
    assert feature(noise, "timbre", "zcr_mean") > 5 * feature(low, "timbre", "zcr_mean")


# ----------------------------------------------------------------- dynamics


def test_fade_in_has_larger_dynamic_range_than_steady_tone():
    steady = tone(440, 20)
    fade_in = steady * np.linspace(0.001, 1.0, steady.size, dtype=np.float32)

    steady_range = feature(extract_features([steady], SR), "dynamics", "dynamic_range_db")
    fade_range = feature(extract_features([fade_in], SR), "dynamics", "dynamic_range_db")
    assert fade_range > steady_range + 20


def test_louder_signal_has_higher_rms():
    quiet = extract_features([tone(440, 10, amp=0.05)], SR)
    loud = extract_features([tone(440, 10, amp=0.5)], SR)
    # 10x amplitude = +20 dB
    gain = feature(loud, "dynamics", "rms_db_mean") - feature(quiet, "dynamics", "rms_db_mean")
    assert gain == pytest.approx(20.0, abs=0.5)


# --------------------------------------------------------------- edge cases


def test_silence_produces_finite_numbers():
    features = extract_features([np.zeros(10 * SR, dtype=np.float32)], SR)
    for vector in features.groups.values():
        assert np.all(np.isfinite(vector))


def test_too_short_audio_is_rejected():
    with pytest.raises(AudioTooShortError):
        extract_features([tone(440, 2)], SR)
    with pytest.raises(AudioTooShortError):
        extract_features([], SR)


def test_windows_are_averaged():
    clip = chord([60, 64, 67], 10)
    one = extract_features([clip], SR)
    two = extract_features([clip, clip], SR)

    assert two.raw["n_windows"] == 2
    for group in one.groups:
        np.testing.assert_allclose(one.groups[group], two.groups[group], rtol=1e-5, atol=1e-5)
