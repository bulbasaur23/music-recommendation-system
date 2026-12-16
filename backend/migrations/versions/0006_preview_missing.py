"""tracks.preview_missing_at: iTunes no longer has a working preview (Task 9)

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-16

The preview-refresh endpoint checks a stored preview link only when the player fails;
if iTunes no longer has the song, the song is marked instead of deleted (it can still
be recommended, the page just shows no player). Hand-written; tests/test_db_schema.py
checks it matches app/db/models.py.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "tracks", sa.Column("preview_missing_at", sa.DateTime(timezone=True), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("tracks", "preview_missing_at")
