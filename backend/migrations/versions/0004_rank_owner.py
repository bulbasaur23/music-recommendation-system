"""tracks.ranked_for_artist_id: whose top list ranked a song (joint credits, Task 8b)

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-15

A joint song ("Eslabon Armado & Peso Pluma") is filed under the first-credited
artist's id but can be in a co-artist's top list; eviction protection for famous
artists' top 10 needs to know whose list it is. Hand-written; tests/test_db_schema.py
checks it matches app/db/models.py.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("tracks", sa.Column("ranked_for_artist_id", sa.BigInteger(), nullable=True))
    op.create_index(op.f("ix_tracks_ranked_for_artist_id"), "tracks", ["ranked_for_artist_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_tracks_ranked_for_artist_id"), table_name="tracks")
    op.drop_column("tracks", "ranked_for_artist_id")
