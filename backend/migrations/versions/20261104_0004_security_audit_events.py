"""Add minimized retrieval security audit events.

Revision ID: 20261104_0004
Revises: 20261029_0003
Create Date: 2026-11-04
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
revision: str = "20261104_0004"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261029_0003"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None


# Add a table that records security outcomes for data retrieval. The audit fields store information such as
# the actor, operation, outcome and count so reviewers can examine a request without reading the data
# retrieved by it.
def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Create table.
    op.create_table(
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Give this call yes for primary key.
        sa.Column("event_id", postgresql.UUID(as_uuid=True), primary_key=True),
        # Give this call no for nullable.
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False),
        # Use column using “actor_user_id”, a standard unique ID using as uuid set to yes on postgresql, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “actor_user_id” in the operation started above.
            "actor_user_id",
            # Give this call yes for as uuid.
            postgresql.UUID(as_uuid=True),
            # Give this call “RESTRICT” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            # Give this call no for nullable.
            nullable=False,
        ),
        # Give this call no for nullable.
        sa.Column("operation_key", sa.String(length=64), nullable=False),
        # Give this call yes for nullable.
        sa.Column("target_type", sa.String(length=16), nullable=True),
        # Give this call yes for nullable.
        sa.Column("target_id", postgresql.UUID(as_uuid=True), nullable=True),
        # Give this call no for nullable.
        sa.Column("outcome", sa.String(length=16), nullable=False),
        # Give this call no for nullable.
        sa.Column("result_count", sa.Integer(), nullable=False),
        # Give this call yes for nullable.
        sa.Column("reason_code", sa.String(length=48), nullable=True),
        # Use column using “created_at”, date time using timezone set to yes on sa on sa in the operation started above.
        sa.Column(
            # Use “created_at” in the operation started above.
            "created_at",
            # Give this call yes for timezone.
            sa.DateTime(timezone=True),
            # Give this call no for nullable.
            nullable=False,
            # Give this call now on func from sa for server default.
            server_default=sa.func.now(),
        ),
        # Use check constraint using “operation_key IN ('ticket.search', 'ticket.read', 'document.search',…” on sa in the operation started above.
        sa.CheckConstraint(
            # Use “operation_key IN ('ticket.search', 'ticket.read', 'document.search',…” in the operation started above.
            "operation_key IN ('ticket.search', 'ticket.read', "
            "'document.search', 'document.read')",
            # Give this call “ck_security_audit_operation_key” for name.
            name="ck_security_audit_operation_key",
        ),
        # Use check constraint using “target_type IS NULL OR target_type IN ('ticket', 'document')” on sa in the operation started above.
        sa.CheckConstraint(
            # Use “target_type IS NULL OR target_type IN ('ticket', 'document')” in the operation started above.
            "target_type IS NULL OR target_type IN ('ticket', 'document')",
            # Give this call “ck_security_audit_target_type” for name.
            name="ck_security_audit_target_type",
        ),
        # Use check constraint using “target_id IS NULL OR target_type IS NOT NULL” on sa in the operation started above.
        sa.CheckConstraint(
            # Use “target_id IS NULL OR target_type IS NOT NULL” in the operation started above.
            "target_id IS NULL OR target_type IS NOT NULL",
            # Give this call “ck_security_audit_target_pair” for name.
            name="ck_security_audit_target_pair",
        ),
        # Use check constraint using “outcome IN ('success', 'denied', 'error')” on sa in the operation started above.
        sa.CheckConstraint(
            # Use “outcome IN ('success', 'denied', 'error')” in the operation started above.
            "outcome IN ('success', 'denied', 'error')",
            # Give this call “ck_security_audit_outcome” for name.
            name="ck_security_audit_outcome",
        ),
        # Give this call “ck_security_audit_result_count” for name.
        sa.CheckConstraint("result_count >= 0", name="ck_security_audit_result_count"),
        # Use check constraint using “reason_code IS NULL OR reason_code IN ('permission_denied', 'not_fou…” on sa in the operation started above.
        sa.CheckConstraint(
            # Use “reason_code IS NULL OR reason_code IN ('permission_denied', 'not_fou…” in the operation started above.
            "reason_code IS NULL OR reason_code IN "
            "('permission_denied', 'not_found_or_out_of_scope', 'retrieval_error')",
            # Give this call “ck_security_audit_reason_code” for name.
            name="ck_security_audit_reason_code",
        ),
    )
    # Create index.
    op.create_index(
        # Use “ix_security_audit_events_correlation” in the operation started above.
        "ix_security_audit_events_correlation",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “correlation_id” in the operation started above.
        ["correlation_id"],
    )
    # Create index.
    op.create_index(
        # Use “ix_security_audit_events_actor_created” in the operation started above.
        "ix_security_audit_events_actor_created",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “actor_user_id” and “created_at” in the operation started above.
        ["actor_user_id", "created_at"],
    )
    # Create index.
    op.create_index(
        # Use “ix_security_audit_events_created” in the operation started above.
        "ix_security_audit_events_created",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “created_at” in the operation started above.
        ["created_at"],
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using “SELECT count(*) FROM security_audit_events” on sa as event count.
    event_count = bind.execute(sa.text("SELECT count(*) FROM security_audit_events")).scalar_one()
    # Continue here if event count.
    if event_count:
        # Stop this path by raising runtime error using “Security audit events exist. Preserve them by keeping this revision …”.
        raise RuntimeError(
            # Use “Security audit events exist. Preserve them by keeping this revision …” in the operation started above.
            "Security audit events exist. Preserve them by keeping this revision applied."
        )
    # Run drop index using “ix_security_audit_events_created”.
    op.drop_index("ix_security_audit_events_created", table_name="security_audit_events")
    # Run drop index using “ix_security_audit_events_actor_created”.
    op.drop_index("ix_security_audit_events_actor_created", table_name="security_audit_events")
    # Run drop index using “ix_security_audit_events_correlation”.
    op.drop_index("ix_security_audit_events_correlation", table_name="security_audit_events")
    # Run drop table using “security_audit_events”.
    op.drop_table("security_audit_events")
