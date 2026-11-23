"""Allow the Google Docs assistant search audit operation.

Revision ID: 20261113_0009
Revises: 20261113_0008
Create Date: 2026-11-13
"""

from typing import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261113_0009"
down_revision: str | None = "20261113_0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | None = None


_OPERATION_KEYS = (
    "'ticket.search', 'ticket.read', 'document.search', 'document.read', "
    "'assistant.request', 'assistant.tool.search_tickets', "
    "'assistant.tool.get_ticket', 'assistant.tool.search_documents', "
    "'assistant.tool.get_document', 'assistant.tool.unknown', "
    "'assistant.tool.request_access', 'assistant.tool.list_google_docs', "
    "'assistant.tool.search_google_docs', 'assistant.tool.get_google_doc', "
    "'assistant.tool.read_calendar', 'access.request', 'approval.review', "
    "'access.execute', 'audit.read', 'authentication.login', "
    "'authentication.logout'"
)


def upgrade() -> None:
    """Extend the allowed audit operation keys without changing event rows."""
    op.drop_constraint(
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        f"operation_key IN ({_OPERATION_KEYS})",
    )


def downgrade() -> None:
    """Refuse to remove the constraint key while search audit rows exist."""
    bind = op.get_bind()
    search_events = bind.execute(
        sa.text(
            "SELECT count(*) FROM security_audit_events "
            "WHERE operation_key = 'assistant.tool.search_google_docs'"
        )
    ).scalar_one()
    if search_events:
        raise RuntimeError(
            "Google Docs search audit history exists; preserve revision 0009."
        )

    previous_keys = _OPERATION_KEYS.replace(
        "'assistant.tool.search_google_docs', ", ""
    )
    op.drop_constraint(
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        f"operation_key IN ({previous_keys})",
    )
