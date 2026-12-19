"""Response models of the song endpoints (Task 9) and the song map (Task 10)."""

from datetime import datetime

from pydantic import BaseModel


class MapPoint(BaseModel):
    x: float  # 0..1, left to right
    y: float  # 0..1, top to bottom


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
    map: MapPoint | None = (
        None  # None: not laid out yet (stored since the last layout) or iTunes-only
    )


class SearchOut(BaseModel):
    catalog: list[SongOut]
    itunes: list[SongOut]


class AnalyzeOut(BaseModel):
    """Exactly one of `track_id` (stored) and `analysis_id` (kept in memory) is set."""

    track_id: int | None
    analysis_id: str | None
    song: SongOut | None  # None for an upload
    stored: bool


class TraitOut(BaseModel):
    """One measured trait and where it sits in the catalog (the comparison sheet's radar)."""

    name: str  # tempo, brightness, loudness, loudness_range, beat_strength, key_clarity
    label: str
    unit: str  # "BPM", "Hz", "dB" or "" (unitless)
    value: float
    percentile: int | None  # 0..100: catalog songs below, ties counted half; None: empty catalog


class GenreScore(BaseModel):
    name: str
    score: float  # CLAP's 0..1 fit for this genre label


class ProfileOut(BaseModel):
    """What the analysis measured in one song, for the comparison sheet."""

    traits: list[TraitOut]  # six, always in the same order
    chroma: list[float]  # how strongly each pitch class sounds, C to B (12), or [] if unknown
    key: str | None  # e.g. "G major"
    genres: list[GenreScore]  # top 3, best first, or [] if unknown
    seconds_analysed: float | None


class RecommendationOut(BaseModel):
    song: SongOut
    score: float
    breakdown: dict[str, float]
    profile: ProfileOut | None = None


class RecommendationsOut(BaseModel):
    results: list[RecommendationOut]
    groups: list[str]
    query: SongOut | None = None  # the catalog song asked about (None for an analysis)
    query_profile: ProfileOut | None = None  # the song asked about: catalog song or analysis
    # The layout the songs' map points come from (None: no layout yet). A page holding an
    # older /api/map fetches it again, so the points and the map line up.
    map_computed_at: datetime | None = None


class MapSongs(BaseModel):
    """One list per field, same order (a column layout: about half the size of a list
    of objects for 3,000 songs, because the keys aren't repeated)."""

    id: list[int]
    x: list[float]
    y: list[float]
    nearest: list[int | None]  # the song's top recommendation (all switches on), if any
    title: list[str]
    artist: list[str]
    artwork_url: list[str | None]
    itunes_genre: list[str | None]
    tour: list[bool]  # the hero's tour visits these: famous artists' top 10 and charting songs


class MapOut(BaseModel):
    total: int  # songs in the catalog (the map sends a sample of at most map_sample_size)
    computed_at: datetime | None  # None: no layout yet
    songs: MapSongs
