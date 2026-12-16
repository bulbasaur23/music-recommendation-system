"""The catalog's rules, for songs visitors ask for (Task 9).

The crawl only stores English-language originals (Task 8b). A visitor can search for
anything, so a song is checked before it's stored: it breaks the rules if the crawl
would reject it (live/remix/karaoke..., too short, non-Latin script, from a live album
or a compilation) or if its genre
is one the crawl doesn't read. Such songs are still analysed and recommended from,
just not stored.
"""

import unicodedata

from app.itunes.genres import NON_ENGLISH_GENRE_NAMES
from app.itunes.models import ItunesTrack
from app.worker.originals import album_is_original, track_rejection


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text)
    return " ".join(
        "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().split()
    )


def catalog_rejection(track: ItunesTrack, min_seconds: int) -> str | None:
    """Why the catalog wouldn't store this song, or None if it would."""
    reason = track_rejection(track, None, min_seconds)
    if reason is not None:
        return reason
    if track.album and not album_is_original(track.album):  # live albums, compilations
        return "album"
    if track.itunes_genre and _fold(track.itunes_genre) in NON_ENGLISH_GENRE_NAMES:
        return "genre"
    return None
