"""failed_ingests: remember failing tracks, retry them with exponential backoff

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13

Hand-written; tests/test_db_schema.py checks it matches app/db/models.py.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "failed_ingests",
        sa.Column("itunes_track_id", sa.BigInteger(), nullable=False),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=False),
        sa.Column(
            "first_failed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "last_failed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("next_retry_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("itunes_track_id", name=op.f("pk_failed_ingests")),
        sa.CheckConstraint("attempts > 0", name=op.f("ck_failed_ingests_attempts_positive")),
    )


def downgrade() -> None:
    op.drop_table("failed_ingests")
