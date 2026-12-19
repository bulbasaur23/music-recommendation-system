"""Helpers for the API tests (Task 9): store songs and make them searchable/indexed."""

import numpy as np

from app.audio.analyze import GROUP_DIMS
from app.audio.features import FEATURE_VERSION
from app.db.models import Track, TrackFeatures

# What an analysis stores in track_features.raw (the parts the profile reads)
RAW_SAMPLE = {
    "tempo_bpm": 120.0,
    "key": "G major",
    "mode": "major",
    "key_clarity": 0.71,
    "chroma_mean": [0.9, 0.1, 0.5, 0.1, 0.6, 0.3, 0.2, 0.8, 0.1, 0.4, 0.1, 0.5],
    "genre_top3": [["Pop", 0.61], ["Rock", 0.22], ["Dance", 0.07]],
    "seconds_analysed": 30.0,
}


def store_song(
    sessions,
    n: int,
    title: str,
    artist: str = "Artist",
    version: int = FEATURE_VERSION,
    raw: dict | None = None,
    **cols,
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
        s.add(
            TrackFeatures(
                track_id=track.id,
                feature_version=version,
                raw=RAW_SAMPLE if raw is None else raw,
                **vectors,
            )
        )
        s.commit()
        return track.id


def reload_index(api) -> None:
    api.app.state.services.index.load()
