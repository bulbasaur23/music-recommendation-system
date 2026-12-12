"""Real iTunes preview -> features (network + ffmpeg). Skipped by default (-m slow)."""

import time

import numpy as np
import pytest

from app.audio.analyze import analyze_file
from app.audio.features import FEATURE_DIMS
from app.itunes.client import ItunesClient

pytestmark = pytest.mark.slow


def test_real_preview_end_to_end():
    with ItunesClient() as itunes:
        track = itunes.search("bohemian rhapsody queen", limit=3)[0]
        with itunes.download_preview(str(track.preview_url)) as path:
            start = time.perf_counter()
            features = analyze_file(path)
            elapsed = time.perf_counter() - start

    for group, vector in features.groups.items():
        assert vector.shape == (FEATURE_DIMS[group],)
        assert np.all(np.isfinite(vector))
    assert 40 <= features.raw["tempo_bpm"] <= 220
    assert features.raw["n_windows"] == 1  # a preview is ~30 s
    print(
        f"\n{track.artist} - {track.title}: {features.raw['key']}, "
        f"{features.raw['tempo_bpm']} BPM, analysed in {elapsed:.2f}s"
    )
