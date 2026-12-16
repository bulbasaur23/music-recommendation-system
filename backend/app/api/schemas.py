"""Response models of the song endpoints (Task 9)."""

from pydantic import BaseModel


class SongOut(BaseModel):
    track_id: int | None  # None: an iTunes song that isn't in the catalog
    itunes_track_id: int
    title: str
    artist: str
    album: str | None
    itunes_genre: str | None
    artwork_url: str | None
    preview_url: str | None  # None: iTunes no longer has a working preview
    track_view_url: str | None


class SearchOut(BaseModel):
    catalog: list[SongOut]
    itunes: list[SongOut]


class AnalyzeOut(BaseModel):
    """Exactly one of `track_id` (stored) and `analysis_id` (kept in memory) is set."""

    track_id: int | None
    analysis_id: str | None
    song: SongOut | None  # None for an upload
    stored: bool


class RecommendationOut(BaseModel):
    song: SongOut
    score: float
    breakdown: dict[str, float]


class RecommendationsOut(BaseModel):
    results: list[RecommendationOut]
    groups: list[str]


class PreviewOut(BaseModel):
    preview_url: str | None
