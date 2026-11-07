"""Add a shared, database-backed assistant request throttle.

Revision ID: 20261105_0007
Revises: 20261104_0006
Create Date: 2026-11-05
"""

from typing import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261105_0007"
down_revision: str | None = "20261104_0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.create_table(
        "assistant_rate_limit_windows",
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("request_count", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint("request_count BETWEEN 1 AND 6", name="ck_assistant_rate_limit_count"),
    )


def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT count(*) FROM assistant_rate_limit_windows")).scalar_one():
        raise RuntimeError("Assistant throttle history exists; preserve revision 0007.")
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.drop_table("assistant_rate_limit_windows")
