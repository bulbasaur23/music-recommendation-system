"""track_map: each song's place on the 2D song map (Task 10)

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-17

The worker lays the catalog out in 2D (t-SNE over the recommender's own space) after
every crawl and eviction, and stores each song's position and its top recommendation.
A deleted song takes its row with it; songs that pointed at it get NULL, never a
dangling id. Hand-written; tests/test_db_schema.py checks it matches app/db/models.py.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "track_map",
        sa.Column("track_id", sa.BigInteger(), nullable=False),
        sa.Column("feature_version", sa.Integer(), nullable=False),
        sa.Column("x", sa.Float(), nullable=False),
        sa.Column("y", sa.Float(), nullable=False),
        sa.Column("nearest_track_id", sa.BigInteger(), nullable=True),
        sa.Column("computed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("feature_version > 0", name=op.f("ck_track_map_version_positive")),
        sa.ForeignKeyConstraint(
            ["track_id"],
            ["tracks.id"],
            name=op.f("fk_track_map_track_id_tracks"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["nearest_track_id"],
            ["tracks.id"],
            name=op.f("fk_track_map_nearest_track_id_tracks"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("track_id", name=op.f("pk_track_map")),
    )


def downgrade() -> None:
    op.drop_table("track_map")
