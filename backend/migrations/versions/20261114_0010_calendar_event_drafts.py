"""Allow minimized calendar draft and event creation audit operations.

Revision ID: 20261114_0010
Revises: 20261113_0009
Create Date: 2026-11-14
"""

# Bring in sequence for describing what kind of values the code expects.
from typing import Sequence

# Bring in op for changing the database structure in order.
from alembic import op
# Make sa available in this file.
import sqlalchemy as sa


# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision: str = "20261114_0010"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261113_0009"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None


# Save “'ticket.search', 'ticket.read', 'document.search', 'document.read', …” as operation keys.
_OPERATION_KEYS = (
    # Use “'ticket.search', 'ticket.read', 'document.search', 'document.read', …” in the operation started above.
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


# Add audit categories for preparing Calendar drafts and creating events. This lets reviewers distinguish a
# preview from a completed Calendar action.
def upgrade() -> None:
    """Allow the two new audit keys without changing existing events."""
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
    """Keep the revision applied once calendar actions have been audited."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using “SELECT count(*) FROM security_audit_events WHERE operation_key IN ('…” on sa as calendar events.
    calendar_events = bind.execute(
        # Use text using “SELECT count(*) FROM security_audit_events WHERE operation_key IN ('…” on sa in the operation started above.
        sa.text(
            # Read matching data from the security_audit_events table. The WHERE conditions decide which
            # rows qualify.
            "SELECT count(*) FROM security_audit_events WHERE operation_key IN "
            "('assistant.tool.draft_calendar_event', 'google.calendar.create')"
        )
    ).scalar_one()
    # Continue here if calendar events.
    if calendar_events:
        # Stop this path by raising runtime error using “Calendar action audit history exists; preserve revision 0010.”.
        raise RuntimeError(
            # Use “Calendar action audit history exists; preserve revision 0010.” in the operation started above.
            "Calendar action audit history exists; preserve revision 0010."
        )
    # Save replace using “'google.calendar.create',”, empty text on replace using “'assistant.tool.draft_calendar_event',”, empty text on operation keys as previous keys.
    previous_keys = _OPERATION_KEYS.replace(
        # Use “'assistant.tool.draft_calendar_event',” in the operation started above.
        "'assistant.tool.draft_calendar_event', ", ""
    # Use “'google.calendar.create',” in the operation started above.
    ).replace("'google.calendar.create', ", "")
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
