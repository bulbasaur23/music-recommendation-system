"""track_features.clap stored as halfvec (16-bit floats) (Task 8c)

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-16

CLAP is 2,048 of a song's 2,643 vector bytes; float16 saves ~1 KB per song (~17% of
the database) and keeps top-10 recommendations the same (scripts/precision_check.py).
The other groups stay `vector` (float32). The type change rewrites the table: it needs
free space about the table's size and an ACCESS EXCLUSIVE lock while it runs. After
upgrading a database that has songs, recompute the stats: `python -m app.worker stats`.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("ALTER TABLE track_features ALTER COLUMN clap TYPE halfvec USING clap::halfvec")


def downgrade() -> None:
    op.execute("ALTER TABLE track_features ALTER COLUMN clap TYPE vector USING clap::vector")
