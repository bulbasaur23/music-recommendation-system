"""librosa feature extraction: decoded audio windows -> four fixed-size vectors.

    timbre   (55)  MFCC mean/std, spectral centroid/bandwidth/rolloff, contrast, ZCR
    rhythm   (21)  tempo, onset stats, beat regularity, 16-band tempogram summary
    harmony  (38)  key-ROTATED chroma mean/std, tonnetz mean/std, mode, key clarity
    dynamics  (8)  RMS-dB statistics, dynamic range, loudness variation, crest factor

Pure functions: (samples, sr) -> numbers. No I/O, no global state. Values are RAW
(tempo ~120, ZCR ~0.05); z-score normalisation needs catalog statistics and
happens in the similarity engine (Task 8). Every dimension has a name in
FEATURE_NAMES so similarities can be explained and bugs spotted.
"""

import warnings
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import librosa
import numpy as np

from app.audio.errors import AudioTooShortError
from app.audio.keys import PITCH_CLASSES, Key, estimate_key

FEATURE_VERSION = 1

N_FFT = 2048  # ~93 ms frames at 22.05 kHz -> 10.8 Hz frequency resolution
HOP = 512  # ~23 ms between frames
N_MELS = 128
N_MFCC = 20
N_CONTRAST_BANDS = 6  # spectral_contrast returns n_bands + 1 rows
TEMPOGRAM_BANDS = 16
TEMPOGRAM_BPM_RANGE = (30.0, 300.0)
MIN_SECONDS = 3.0
_AMIN = 1e-5  # amplitude floor (-100 dB) so silence never produces log(0)


def _names() -> dict[str, list[str]]:
    timbre = [f"mfcc_{i:02d}_mean" for i in range(1, N_MFCC + 1)]
    timbre += [f"mfcc_{i:02d}_std" for i in range(1, N_MFCC + 1)]
    for feat in ("centroid", "bandwidth", "rolloff"):
        timbre += [f"{feat}_mean", f"{feat}_std"]
    timbre += [f"contrast_band_{i}_mean" for i in range(N_CONTRAST_BANDS + 1)]
    timbre += ["zcr_mean", "zcr_std"]

    rhythm = [
        "tempo_bpm",
        "onset_strength_mean",
        "onset_strength_std",
        "onset_rate",
        "beat_interval_cv",
    ]
    rhythm += [f"tempogram_band_{i:02d}" for i in range(TEMPOGRAM_BANDS)]

    intervals = ("tonic", "m2", "M2", "m3", "M3", "P4", "TT", "P5", "m6", "M6", "m7", "M7")
    harmony = [f"chroma_{iv}_mean" for iv in intervals]
    harmony += [f"chroma_{iv}_std" for iv in intervals]
    tonnetz_axes = ("fifth_x", "fifth_y", "minor_x", "minor_y", "major_x", "major_y")
    harmony += [f"tonnetz_{a}_mean" for a in tonnetz_axes]
    harmony += [f"tonnetz_{a}_std" for a in tonnetz_axes]
    harmony += ["mode_major", "key_clarity"]

    dynamics = [
        "rms_db_mean",
        "rms_db_std",
        "rms_db_p10",
        "rms_db_p50",
        "rms_db_p90",
        "dynamic_range_db",
        "loudness_change_std",
        "crest_factor_db",
    ]
    return {"timbre": timbre, "rhythm": rhythm, "harmony": harmony, "dynamics": dynamics}


FEATURE_NAMES: dict[str, list[str]] = _names()
FEATURE_DIMS: dict[str, int] = {group: len(names) for group, names in FEATURE_NAMES.items()}


@dataclass
class AudioFeatures:
    groups: dict[str, np.ndarray]  # group -> float32 vector of FEATURE_DIMS[group]
    raw: dict[str, Any] = field(default_factory=dict)  # human-readable values for display
    version: int = FEATURE_VERSION


@dataclass
class _WindowAnalysis:
    timbre: np.ndarray
    rhythm: np.ndarray
    dynamics: np.ndarray
    chroma: np.ndarray  # 12 x frames, unrotated (C..B)
    tempo: float


