"""Bind selected Drive files to the Google identity and allow new tool audit keys.

Revision ID: 20261113_0008
Revises: 20261105_0007
Create Date: 2026-11-13
"""

# Bring in sequence for describing what kind of values the code expects.
from typing import Sequence

# Bring in op for changing the database structure in order.
from alembic import op
# Make sa available in this file.
import sqlalchemy as sa


# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision: str = "20261113_0008"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261105_0007"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | None = None


# Tie a saved Drive selection to the Google identity that made it. The same P3 user can reconnect a
# different Google account, so the file selection needs that extra relationship. Expand the audit
# categories for assistant reads.
def upgrade() -> None:
    """Additive changes only; existing Google selection rows are retained."""
    # Run add column.
    op.add_column(
        # Use “google_drive_selections” in the operation started above.
        "google_drive_selections",
        # Give this call yes for nullable.
        sa.Column("google_subject", sa.String(length=255), nullable=True),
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
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', "
        "'document.read', 'assistant.request', 'assistant.tool.search_tickets', "
        "'assistant.tool.get_ticket', 'assistant.tool.search_documents', "
        "'assistant.tool.get_document', 'assistant.tool.unknown', "
        "'assistant.tool.request_access', 'assistant.tool.list_google_docs', "
        "'assistant.tool.get_google_doc', 'assistant.tool.read_calendar', "
        "'access.request', 'approval.review', 'access.execute', 'audit.read', "
        "'authentication.login', 'authentication.logout')",
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Refuse to discard audit events or Google identity bindings."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using “SELECT count(*) FROM security_audit_events WHERE operation_key IN ('…” on sa as Google events.
    google_events = bind.execute(
        # Use text using “SELECT count(*) FROM security_audit_events WHERE operation_key IN ('…” on sa in the operation started above.
        sa.text(
            # Read matching data from the security_audit_events table. The WHERE conditions decide which
            # rows qualify.
            "SELECT count(*) FROM security_audit_events "
            "WHERE operation_key IN ('assistant.tool.list_google_docs', "
            "'assistant.tool.get_google_doc', 'assistant.tool.read_calendar')"
        )
    ).scalar_one()
    # Save scalar one on the result of running text using “SELECT count(*) FROM google_drive_selections WHERE google_subject IS…” on sa as bound selections.
    bound_selections = bind.execute(
        # Use text using “SELECT count(*) FROM google_drive_selections WHERE google_subject IS…” on sa in the operation started above.
        sa.text(
            # Read matching data from the google_drive_selections table. The WHERE conditions decide which
            # rows qualify.
            "SELECT count(*) FROM google_drive_selections WHERE google_subject IS NOT NULL"
        )
    ).scalar_one()
    # Continue here if Google events or bound selections.
    if google_events or bound_selections:
        # Stop this path by raising runtime error using “Google assistant audit or selection history exists; preserve revisio…”.
        raise RuntimeError(
            # Use “Google assistant audit or selection history exists; preserve revisio…” in the operation started above.
            "Google assistant audit or selection history exists; preserve revision 0008."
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
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', "
        "'document.read', 'assistant.request', 'assistant.tool.search_tickets', "
        "'assistant.tool.get_ticket', 'assistant.tool.search_documents', "
        "'assistant.tool.get_document', 'assistant.tool.unknown', "
        "'assistant.tool.request_access', 'access.request', 'approval.review', "
        "'access.execute', 'audit.read', 'authentication.login', "
        "'authentication.logout')",
    )
    # Run drop column using “google_drive_selections”.
    op.drop_column("google_drive_selections", "google_subject")
