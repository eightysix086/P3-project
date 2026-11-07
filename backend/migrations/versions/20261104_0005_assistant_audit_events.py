"""Allow minimized assistant request and tool events in the audit ledger.

Revision ID: 20261104_0005
Revises: 20261104_0004
Create Date: 2026-11-04
"""

from typing import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261104_0005"
down_revision: str | None = "20261104_0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_ASSISTANT_OPERATIONS = (
    "'assistant.request', 'assistant.tool.search_tickets', "
    "'assistant.tool.get_ticket', 'assistant.tool.search_documents', "
    "'assistant.tool.get_document', 'assistant.tool.unknown'"
)
_ASSISTANT_REASONS = (
    "'assistant_disabled', 'provider_error', 'invalid_tool_call', 'tool_limit', "
    "'tool_error', 'empty_response'"
)


def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.drop_constraint(
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', "
        f"'document.read', {_ASSISTANT_OPERATIONS})",
    )
    op.drop_constraint(
        "ck_security_audit_reason_code", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_reason_code",
        "security_audit_events",
        "reason_code IS NULL OR reason_code IN "
        "('permission_denied', 'not_found_or_out_of_scope', 'retrieval_error', "
        f"{_ASSISTANT_REASONS})",
    )


def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    bind = op.get_bind()
    assistant_count = bind.execute(
        sa.text(
            "SELECT count(*) FROM security_audit_events "
            "WHERE operation_key LIKE 'assistant.%' "
            "OR reason_code IN (" + _ASSISTANT_REASONS + ")"
        )
    ).scalar_one()
    if assistant_count:
        raise RuntimeError(
            "Assistant audit events exist. Preserve them by keeping this revision applied."
        )
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.drop_constraint(
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', 'document.read')",
    )
    op.drop_constraint(
        "ck_security_audit_reason_code", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_reason_code",
        "security_audit_events",
        "reason_code IS NULL OR reason_code IN "
        "('permission_denied', 'not_found_or_out_of_scope', 'retrieval_error')",
    )
