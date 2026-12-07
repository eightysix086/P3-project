"""Allow minimized assistant request and tool events in the audit ledger.

Revision ID: 20261104_0005
Revises: 20261104_0004
Create Date: 2026-11-04
"""

# Bring in sequence for describing what kind of values the code expects.
from typing import Sequence

# Bring in op for changing the database structure in order.
from alembic import op
# Make sa available in this file.
import sqlalchemy as sa


# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision: str = "20261104_0005"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261104_0004"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None


# Save “'assistant.request', 'assistant.tool.search_tickets', 'assistant.too…” as assistant operations.
_ASSISTANT_OPERATIONS = (
    # Use “'assistant.request', 'assistant.tool.search_tickets', 'assistant.too…” in the operation started above.
    "'assistant.request', 'assistant.tool.search_tickets', "
    "'assistant.tool.get_ticket', 'assistant.tool.search_documents', "
    "'assistant.tool.get_document', 'assistant.tool.unknown'"
)
# Save “'assistant_disabled', 'provider_error', 'invalid_tool_call', 'tool_l…” as assistant reasons.
_ASSISTANT_REASONS = (
    # Use “'assistant_disabled', 'provider_error', 'invalid_tool_call', 'tool_l…” in the operation started above.
    "'assistant_disabled', 'provider_error', 'invalid_tool_call', 'tool_limit', "
    "'tool_error', 'empty_response'"
)


# Expand the existing audit operation check to allow assistant requests and tool operations. A database
# check constraint restricts what values can be inserted into a column.
def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Run drop constraint.
    op.drop_constraint(
        # Give this call “check” for type.
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_operation_key” in the operation started above.
        "ck_security_audit_operation_key",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use text combining “operation_key IN ('ticket.search', 'ticket.read', 'document.search',…” with assistant operations in the operation started above.
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', "
        f"'document.read', {_ASSISTANT_OPERATIONS})",
    )
    # Run drop constraint.
    op.drop_constraint(
        # Give this call “check” for type.
        "ck_security_audit_reason_code", "security_audit_events", type_="check"
    )
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_reason_code” in the operation started above.
        "ck_security_audit_reason_code",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use text combining “reason_code IS NULL OR reason_code IN ('permission_denied', 'not_fou…” with assistant reasons in the operation started above.
        "reason_code IS NULL OR reason_code IN "
        "('permission_denied', 'not_found_or_out_of_scope', 'retrieval_error', "
        f"{_ASSISTANT_REASONS})",
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using “SELECT count(*) FROM security_audit_events WHERE operation_key LIKE …” plus assistant reasons plus “)” on sa as assistant count.
    assistant_count = bind.execute(
        # Use text using “SELECT count(*) FROM security_audit_events WHERE operation_key LIKE …” plus assistant reasons plus “)” on sa in the operation started above.
        sa.text(
            # Read matching data from the security_audit_events table. The WHERE conditions decide which
            # rows qualify.
            "SELECT count(*) FROM security_audit_events "
            "WHERE operation_key LIKE 'assistant.%' "
            # Use “)” in the operation started above.
            "OR reason_code IN (" + _ASSISTANT_REASONS + ")"
        )
    ).scalar_one()
    # Continue here if assistant count.
    if assistant_count:
        # Stop this path by raising runtime error using “Assistant audit events exist. Preserve them by keeping this revision…”.
        raise RuntimeError(
            # Use “Assistant audit events exist. Preserve them by keeping this revision…” in the operation started above.
            "Assistant audit events exist. Preserve them by keeping this revision applied."
        )
    # Run drop constraint.
    op.drop_constraint(
        # Give this call “check” for type.
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_operation_key” in the operation started above.
        "ck_security_audit_operation_key",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “operation_key IN ('ticket.search', 'ticket.read', 'document.search',…” in the operation started above.
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', 'document.read')",
    )
    # Run drop constraint.
    op.drop_constraint(
        # Give this call “check” for type.
        "ck_security_audit_reason_code", "security_audit_events", type_="check"
    )
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_reason_code” in the operation started above.
        "ck_security_audit_reason_code",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “reason_code IS NULL OR reason_code IN ('permission_denied', 'not_fou…” in the operation started above.
        "reason_code IS NULL OR reason_code IN "
        "('permission_denied', 'not_found_or_out_of_scope', 'retrieval_error')",
    )