# ----------------------------------------------------------------- public API


def extract_features(windows: Sequence[np.ndarray], sr: int) -> AudioFeatures:
    """Analyse one or more windows of the same track and average them."""
    if not windows:
        raise AudioTooShortError("no audio windows to analyse")
    for y in windows:
        if y.size / sr < MIN_SECONDS:
            raise AudioTooShortError(
                f"need at least {MIN_SECONDS:.0f} s of audio per window, got {y.size / sr:.1f} s"
            )

    analyses = [_analyse_window(np.ascontiguousarray(y, dtype=np.float32), sr) for y in windows]

    # Key is estimated ONCE over all windows, so every window is rotated consistently
    all_chroma = np.concatenate([a.chroma for a in analyses], axis=1)
    chroma_mean = all_chroma.mean(axis=1)
    key = estimate_key(chroma_mean)
    harmony = [_harmony(a.chroma, key) for a in analyses]

    groups = {
        "timbre": np.mean([a.timbre for a in analyses], axis=0),
        "rhythm": np.mean([a.rhythm for a in analyses], axis=0),
        "harmony": np.mean(harmony, axis=0),
        "dynamics": np.mean([a.dynamics for a in analyses], axis=0),
    }
    groups = {g: _finite(v, g) for g, v in groups.items()}

    raw = {
        "tempo_bpm": round(float(np.median([a.tempo for a in analyses])), 1),
        "key": key.name,
        "key_tonic": PITCH_CLASSES[key.tonic],
        "mode": key.mode,
        "key_clarity": round(key.clarity, 3),
        "chroma_mean": [round(float(v), 4) for v in chroma_mean],  # unrotated, C..B
        "dynamic_range_db": round(float(groups["dynamics"][5]), 1),
        "n_windows": len(windows),
        "seconds_analysed": round(sum(y.size for y in windows) / sr, 1),
        "feature_version": FEATURE_VERSION,
    }
    return AudioFeatures(groups=groups, raw=raw)


# ------------------------------------------------------------------ internals


def _analyse_window(y: np.ndarray, sr: int) -> _WindowAnalysis:
    # One STFT shared by all spectral features
    magnitude = np.abs(librosa.stft(y, n_fft=N_FFT, hop_length=HOP))
    mel = librosa.feature.melspectrogram(S=magnitude**2, sr=sr, n_mels=N_MELS)
    log_mel = librosa.power_to_db(mel, ref=1.0, amin=1e-10, top_db=80.0)

    timbre = _timbre(y, sr, magnitude, log_mel)
    rhythm, tempo = _rhythm(y, sr, log_mel)
    dynamics = _dynamics(y)
    with warnings.catch_warnings():  # silent windows: nothing to estimate tuning from
        warnings.filterwarnings("ignore", message="Trying to estimate tuning from empty")
        chroma = librosa.feature.chroma_cqt(y=y, sr=sr, hop_length=HOP)
    return _WindowAnalysis(timbre, rhythm, dynamics, chroma, tempo)


def _mean_std(x: np.ndarray) -> list[float]:
    return [float(np.mean(x)), float(np.std(x))]


def _timbre(y: np.ndarray, sr: int, magnitude: np.ndarray, log_mel: np.ndarray) -> np.ndarray:
    mfcc = librosa.feature.mfcc(S=log_mel, n_mfcc=N_MFCC)
    centroid = librosa.feature.spectral_centroid(S=magnitude, sr=sr)
    bandwidth = librosa.feature.spectral_bandwidth(S=magnitude, sr=sr)
    rolloff = librosa.feature.spectral_rolloff(S=magnitude, sr=sr, roll_percent=0.85)
    contrast = librosa.feature.spectral_contrast(S=magnitude, sr=sr, n_bands=N_CONTRAST_BANDS)
    zcr = librosa.feature.zero_crossing_rate(y, frame_length=N_FFT, hop_length=HOP)

    values = [*mfcc.mean(axis=1), *mfcc.std(axis=1)]
    for feat in (centroid, bandwidth, rolloff):
        values += _mean_std(feat)
    values += [*contrast.mean(axis=1), *_mean_std(zcr)]
    return np.asarray(values, dtype=np.float32)


