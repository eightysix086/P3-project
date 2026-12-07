"""Add a shared, database-backed assistant request throttle.

Revision ID: 20261105_0007
Revises: 20261104_0006
Create Date: 2026-11-05
"""

# Bring in sequence for describing what kind of values the code expects.
from typing import Sequence

# Bring in op for changing the database structure in order.
from alembic import op
# Make sa available in this file.
import sqlalchemy as sa
# Make postgresql available in this file.
from sqlalchemy.dialects import postgresql


# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision: str = "20261105_0007"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261104_0006"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None


# Create shared storage for assistant rate-limit counters. The application can have multiple workers, so
# each worker uses the same database record when counting an account’s turns.
def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Create table.
    op.create_table(
        # Use “assistant_rate_limit_windows” in the operation started above.
        "assistant_rate_limit_windows",
        # Use column using “user_id”, a standard unique ID using as uuid set to yes on postgresql, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “user_id” in the operation started above.
            "user_id",
            # Give this call yes for as uuid.
            postgresql.UUID(as_uuid=True),
            # Give this call “CASCADE” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            # Give this call yes for primary key.
            primary_key=True,
        ),
        # Give this call no for nullable.
        sa.Column("window_started_at", sa.DateTime(timezone=True), nullable=False),
        # Give this call no for nullable.
        sa.Column("request_count", sa.SmallInteger(), nullable=False),
        # Give this call “ck_assistant_rate_limit_count” for name.
        sa.CheckConstraint("request_count BETWEEN 1 AND 6", name="ck_assistant_rate_limit_count"),
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Continue here if scalar one on the result of running text using “SELECT count(*) FROM assistant_rate_limit_windows” on sa.
    if bind.execute(sa.text("SELECT count(*) FROM assistant_rate_limit_windows")).scalar_one():
        # Stop this path by raising runtime error using “Assistant throttle history exists; preserve revision 0007.”.
        raise RuntimeError("Assistant throttle history exists; preserve revision 0007.")
    # Run drop table using “assistant_rate_limit_windows”.
    op.drop_table("assistant_rate_limit_windows")
