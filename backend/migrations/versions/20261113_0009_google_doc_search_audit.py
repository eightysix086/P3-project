"""Allow the Google Docs assistant search audit operation.

Revision ID: 20261113_0009
Revises: 20261113_0008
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
revision: str = "20261113_0009"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261113_0008"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | None = None


# Save “'ticket.search', 'ticket.read', 'document.search', 'document.read', …” as operation keys.
_OPERATION_KEYS = (
    # Use “'ticket.search', 'ticket.read', 'document.search', 'document.read', …” in the operation started above.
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


# Allow the assistant’s Google Docs search to appear in the existing audit trail as its own operation.
def upgrade() -> None:
    """Extend the allowed audit operation keys without changing event rows."""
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
        # Use text combining “operation_key IN (” with operation keys in the operation started above.
        f"operation_key IN ({_OPERATION_KEYS})",
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Refuse to remove the constraint key while search audit rows exist."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using “SELECT count(*) FROM security_audit_events WHERE operation_key = 'as…” on sa as search events.
    search_events = bind.execute(
        # Use text using “SELECT count(*) FROM security_audit_events WHERE operation_key = 'as…” on sa in the operation started above.
        sa.text(
            # Read matching data from the security_audit_events table. The WHERE conditions decide which
            # rows qualify.
            "SELECT count(*) FROM security_audit_events "
            "WHERE operation_key = 'assistant.tool.search_google_docs'"
        )
    ).scalar_one()
    # Continue here if search events.
    if search_events:
        # Stop this path by raising runtime error using “Google Docs search audit history exists; preserve revision 0009.”.
        raise RuntimeError(
            # Use “Google Docs search audit history exists; preserve revision 0009.” in the operation started above.
            "Google Docs search audit history exists; preserve revision 0009."
        )

    # Save replace using “'assistant.tool.search_google_docs',”, empty text on operation keys as previous keys.
    previous_keys = _OPERATION_KEYS.replace(
        # Use “'assistant.tool.search_google_docs',” in the operation started above.
        "'assistant.tool.search_google_docs', ", ""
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
        # Use text combining “operation_key IN (” with previous keys in the operation started above.
        f"operation_key IN ({previous_keys})",
    )
