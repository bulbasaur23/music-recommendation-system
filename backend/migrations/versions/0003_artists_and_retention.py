"""artists, evicted_tracks and retention columns on tracks (catalog growth, Task 8b)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-15

Hand-written; tests/test_db_schema.py checks it matches app/db/models.py.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "artists",
        sa.Column("itunes_artist_id", sa.BigInteger(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("genre", sa.Text(), nullable=True),
        sa.Column("famous", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("newest_release_date", sa.Date(), nullable=True),
        sa.Column(
            "next_check_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("backfill_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("itunes_artist_id", name=op.f("pk_artists")),
    )
    op.create_table(
        "evicted_tracks",
        sa.Column("itunes_track_id", sa.BigInteger(), nullable=False),
        sa.Column(
            "evicted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("itunes_track_id", name=op.f("pk_evicted_tracks")),
    )
    # All nullable: adding them is a metadata-only change, no table rewrite.
    op.add_column("tracks", sa.Column("itunes_artist_id", sa.BigInteger(), nullable=True))
    op.add_column("tracks", sa.Column("release_date", sa.Date(), nullable=True))
    op.add_column("tracks", sa.Column("last_charted_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("tracks", sa.Column("artist_rank", sa.SmallInteger(), nullable=True))
    op.add_column("tracks", sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True))
    op.create_index(op.f("ix_tracks_itunes_artist_id"), "tracks", ["itunes_artist_id"])
    op.create_check_constraint(op.f("ck_tracks_artist_rank_positive"), "tracks", "artist_rank > 0")


def downgrade() -> None:
    op.drop_constraint(op.f("ck_tracks_artist_rank_positive"), "tracks", type_="check")
    op.drop_index(op.f("ix_tracks_itunes_artist_id"), table_name="tracks")
    for column in (
        "last_used_at",
        "artist_rank",
        "last_charted_at",
        "release_date",
        "itunes_artist_id",
    ):
        op.drop_column("tracks", column)
    op.drop_table("evicted_tracks")
    op.drop_table("artists")
