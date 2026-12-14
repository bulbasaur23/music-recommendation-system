"""Fakes for ingestion tests: iTunes tracks, features, downloads and analysis."""

from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_VERSION, AudioFeatures
from app.itunes.models import ItunesTrack


def itrack(n: int, **overrides) -> ItunesTrack:
    fields = {
        "itunes_track_id": 900_000 + n,
        "title": f"Song {n}",
        "artist": "Artist",
        "album": "Album",
        "itunes_genre": "Pop",
        "duration_ms": 200_000,
        "preview_url": f"https://audio-ssl.itunes.apple.com/previews/{n}.m4a",
        "artwork_url": "https://is1-ssl.mzstatic.com/image/thumb/a/600x600bb.jpg",
        "track_view_url": "https://music.apple.com/us/album/x?i=1",
    }
    return ItunesTrack(**(fields | overrides))


def fake_features(seed: int = 0, version: int = FEATURE_VERSION) -> AudioFeatures:
    rng = np.random.default_rng(seed)
    groups = {g: rng.standard_normal(dim).astype(np.float32) for g, dim in GROUP_DIMS.items()}
    return AudioFeatures(groups=groups, raw={"tempo_bpm": 120.0, "key": "C major"}, version=version)


class FakeItunes:
    """Records downloads; `fail` maps a preview file name to the error to raise."""

    def __init__(self, catalog: dict[int, ItunesTrack] | None = None) -> None:
        self.catalog = catalog or {}
        self.fail: dict[str, Exception] = {}
        self.downloads: list[str] = []
        self.lookups: list[int] = []
        self.during_download = None  # optional hook, runs while the "file" exists

    def lookup_one(self, track_id: int) -> ItunesTrack | None:
        self.lookups.append(track_id)
        return self.catalog.get(track_id)

    @contextmanager
    def download_preview(self, url: str) -> Iterator[Path]:
        self.downloads.append(url)
        name = url.rsplit("/", 1)[1]
        if name in self.fail:
            raise self.fail[name]
        if self.during_download:
            self.during_download()
        yield Path(name)


class FakeAnalyzer:
    """Returns deterministic features per file; `results` overrides per file name."""

    def __init__(self, version: int = FEATURE_VERSION) -> None:
        self.version = version
        self.results: dict[str, AudioFeatures | Exception] = {}
        self.calls: list[str] = []

    def __call__(self, path: Path) -> AudioFeatures:
        self.calls.append(path.name)
        result = self.results.get(path.name)
        if isinstance(result, Exception):
            raise result
        return result or fake_features(seed=len(self.calls), version=self.version)
