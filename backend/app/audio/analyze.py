"""File -> features: probe duration, plan windows, decode only those windows, extract."""

from pathlib import Path

from app.audio.features import AudioFeatures, extract_features
from app.audio.loading import SAMPLE_RATE, decode, probe
from app.audio.windowing import plan_windows


def analyze_file(path: str | Path, max_windows: int = 4) -> AudioFeatures:
    info = probe(path)  # once: duration plans the windows, channels drive the downmix
    duration = info.duration
    windows = plan_windows(duration, max_windows=max_windows)
    samples = [decode(path, SAMPLE_RATE, w.offset, w.duration, info.channels) for w in windows]
    features = extract_features(samples, SAMPLE_RATE)
    features.raw["track_seconds"] = round(duration, 1)
    features.raw["window_offsets"] = [w.offset for w in windows]
    return features
