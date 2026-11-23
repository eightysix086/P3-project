"""Bind selected Drive files to the Google identity and allow new tool audit keys.

Revision ID: 20261113_0008
Revises: 20261105_0007
Create Date: 2026-11-13
"""

from typing import Sequence

from alembic import op
import sqlalchemy as sa


revision: str = "20261113_0008"
down_revision: str | None = "20261105_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | None = None


def upgrade() -> None:
    """Additive changes only; existing Google selection rows are retained."""
    op.add_column(
        "google_drive_selections",
        sa.Column("google_subject", sa.String(length=255), nullable=True),
    )
    op.drop_constraint(
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', "
        "'document.read', 'assistant.request', 'assistant.tool.search_tickets', "
        "'assistant.tool.get_ticket', 'assistant.tool.search_documents', "
        "'assistant.tool.get_document', 'assistant.tool.unknown', "
        "'assistant.tool.request_access', 'assistant.tool.list_google_docs', "
        "'assistant.tool.get_google_doc', 'assistant.tool.read_calendar', "
        "'access.request', 'approval.review', 'access.execute', 'audit.read', "
        "'authentication.login', 'authentication.logout')",
    )


def downgrade() -> None:
    """Refuse to discard audit events or Google identity bindings."""
    bind = op.get_bind()
    google_events = bind.execute(
        sa.text(
            "SELECT count(*) FROM security_audit_events "
            "WHERE operation_key IN ('assistant.tool.list_google_docs', "
            "'assistant.tool.get_google_doc', 'assistant.tool.read_calendar')"
        )
    ).scalar_one()
    bound_selections = bind.execute(
        sa.text(
            "SELECT count(*) FROM google_drive_selections WHERE google_subject IS NOT NULL"
        )
    ).scalar_one()
    if google_events or bound_selections:
        raise RuntimeError(
            "Google assistant audit or selection history exists; preserve revision 0008."
        )
    op.drop_constraint(
        "ck_security_audit_operation_key", "security_audit_events", type_="check"
    )
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', "
        "'document.read', 'assistant.request', 'assistant.tool.search_tickets', "
        "'assistant.tool.get_ticket', 'assistant.tool.search_documents', "
        "'assistant.tool.get_document', 'assistant.tool.unknown', "
        "'assistant.tool.request_access', 'access.request', 'approval.review', "
        "'access.execute', 'audit.read', 'authentication.login', "
        "'authentication.logout')",
    )
    op.drop_column("google_drive_selections", "google_subject")
