"""Audit ticket writes and changes to published Drive snapshots."""

# Bring in op for changing the database structure in order.
from alembic import op
# Make text available in this file.
from sqlalchemy import text

# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision = "20261206_0018"
# Point Alembic to the migration that comes immediately before this one.
down_revision = "20261206_0017"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on = None

# Save the multiline text below as previous operations.
_PREVIOUS_OPERATIONS = """
    'ticket.search', 'ticket.read', 'ticket.assign', 'document.search', 'document.read',
    'assistant.request', 'assistant.tool.search_tickets', 'assistant.tool.get_ticket',
    'assistant.tool.search_documents', 'assistant.tool.get_document', 'assistant.tool.unknown',
    'assistant.tool.request_access', 'assistant.tool.list_google_docs',
    'assistant.tool.search_google_docs', 'assistant.tool.get_google_doc',
    'assistant.tool.read_calendar', 'assistant.tool.draft_calendar_event',
    'assistant.chat.create', 'assistant.chat.list', 'assistant.chat.read', 'assistant.chat.delete',
    'google.calendar.create', 'access.request', 'approval.review', 'access.execute', 'audit.read',
    'authentication.login', 'authentication.logout'
, 'document.create', 'google.calendar.approve'"""
# Save “'ticket.create', 'ticket.comment', 'ticket.review', 'document.publis…” as new operations.
_NEW_OPERATIONS = "'ticket.create', 'ticket.comment', 'ticket.review', 'document.publish', 'document.withdraw'"


# Set operations.
def _set_operations(operations: str) -> None:
    # Run drop constraint using “ck_security_audit_operation_key”.
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_operation_key” in the operation started above.
        "ck_security_audit_operation_key", "security_audit_events",
        # Use text combining “operation_key IN (” with operations in the operation started above.
        f"operation_key IN ({operations})",
    )


# Add audit operation names for ticket changes and actions on published Drive snapshots. The audit database
# can use those names to identify which kind of resource write succeeded or was blocked.
def upgrade() -> None:
    # Set operations using text combining “,” with previous operations, new operations.
    _set_operations(f"{_PREVIOUS_OPERATIONS}, {_NEW_OPERATIONS}")


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    # Continue here if scalar one on the result of running text using text combining “SELECT EXISTS (SELECT 1 FROM security_audit_events WHERE operation_k…” with new operations.
    if op.get_bind().execute(text(f"""
        SELECT EXISTS (SELECT 1 FROM security_audit_events WHERE operation_key IN ({_NEW_OPERATIONS}))
    """)).scalar_one():
        # Stop this path by raising runtime error using “Preserve resource write audit records before downgrading.”.
        raise RuntimeError("Preserve resource write audit records before downgrading.")
    # Set operations using previous operations.
    _set_operations(_PREVIOUS_OPERATIONS)
