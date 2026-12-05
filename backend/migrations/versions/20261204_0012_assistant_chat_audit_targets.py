"""Preserve existing audit target categories when adding chat events.

Revision ID: 20261204_0012
Revises: 20261204_0011
"""

from typing import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261204_0012"
down_revision: str | None = "20261204_0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_target_type",
        "security_audit_events",
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user', 'assistant_chat')",
    )


def downgrade() -> None:
    bind = op.get_bind()
    if bind.execute(sa.text("SELECT count(*) FROM security_audit_events WHERE target_type = 'assistant_chat'")).scalar_one():
        raise RuntimeError("Assistant chat audit events exist; preserve revision 0012.")
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_target_type",
        "security_audit_events",
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user')",
    )
