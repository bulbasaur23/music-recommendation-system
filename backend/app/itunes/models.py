"""Validated track metadata parsed from iTunes Search/Lookup results.

Apple returns ~30 fields per result; we keep only what the app uses and
rename them to our conventions. Anything without a preview can't be analysed,
so ``from_api`` returns None for it. Albums (``entity=album`` lookups, Task 8b)
are parsed into ``ItunesAlbum``.
"""

from datetime import date
from typing import Any

from pydantic import BaseModel, HttpUrl

ARTWORK_SIZE = "600x600bb"


class ItunesTrack(BaseModel):
    itunes_track_id: int
    title: str
    artist: str
    album: str | None = None
    itunes_genre: str | None = None
    duration_ms: int | None = None
    preview_url: HttpUrl
    artwork_url: HttpUrl | None = None
    track_view_url: HttpUrl | None = None
    # Task 8b: who made it and when (None when Apple leaves a field out)
    artist_id: int | None = None
    release_date: date | None = None
    collection_id: int | None = None

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> "ItunesTrack | None":
        """Parse one search/lookup result; None if it isn't a playable song."""
        if raw.get("wrapperType") != "track" or raw.get("kind") != "song":
            return None
        if not raw.get("previewUrl") or not raw.get("trackId"):
            return None
        artwork = raw.get("artworkUrl100")
        return cls(
            itunes_track_id=raw["trackId"],
            title=raw.get("trackName") or "Unknown title",
            artist=raw.get("artistName") or "Unknown artist",
            album=raw.get("collectionName"),
            itunes_genre=raw.get("primaryGenreName"),
            duration_ms=raw.get("trackTimeMillis"),
            preview_url=raw["previewUrl"],
            # 100x100 thumbnails look blurry; the CDN serves any size by URL
            artwork_url=artwork.replace("100x100bb", ARTWORK_SIZE) if artwork else None,
            track_view_url=raw.get("trackViewUrl"),
            artist_id=raw.get("artistId") or None,
            release_date=parse_release_date(raw.get("releaseDate")),
            collection_id=raw.get("collectionId") or None,
        )


class ItunesAlbum(BaseModel):
    """One album or single from an ``entity=album`` lookup (newest first with sort=recent)."""

    collection_id: int
    name: str
    artist_id: int
    release_date: date | None = None
    track_count: int | None = None

    @classmethod
    def from_api(cls, raw: dict[str, Any]) -> "ItunesAlbum | None":
        """Parse one lookup result; None for artist/track rows or rows missing ids."""
        if raw.get("wrapperType") != "collection":
            return None
        if not raw.get("collectionId") or not raw.get("artistId"):
            return None
        return cls(
            collection_id=raw["collectionId"],
            name=raw.get("collectionName") or "Unknown album",
            artist_id=raw["artistId"],
            release_date=parse_release_date(raw.get("releaseDate")),
            track_count=raw.get("trackCount"),
        )


def parse_release_date(value: object) -> date | None:
    """Apple sends "2022-09-09T07:00:00Z"; a missing or malformed date is None
    (and None is never treated as "new")."""
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return date.fromisoformat(value[:10])
    except ValueError:
        return None
