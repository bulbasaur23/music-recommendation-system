"""Helpers for the API tests (Task 9): store songs and make them searchable/indexed."""

import numpy as np

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_VERSION
from app.db.models import Track, TrackFeatures


def store_song(
    sessions, n: int, title: str, artist: str = "Artist", version: int = FEATURE_VERSION, **cols
) -> int:
    """A catalog song with random features; returns its track id."""
    rng = np.random.default_rng(n)
    with sessions() as s:
        track = Track(
            itunes_track_id=700_000 + n,
            title=title,
            artist=artist,
            album="Album",
            itunes_genre="Pop",
            preview_url=f"https://audio-ssl.itunes.apple.com/previews/{n}.m4a",
            artwork_url="https://is1-ssl.mzstatic.com/image/thumb/a/600x600bb.jpg",
            track_view_url="https://music.apple.com/us/album/x?i=1",
            source="worker",
            **cols,
        )
        s.add(track)
        s.flush()
        vectors = {g: (rng.standard_normal(d) * 10 + 50).tolist() for g, d in GROUP_DIMS.items()}
        s.add(TrackFeatures(track_id=track.id, feature_version=version, **vectors))
        s.commit()
        return track.id


def reload_index(api) -> None:
    api.app.state.services.index.load()
