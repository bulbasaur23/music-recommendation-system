"""Fakes for ingestion tests: iTunes tracks, features, downloads and analysis."""

from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from pathlib import Path

import numpy as np

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_VERSION, AudioFeatures
from app.itunes.models import ItunesAlbum, ItunesTrack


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
    """Records downloads; `fail` maps a preview file name to the error to raise.

    Artist/album lookups (Task 8b) read `albums_by_artist` (newest first),
    `tracks_by_album` and `top_by_artist` (popularity order); each call counts one
    request in `api_calls` per batch, like the real client. `artist_errors` makes
    those lookups raise.
    """

    batch_size = 50

    def __init__(self, catalog: dict[int, ItunesTrack] | None = None) -> None:
        self.catalog = catalog or {}
        self.albums_by_artist: dict[int, list[ItunesAlbum]] = {}
        self.tracks_by_album: dict[int, list[ItunesTrack]] = {}
        self.top_by_artist: dict[int, list[ItunesTrack]] = {}
        self.album_track_calls: list[list[int]] = []
        self.artist_errors: Exception | None = None
        self.api_calls = 0
        self.fail: dict[str, Exception] = {}
        self.downloads: list[str] = []
        self.lookups: list[int] = []
        self.during_download = None  # optional hook, runs while the "file" exists
        self.search_results: list[ItunesTrack] = []  # what search() returns (Task 9)
        self.search_error: Exception | None = None
        self.searches: list[str] = []
        self.dead_previews: set[str] = set()  # preview URLs Apple no longer serves
        self.preview_checks: list[str] = []
        self.preview_check_error: Exception | None = None

    def preview_is_live(self, url: str) -> bool:
        self.preview_checks.append(url)
        if self.preview_check_error:
            raise self.preview_check_error
        return url not in self.dead_previews

    def search(self, term: str, limit: int = 10) -> list[ItunesTrack]:
        self.searches.append(term)
        self.api_calls += 1
        if self.search_error:
            raise self.search_error
        return self.search_results[:limit]

    def _batches(self, ids: Iterable[int]) -> Iterator[list[int]]:
        unique = list(dict.fromkeys(ids))
        for start in range(0, len(unique), self.batch_size):
            self.api_calls += 1
            if self.artist_errors:
                raise self.artist_errors
            yield unique[start : start + self.batch_size]

    def artist_albums(
        self, artist_ids: Iterable[int], per_artist: int = 5
    ) -> dict[int, list[ItunesAlbum]]:
        out: dict[int, list[ItunesAlbum]] = {}
        for batch in self._batches(artist_ids):
            for artist_id in batch:
                if found := self.albums_by_artist.get(artist_id, [])[:per_artist]:
                    out[artist_id] = found
        return out

    def album_tracks(self, collection_ids: Iterable[int]) -> list[ItunesTrack]:
        out: list[ItunesTrack] = []
        for batch in self._batches(collection_ids):
            self.album_track_calls.append(batch)
            for collection_id in batch:
                out.extend(self.tracks_by_album.get(collection_id, []))
        return out

    def artist_top_songs(
        self, artist_ids: Iterable[int], per_artist: int
    ) -> dict[int, list[ItunesTrack]]:
        out: dict[int, list[ItunesTrack]] = {}
        for batch in self._batches(artist_ids):
            for artist_id in batch:
                if found := self.top_by_artist.get(artist_id, [])[:per_artist]:
                    out[artist_id] = found
        return out

    def lookup(self, track_ids: Iterable[int]) -> list[ItunesTrack]:
        self.api_calls += 1
        return [self.catalog[i] for i in dict.fromkeys(track_ids) if i in self.catalog]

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
