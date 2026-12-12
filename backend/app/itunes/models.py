"""Validated track metadata parsed from iTunes Search/Lookup results.

Apple returns ~30 fields per result; we keep only what the app uses and
rename them to our conventions. Anything without a preview can't be analysed,
so ``from_api`` returns None for it.
"""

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
        )
