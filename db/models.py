"""SQLAlchemy models for the music recommendation catalog."""

import uuid
from datetime import datetime
from typing import Optional

from pgvector.sqlalchemy import Vector
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import relationship

from db.database import Base


class Track(Base):
    """Core track metadata (ingested from iTunes or uploaded by user)."""

    __tablename__ = "tracks"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    title = Column(String(255), nullable=False, index=True)
    artist = Column(String(255), nullable=False, index=True)
    genre = Column(String(100), nullable=True, index=True)
    artwork_url = Column(Text, nullable=True)
    preview_url = Column(Text, nullable=True)
    source = Column(String(50), nullable=False)  # "itunes", "upload"
    source_id = Column(String(100), nullable=True)  # iTunes trackId or upload hash
    duration_seconds = Column(Float, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    # Relationships
    embeddings = relationship("TrackEmbedding", back_populates="track", cascade="all, delete-orphan")
    fingerprints = relationship("AudioFingerprint", back_populates="track", cascade="all, delete-orphan")

    __table_args__ = (
        # Full-text search index for hybrid search (title + artist + genre)
        Index(
            "ix_tracks_search_vector",
            "to_tsvector('english', coalesce(title, '') || ' ' || coalesce(artist, '') || ' ' || coalesce(genre, '')),
            postgresql_using="gin",
        ),
    )


class TrackEmbedding(Base):
    """CLAP embedding vector and associated characteristic metadata."""

    __tablename__ = "track_embeddings"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    track_id = Column(String(36), ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False, index=True)
    embedding = Column(Vector(512), nullable=False)  # CLAP produces 512-dim vectors
    characteristic_json = Column(JSONB, nullable=True)  # timbre/harmony/dynamics/rhythm stats
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    track = relationship("Track", back_populates="embeddings")

    __table_args__ = (
        # HNSW index for approximate nearest-neighbor cosine search
        Index(
            "ix_track_embeddings_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_with={"m": 16, "ef_construction": 64},
            postgresql_opclass={"embedding": "vector_cosine_ops"},
        ),
    )


class AudioFingerprint(Base):
    """Audio fingerprint for deduplication (prevents duplicate embeddings)."""

    __tablename__ = "audio_fingerprints"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    track_id = Column(String(36), ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False, index=True)
    fingerprint_hash = Column(String(128), nullable=False, unique=True, index=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)

    track = relationship("Track", back_populates="fingerprints")


class SearchQuery(Base):
    """Log of search queries for analytics and caching insights."""

    __tablename__ = "search_queries"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    query_text = Column(Text, nullable=False)
    query_type = Column(String(50), nullable=False)  # "text", "audio", "hybrid"
    results_count = Column(Integer, nullable=False, default=0)
    latency_ms = Column(Float, nullable=True)
    created_at = Column(DateTime, server_default=func.now(), nullable=False)


class RateLimit(Base):
    """Rate-limit counters stored in PostgreSQL (Redis is primary, this is fallback/audit)."""

    __tablename__ = "rate_limits"

    id = Column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    identifier = Column(String(255), nullable=False, index=True)  # IP address or user ID
    endpoint = Column(String(100), nullable=False)
    count = Column(Integer, nullable=False, default=0)
    window_start = Column(DateTime, server_default=func.now(), nullable=False)
    updated_at = Column(DateTime, server_default=func.now(), onupdate=func.now(), nullable=False)