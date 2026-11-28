"""Initial schema with pgvector HNSW and full-text search indexes

Revision ID: 001_initial_schema
Revises: 
Create Date: 2026-11-28 00:00:00.000000

"""
from alembic import op
import sqlalchemy as sa
from pgvector.sqlalchemy import Vector
from sqlalchemy.dialects.postgresql import JSONB

# revision identifiers, used by Alembic.
revision = "001_initial_schema"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Enable pgvector extension
    op.execute("CREATE EXTENSION IF NOT EXISTS vector")

    # Create tracks table
    op.create_table(
        "tracks",
        sa.Column("id", sa.String(36), primary_key=True, default=lambda: str(__import__("uuid").uuid4())),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("artist", sa.String(255), nullable=False),
        sa.Column("genre", sa.String(100), nullable=True),
        sa.Column("artwork_url", sa.Text(), nullable=True),
        sa.Column("preview_url", sa.Text(), nullable=True),
        sa.Column("source", sa.String(50), nullable=False),
        sa.Column("source_id", sa.String(100), nullable=True),
        sa.Column("duration_seconds", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )

    op.create_index("ix_tracks_title", "tracks", ["title"])
    op.create_index("ix_tracks_artist", "tracks", ["artist"])
    op.create_index("ix_tracks_genre", "tracks", ["genre"])

    # Full-text search index for hybrid search
    op.execute(
        """
        CREATE INDEX ix_tracks_search_vector
        ON tracks
        USING GIN (
            to_tsvector('english', coalesce(title, '') || ' ' || coalesce(artist, '') || ' ' || coalesce(genre, ''))
        );
        """
    )

    # Create track_embeddings table
    op.create_table(
        "track_embeddings",
        sa.Column("id", sa.String(36), primary_key=True, default=lambda: str(__import__("uuid").uuid4())),
        sa.Column("track_id", sa.String(36), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("embedding", Vector(512), nullable=False),
        sa.Column("characteristic_json", JSONB(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )

    op.create_index("ix_track_embeddings_track_id", "track_embeddings", ["track_id"])

    # HNSW index for cosine similarity search
    op.execute(
        """
        CREATE INDEX ix_track_embeddings_embedding_hnsw
        ON track_embeddings
        USING hnsw (embedding vector_cosine_ops)
        WITH (m = 16, ef_construction = 64);
        """
    )

    # Create audio_fingerprints table
    op.create_table(
        "audio_fingerprints",
        sa.Column("id", sa.String(36), primary_key=True, default=lambda: str(__import__("uuid").uuid4())),
        sa.Column("track_id", sa.String(36), sa.ForeignKey("tracks.id", ondelete="CASCADE"), nullable=False),
        sa.Column("fingerprint_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )

    op.create_index("ix_audio_fingerprints_track_id", "audio_fingerprints", ["track_id"])
    op.create_index("ix_audio_fingerprints_fingerprint_hash", "audio_fingerprints", ["fingerprint_hash"], unique=True)

    # Create search_queries table
    op.create_table(
        "search_queries",
        sa.Column("id", sa.String(36), primary_key=True, default=lambda: str(__import__("uuid").uuid4())),
        sa.Column("query_text", sa.Text(), nullable=False),
        sa.Column("query_type", sa.String(50), nullable=False),
        sa.Column("results_count", sa.Integer(), nullable=False, default=0),
        sa.Column("latency_ms", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False),
    )

    # Create rate_limits table
    op.create_table(
        "rate_limits",
        sa.Column("id", sa.String(36), primary_key=True, default=lambda: str(__import__("uuid").uuid4())),
        sa.Column("identifier", sa.String(255), nullable=False),
        sa.Column("endpoint", sa.String(100), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, default=0),
        sa.Column("window_start", sa.DateTime(), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), server_default=sa.func.now(), onupdate=sa.func.now(), nullable=False),
    )

    op.create_index("ix_rate_limits_identifier", "rate_limits", ["identifier"])


def downgrade() -> None:
    op.drop_table("rate_limits")
    op.drop_table("search_queries")
    op.drop_table("audio_fingerprints")
    op.drop_table("track_embeddings")
    op.drop_table("tracks")
    op.execute("DROP EXTENSION IF EXISTS vector")