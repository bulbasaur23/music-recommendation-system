"""ORM models: tables <-> Python classes.

    tracks (1) ───< track_features (one row per feature_version)
    feature_stats   catalog mean/std per (feature_version, group), used for z-scores
    ingest_runs     log of every crawl / ingest run
    failed_ingests  tracks that failed, retried with exponential backoff (Task 7)
    artists         every artist the crawl knows: famous flag, release/back-catalog checks (8b)
    evicted_tracks  songs removed to stay under the catalog cap, with when (8b)

The schema itself is created by Alembic migrations (``migrations/versions``);
these classes must match it, which ``tests/test_db_schema.py`` checks.
"""

from datetime import date, datetime
from typing import Any

from pgvector.sqlalchemy import HALFVEC, VECTOR
from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
    SmallInteger,
    Text,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

TRACK_SOURCES = ("worker", "on_demand")
INGEST_TRIGGERS = ("cron", "manual", "on_demand")
INGEST_STATUSES = ("running", "succeeded", "failed")

# The feature groups. Each one is stored as its own vector column, so the
# on/off filters can include or exclude a group at query time.
FEATURE_GROUPS = ("timbre", "rhythm", "harmony", "dynamics", "genre", "clap")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class Track(Base):
    __tablename__ = "tracks"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    itunes_track_id: Mapped[int] = mapped_column(BigInteger, unique=True)
    title: Mapped[str] = mapped_column(Text)
    artist: Mapped[str] = mapped_column(Text)
    album: Mapped[str | None] = mapped_column(Text)
    itunes_genre: Mapped[str | None] = mapped_column(Text)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    preview_url: Mapped[str] = mapped_column(Text)
    artwork_url: Mapped[str | None] = mapped_column(Text)
    track_view_url: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Task 8b: catalog growth and retention. No FK to artists: a track may be
    # stored before its artist row exists (on-demand adds, the one-time backfill).
    itunes_artist_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    release_date: Mapped[date | None] = mapped_column(Date)
    last_charted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # 1 = the artist's most popular original (Apple's order); NULL = not in the top list
    artist_rank: Mapped[int | None] = mapped_column(SmallInteger)
    # Whose top list gave that rank: a joint song is filed under the first-credited
    # artist (itunes_artist_id) but can be in a co-artist's top list (Task 8b).
    ranked_for_artist_id: Mapped[int | None] = mapped_column(BigInteger, index=True)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # Task 9
    # Set when iTunes no longer has a working preview for the song (Task 9)
    preview_missing_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    features: Mapped[list["TrackFeatures"]] = relationship(
        back_populates="track", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (
        CheckConstraint(_in("source", TRACK_SOURCES), name="source_valid"),
        CheckConstraint("artist_rank > 0", name="artist_rank_positive"),
    )

    def __repr__(self) -> str:
        return f"<Track {self.id} {self.artist!r} - {self.title!r}>"


# Trigram (pg_trgm) GIN index for typo-tolerant search over "title artist".
# The expression is labelled so its operator class can be declared in postgresql_ops.
Index(
    "ix_tracks_search_trgm",
    func.lower(Track.title + " " + Track.artist).label("search_text"),
    postgresql_using="gin",
    postgresql_ops={"search_text": "gin_trgm_ops"},
)


class TrackFeatures(Base):
    __tablename__ = "track_features"

    track_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True
    )
    feature_version: Mapped[int] = mapped_column(Integer, primary_key=True)

    # Dimensionless `vector` columns: sizes are fixed by the extractor (Tasks 4-5)
    # and validated in app code. Search runs in numpy, so no ANN index is needed.
    timbre: Mapped[list[float]] = mapped_column(VECTOR())
    rhythm: Mapped[list[float]] = mapped_column(VECTOR())
    harmony: Mapped[list[float]] = mapped_column(VECTOR())
    dynamics: Mapped[list[float]] = mapped_column(VECTOR())
    genre: Mapped[list[float]] = mapped_column(VECTOR())
    # 16-bit floats (Task 8c): ~1 KB/song saved, rankings unchanged; the small groups
    # keep float32 (values outside float16's comfortable range)
    clap: Mapped[list[float]] = mapped_column(HALFVEC())

    # Human-readable values (tempo, key, genre label...) for display and debugging
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    track: Mapped[Track] = relationship(back_populates="features")

    __table_args__ = (CheckConstraint("feature_version > 0", name="version_positive"),)


