"""Preserve existing audit target categories when adding chat events.

Revision ID: 20261204_0012
Revises: 20261204_0011
"""

# Bring in sequence for describing what kind of values the code expects.
from typing import Sequence

# Bring in op for changing the database structure in order.
from alembic import op
# Make sa available in this file.
import sqlalchemy as sa


# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision: str = "20261204_0012"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261204_0011"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None


# Allow chat events to name a chat as their audit target while preserving previously allowed target types.
def upgrade() -> None:
    # Run drop constraint using “ck_security_audit_target_type”.
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_target_type” in the operation started above.
        "ck_security_audit_target_type",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “target_type IS NULL OR target_type IN ('ticket', 'document', 'access…” in the operation started above.
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user', 'assistant_chat')",
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Continue here if scalar one on the result of running text using “SELECT count(*) FROM security_audit_events WHERE target_type = 'assi…” on sa.
    if bind.execute(sa.text("SELECT count(*) FROM security_audit_events WHERE target_type = 'assistant_chat'")).scalar_one():
        # Stop this path by raising runtime error using “Assistant chat audit events exist; preserve revision 0012.”.
        raise RuntimeError("Assistant chat audit events exist; preserve revision 0012.")
    # Run drop constraint using “ck_security_audit_target_type”.
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_target_type” in the operation started above.
        "ck_security_audit_target_type",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “target_type IS NULL OR target_type IN ('ticket', 'document', 'access…” in the operation started above.
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user')",
    )
