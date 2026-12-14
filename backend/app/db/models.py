"""ORM models: tables <-> Python classes.

    tracks (1) ───< track_features (one row per feature_version)
    feature_stats   catalog mean/std per (feature_version, group), used for z-scores
    ingest_runs     log of every crawl / ingest run
    failed_ingests  tracks that failed, retried with exponential backoff (Task 7)

The schema itself is created by Alembic migrations (``migrations/versions``);
these classes must match it, which ``tests/test_db_schema.py`` checks.
"""

from datetime import datetime
from typing import Any

from pgvector.sqlalchemy import VECTOR
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Identity,
    Index,
    Integer,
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

    features: Mapped[list["TrackFeatures"]] = relationship(
        back_populates="track", cascade="all, delete-orphan", passive_deletes=True
    )

    __table_args__ = (CheckConstraint(_in("source", TRACK_SOURCES), name="source_valid"),)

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
    clap: Mapped[list[float]] = mapped_column(VECTOR())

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
