"""Add owned Company X documents and audit their creation."""

# Bring in op for changing the database structure in order.
from alembic import op
# Make text available in this file.
from sqlalchemy import text

# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision = "20261206_0016"
# Point Alembic to the migration that comes immediately before this one.
down_revision = "20261206_0015"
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
"""
# Save “'document.create', 'google.calendar.approve'” as new operations.
_NEW_OPERATIONS = "'document.create', 'google.calendar.approve'"


# Work with audit operations.
def _audit_operations(operations: str) -> None:
    # Run drop constraint using “ck_security_audit_operation_key”.
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_operation_key” in the operation started above.
        "ck_security_audit_operation_key", "security_audit_events",
        # Use text combining “operation_key IN (” with operations in the operation started above.
        f"operation_key IN ({operations})",
    )


# Track who authored an internal document and block a document from being treated as both authored and a
# Drive import. Add permissions and audit categories for the associated writes.
def upgrade() -> None:
    # Run a change to a database table involving documents.
    op.execute("""
        ALTER TABLE documents ADD COLUMN author_user_id uuid
        REFERENCES users(user_id) ON DELETE RESTRICT
    """)
    # Create index using “ix_documents_author”.
    op.create_index("ix_documents_author", "documents", ["author_user_id"])
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_documents_single_origin” in the operation started above.
        "ck_documents_single_origin", "documents",
        # Use “author_user_id IS NULL OR drive_import_owner_id IS NULL” in the operation started above.
        "author_user_id IS NULL OR drive_import_owner_id IS NULL",
    )
    # Run a database insert involving permissions.
    op.execute("""
        INSERT INTO permissions (permission_id, permission_key, description)
        VALUES ('00000000-0000-4000-8000-000000001034', 'document.create',
                'Create owned documents in the internal Company X library.')
    """)
    # Run a database insert involving role permissions, roles.
    op.execute("""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT role_id, '00000000-0000-4000-8000-000000001034'
        FROM roles WHERE role_key IN ('administrator', 'support', 'employee')
    """)
    # Run audit operations using text combining “,” with previous operations, new operations.
    _audit_operations(f"{_PREVIOUS_OPERATIONS}, {_NEW_OPERATIONS}")


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    # Save scalar one on the result of running text using text combining “SELECT EXISTS (SELECT 1 FROM documents WHERE author_user_id IS NOT N…” with new operations as occupied.
    occupied = op.get_bind().execute(text(f"""
        SELECT EXISTS (SELECT 1 FROM documents WHERE author_user_id IS NOT NULL)
            OR EXISTS (SELECT 1 FROM security_audit_events WHERE operation_key IN ({_NEW_OPERATIONS}))
    """)).scalar_one()
    # Continue here if occupied.
    if occupied:
        # Stop this path by raising runtime error using “Preserve authored documents and their audit records before downgradi…”.
        raise RuntimeError("Preserve authored documents and their audit records before downgrading.")
    # Run audit operations using previous operations.
    _audit_operations(_PREVIOUS_OPERATIONS)
    # Run “DELETE FROM role_permissions WHERE permission_id = '00000000-0000-40…”.
    op.execute("DELETE FROM role_permissions WHERE permission_id = '00000000-0000-4000-8000-000000001034'")
    # Run “DELETE FROM permissions WHERE permission_key = '00000000-0000-4000-8…”.
    op.execute("DELETE FROM permissions WHERE permission_key = '00000000-0000-4000-8000-000000001034'")
    # Run drop constraint using “ck_documents_single_origin”.
    op.drop_constraint("ck_documents_single_origin", "documents", type_="check")
    # Run drop index using “ix_documents_author”.
    op.drop_index("ix_documents_author", table_name="documents")
    # Run drop column using “documents”.
    op.drop_column("documents", "author_user_id")
