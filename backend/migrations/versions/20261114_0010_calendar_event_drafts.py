"""Allow minimized calendar draft and event creation audit operations.

Revision ID: 20261114_0010
Revises: 20261113_0009
Create Date: 2026-11-14
"""

from typing import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261114_0010"
down_revision: str | None = "20261113_0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


_OPERATION_KEYS = (
    "'ticket.search', 'ticket.read', 'document.search', 'document.read', "
    "'assistant.request', 'assistant.tool.search_tickets', "
    "'assistant.tool.get_ticket', 'assistant.tool.search_documents', "
    "'assistant.tool.get_document', 'assistant.tool.unknown', "
    "'assistant.tool.request_access', 'assistant.tool.list_google_docs', "
    "'assistant.tool.search_google_docs', 'assistant.tool.get_google_doc', "
    "'assistant.tool.read_calendar', 'assistant.tool.draft_calendar_event', "
    "'google.calendar.create', 'access.request', 'approval.review', "
    "'access.execute', 'audit.read', 'authentication.login', "
    "'authentication.logout'"
)


def upgrade() -> None:
    """Allow the two new audit keys without changing existing events."""
    op.drop_constraint(
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        f"operation_key IN ({_OPERATION_KEYS})",
    )


def downgrade() -> None:
    """Keep the revision applied once calendar actions have been audited."""
    bind = op.get_bind()
    calendar_events = bind.execute(
        sa.text(
            "SELECT count(*) FROM security_audit_events WHERE operation_key IN "
            "('assistant.tool.draft_calendar_event', 'google.calendar.create')"
        )
    ).scalar_one()
    if calendar_events:
        raise RuntimeError(
            "Calendar action audit history exists; preserve revision 0010."
        )
    previous_keys = _OPERATION_KEYS.replace(
        "'assistant.tool.draft_calendar_event', ", ""
    ).replace("'google.calendar.create', ", "")
    op.drop_constraint(
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        f"operation_key IN ({previous_keys})",
    )
