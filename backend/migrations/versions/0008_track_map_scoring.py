"""track_map.scoring: the part weights a map was laid out with (Task 12)

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-23

The map is drawn in the space the recommender scores in, so new weights make an old map
wrong. NULL = drawn before the weights existed. Nullable on purpose: the previous release
writes rows without it, and those are rightly seen as out of date by this one.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("track_map", sa.Column("scoring", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("track_map", "scoring")
