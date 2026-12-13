"""File -> features: probe once, plan windows, decode only those windows, extract.

Each window is decoded twice by ffmpeg (seeking straight to it): at 22,050 Hz for
librosa and at 48 kHz for CLAP, whose feature extractor rejects other rates.
"""

from pathlib import Path

from app.audio.clap import CLAP_DIM, CLAP_SAMPLE_RATE, GENRE_DIM, ClapEmbedder
from app.audio.features import FEATURE_DIMS, AudioFeatures, extract_features
from app.audio.loading import SAMPLE_RATE, decode, probe
from app.audio.windowing import plan_windows

# Every feature group and its size: the four librosa groups + the two CLAP groups
GROUP_DIMS: dict[str, int] = {**FEATURE_DIMS, "genre": GENRE_DIM, "clap": CLAP_DIM}


def analyze_file(
    path: str | Path,
    max_windows: int = 4,
    embedder: ClapEmbedder | None = None,
) -> AudioFeatures:
    info = probe(path)  # once: duration plans the windows, channels drive the downmix
    windows = plan_windows(info.duration, max_windows=max_windows)

    samples = [decode(path, SAMPLE_RATE, w.offset, w.duration, info.channels) for w in windows]
    features = extract_features(samples, SAMPLE_RATE)
    features.raw["track_seconds"] = round(info.duration, 1)
    features.raw["window_offsets"] = [w.offset for w in windows]

    if embedder is not None:
        clap_windows = [
            decode(path, CLAP_SAMPLE_RATE, w.offset, w.duration, info.channels) for w in windows
        ]
        result = embedder.analyze(clap_windows)
        features.groups["clap"] = result.embedding
        features.groups["genre"] = result.genre_probs
        features.raw["genre_top3"] = result.top_genres(3)
        features.raw["clap_chunks"] = result.n_chunks
    return features
