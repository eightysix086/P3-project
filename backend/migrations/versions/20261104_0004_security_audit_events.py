"""Add minimized retrieval security audit events.

Revision ID: 20261104_0004
Revises: 20261029_0003
Create Date: 2026-11-04
"""

from typing import Sequence

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261104_0004"
down_revision: str | None = "20261029_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.create_table(
        "security_audit_events",
        sa.Column("event_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("operation_key", sa.String(length=64), nullable=False),
        sa.Column("target_type", sa.String(length=16), nullable=True),
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("outcome", sa.String(length=16), nullable=False),
        sa.Column("result_count", sa.Integer(), nullable=False),
        sa.Column("reason_code", sa.String(length=48), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.CheckConstraint(
            "operation_key IN ('ticket.search', 'ticket.read', "
            "'document.search', 'document.read')",
            name="ck_security_audit_operation_key",
        ),
        sa.CheckConstraint(
            "target_type IS NULL OR target_type IN ('ticket', 'document')",
            name="ck_security_audit_target_type",
        ),
        sa.CheckConstraint(
            "target_id IS NULL OR target_type IS NOT NULL",
            name="ck_security_audit_target_pair",
        ),
        sa.CheckConstraint(
            "outcome IN ('success', 'denied', 'error')",
            name="ck_security_audit_outcome",
        ),
        sa.CheckConstraint("result_count >= 0", name="ck_security_audit_result_count"),
        sa.CheckConstraint(
            "reason_code IS NULL OR reason_code IN "
            "('permission_denied', 'not_found_or_out_of_scope', 'retrieval_error')",
            name="ck_security_audit_reason_code",
        ),
    )
    op.create_index(
        "ix_security_audit_events_correlation",
        "security_audit_events",
        ["correlation_id"],
    )
    op.create_index(
        "ix_security_audit_events_actor_created",
        "security_audit_events",
        ["actor_user_id", "created_at"],
    )
    op.create_index(
        "ix_security_audit_events_created",
        "security_audit_events",
        ["created_at"],
    )


def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    bind = op.get_bind()
    event_count = bind.execute(sa.text("SELECT count(*) FROM security_audit_events")).scalar_one()
    if event_count:
        raise RuntimeError(
            "Security audit events exist. Preserve them by keeping this revision applied."
        )
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.drop_index("ix_security_audit_events_created", table_name="security_audit_events")
    op.drop_index("ix_security_audit_events_actor_created", table_name="security_audit_events")
    op.drop_index("ix_security_audit_events_correlation", table_name="security_audit_events")
    op.drop_table("security_audit_events")