class FeatureStats(Base):
    """Catalog-wide mean/std of each raw feature, used to z-score new vectors."""

    __tablename__ = "feature_stats"

    feature_version: Mapped[int] = mapped_column(Integer, primary_key=True)
    group_name: Mapped[str] = mapped_column(Text, primary_key=True)
    mean: Mapped[list[float]] = mapped_column(ARRAY(Float))
    std: Mapped[list[float]] = mapped_column(ARRAY(Float))
    n_tracks: Mapped[int] = mapped_column(Integer)
    computed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    __table_args__ = (
        CheckConstraint(_in("group_name", FEATURE_GROUPS), name="group_valid"),
        CheckConstraint("cardinality(mean) = cardinality(std)", name="mean_std_same_len"),
    )


class FailedIngest(Base):
    """Memory of tracks that failed to ingest, so a crawl doesn't retry them every run.

    Exponential backoff: each failure pushes `next_retry_at` further out (1, 2, 4 ...
    days, capped). A later success deletes the row in the same transaction that
    stores the features. Not a foreign key: a failed track has no `tracks` row.
    """

    __tablename__ = "failed_ingests"

    itunes_track_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    attempts: Mapped[int] = mapped_column(Integer, server_default=text("1"))
    last_error: Mapped[str] = mapped_column(Text)
    first_failed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    last_failed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    next_retry_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    __table_args__ = (CheckConstraint("attempts > 0", name="attempts_positive"),)


class IngestRun(Base):
    __tablename__ = "ingest_runs"

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    trigger: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text, server_default=text("'running'"))
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    tracks_added: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    tracks_skipped: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    tracks_failed: Mapped[int] = mapped_column(Integer, server_default=text("0"))
    error: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (
        CheckConstraint(_in("trigger", INGEST_TRIGGERS), name="trigger_valid"),
        CheckConstraint(_in("status", INGEST_STATUSES), name="status_valid"),
    )


class Artist(Base):
    """An artist the crawl follows: new releases and a back-catalog top list (Task 8b).

    `famous` comes from the curated list (`app/itunes/famous_artists.py`): famous
    artists are checked daily, get a top 50 instead of a top 10, and their top 10
    are never evicted. `next_check_at` schedules the new-release check;
    `backfill_checked_at` the (monthly) back-catalog check.
    """

    __tablename__ = "artists"

    itunes_artist_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    genre: Mapped[str | None] = mapped_column(Text)
    famous: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    newest_release_date: Mapped[date | None] = mapped_column(Date)
    next_check_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    backfill_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class EvictedTrack(Base):
    """Songs evicted to stay under the catalog cap. The back-catalog planner skips
    them for a cooldown so a song is not evicted and re-added in a loop."""

    __tablename__ = "evicted_tracks"

    itunes_track_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    evicted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TrackMap(Base):
    """Each song's place on the 2D song map (Task 10), computed by the worker.

    x, y are in [0, 1]: a t-SNE layout of the same space the recommender scores in,
    aligned to the previous layout so songs don't jump between runs. nearest_track_id
    is the song's top recommendation with every switch on (the line the map draws).
    """

    __tablename__ = "track_map"

    track_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("tracks.id", ondelete="CASCADE"), primary_key=True
    )
    feature_version: Mapped[int] = mapped_column(Integer)
    x: Mapped[float] = mapped_column(Float)
    y: Mapped[float] = mapped_column(Float)
    nearest_track_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("tracks.id", ondelete="SET NULL")
    )
    computed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # The part weights it was laid out with (similarity.index.SCORING); NULL = before Task 12
    scoring: Mapped[str | None] = mapped_column(Text)

    __table_args__ = (CheckConstraint("feature_version > 0", name="version_positive"),)