def _tempogram_bands(onset_env: np.ndarray, sr: int) -> np.ndarray:
    """Average autocorrelation tempogram, pooled into log-spaced BPM bands."""
    tempogram = librosa.feature.tempogram(onset_envelope=onset_env, sr=sr, hop_length=HOP)
    profile = tempogram.mean(axis=1)  # strength of each lag, averaged over time
    bpms = librosa.tempo_frequencies(tempogram.shape[0], sr=sr, hop_length=HOP)
    edges = np.geomspace(*TEMPOGRAM_BPM_RANGE, num=TEMPOGRAM_BANDS + 1)
    bands = np.zeros(TEMPOGRAM_BANDS, dtype=np.float32)
    for i in range(TEMPOGRAM_BANDS):
        in_band = (bpms >= edges[i]) & (bpms < edges[i + 1])
        if in_band.any():
            bands[i] = profile[in_band].mean()
    return bands


def _rhythm(y: np.ndarray, sr: int, log_mel: np.ndarray) -> tuple[np.ndarray, float]:
    onset_env = librosa.onset.onset_strength(S=log_mel, sr=sr)
    tempo = float(librosa.feature.tempo(onset_envelope=onset_env, sr=sr, hop_length=HOP)[0])
    _, beats = librosa.beat.beat_track(
        onset_envelope=onset_env, sr=sr, hop_length=HOP, bpm=tempo, units="time"
    )
    intervals = np.diff(beats)
    beat_cv = float(intervals.std() / intervals.mean()) if intervals.size >= 2 else 0.0
    onsets = librosa.onset.onset_detect(onset_envelope=onset_env, sr=sr, hop_length=HOP)
    onset_rate = len(onsets) / (y.size / sr)

    values = [tempo, *_mean_std(onset_env), onset_rate, beat_cv]
    values += list(_tempogram_bands(onset_env, sr))
    return np.asarray(values, dtype=np.float32), tempo


def _dynamics(y: np.ndarray) -> np.ndarray:
    rms = librosa.feature.rms(y=y, frame_length=N_FFT, hop_length=HOP)[0]
    rms_db = librosa.amplitude_to_db(rms, ref=1.0, amin=_AMIN, top_db=None)
    p5, p10, p50, p90, p95 = np.percentile(rms_db, [5, 10, 50, 90, 95])
    peak_db = 20 * np.log10(max(float(np.max(np.abs(y))), _AMIN))
    overall_rms_db = 20 * np.log10(max(float(np.sqrt(np.mean(y**2))), _AMIN))
    values = [
        rms_db.mean(),
        rms_db.std(),
        p10,
        p50,
        p90,
        p95 - p5,  # dynamic range
        np.std(np.diff(rms_db)) if rms_db.size > 1 else 0.0,  # how fast loudness changes
        peak_db - overall_rms_db,  # crest factor: punchy (high) vs squashed (low)
    ]
    return np.asarray(values, dtype=np.float32)


def _harmony(chroma: np.ndarray, key: Key) -> np.ndarray:
    # Rotate so the tonic is index 0: same progression in C or D -> same vector
    rotated = np.roll(chroma, -key.tonic, axis=0)
    tonnetz = librosa.feature.tonnetz(chroma=rotated)
    values = [*rotated.mean(axis=1), *rotated.std(axis=1)]
    values += [*tonnetz.mean(axis=1), *tonnetz.std(axis=1)]
    values += [1.0 if key.mode == "major" else 0.0, key.clarity]
    return np.asarray(values, dtype=np.float32)


def _finite(vector: np.ndarray, group: str) -> np.ndarray:
    """Final guard: one NaN would poison every distance in kNN."""
    vector = np.asarray(vector, dtype=np.float32)
    if vector.shape != (FEATURE_DIMS[group],):
        raise AssertionError(f"{group}: expected {FEATURE_DIMS[group]} dims, got {vector.shape}")
    return np.nan_to_num(vector, nan=0.0, posinf=0.0, neginf=0.0)
