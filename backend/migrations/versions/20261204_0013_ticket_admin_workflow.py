"""Allow administrator comments and audited Support assignment.

Revision ID: 20261204_0013
Revises: 20261204_0012
"""

# Bring in sequence for describing what kind of values the code expects.
from typing import Sequence
# Bring in uuid for working with unique IDs.
from uuid import UUID

# Bring in op for changing the database structure in order.
from alembic import op
# Make sa available in this file.
import sqlalchemy as sa
# Make postgresql available in this file.
from sqlalchemy.dialects import postgresql


# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision: str = "20261204_0013"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261204_0012"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None


# Save a standard unique ID using “00000000-0000-4000-8000-000000001030” and “ticket.comment.all” and “Comment on any ticket as an administrator.” and a standard unique ID using “00000000-0000-4000-8000-000000001031” and “ticket.assign” and “Assign tickets to active Support accounts as an administrator.” as permissions.
PERMISSIONS = (
    # Use a standard unique ID using “00000000-0000-4000-8000-000000001030” and “ticket.comment.all” and “Comment on any ticket as an administrator.” in the operation started above.
    (UUID("00000000-0000-4000-8000-000000001030"), "ticket.comment.all", "Comment on any ticket as an administrator."),
    # Use a standard unique ID using “00000000-0000-4000-8000-000000001031” and “ticket.assign” and “Assign tickets to active Support accounts as an administrator.” in the operation started above.
    (UUID("00000000-0000-4000-8000-000000001031"), "ticket.assign", "Assign tickets to active Support accounts as an administrator."),
)

# Save “'ticket.search', 'ticket.read', 'ticket.assign', 'document.search', …” as operation keys.
_OPERATION_KEYS = (
    # Use “'ticket.search', 'ticket.read', 'ticket.assign', 'document.search', …” in the operation started above.
    "'ticket.search', 'ticket.read', 'ticket.assign', 'document.search', 'document.read', "
    "'assistant.request', 'assistant.tool.search_tickets', 'assistant.tool.get_ticket', "
    "'assistant.tool.search_documents', 'assistant.tool.get_document', 'assistant.tool.unknown', "
    "'assistant.tool.request_access', 'assistant.tool.list_google_docs', "
    "'assistant.tool.search_google_docs', 'assistant.tool.get_google_doc', "
    "'assistant.tool.read_calendar', 'assistant.tool.draft_calendar_event', "
    "'assistant.chat.create', 'assistant.chat.list', 'assistant.chat.read', 'assistant.chat.delete', "
    "'google.calendar.create', 'access.request', 'approval.review', 'access.execute', 'audit.read', "
    "'authentication.login', 'authentication.logout'"
)


# Give administrators the grants used by the new assignment and commenting workflow, and make assignment an
# accepted audit operation.
def upgrade() -> None:
    # Save table using “permissions”, column using “permission_id”, a standard unique ID using as uuid set to yes on postgresql on sa, column using “permission_key”, string on sa on sa on sa as permission table.
    permission_table = sa.table(
        # Use “permissions” in the operation started above.
        "permissions",
        # Give this call yes for as uuid.
        sa.column("permission_id", postgresql.UUID(as_uuid=True)),
        # Use column using “permission_key”, string on sa on sa in the operation started above.
        sa.column("permission_key", sa.String()),
        # Use column using “description”, text on sa on sa in the operation started above.
        sa.column("description", sa.Text()),
    )
    # Run bulk insert.
    op.bulk_insert(
        # Use permission table in the operation started above.
        permission_table,
        # Use a record with “permission_id”, “permission_key”, “description” for each permission ID and key and description in permissions in the operation started above.
        [
            # Use a record with “permission_id”, “permission_key”, “description” in the operation started above.
            {"permission_id": permission_id, "permission_key": key, "description": description}
            # Use permission ID and key and description in the operation started above.
            for permission_id, key, description in PERMISSIONS
        ],
    )
    # Run text using a database insert involving role permissions, roles, permissions on sa.
    op.execute(
        # Use text using a database insert involving role permissions, roles, permissions on sa in the operation started above.
        sa.text(
            # Add a row to the role_permissions table. Leave the existing row alone if the new row would
            # conflict with it. The WHERE conditions decide which rows qualify.
            """INSERT INTO role_permissions (role_id, permission_id)
               SELECT r.role_id, p.permission_id
               FROM roles AS r CROSS JOIN permissions AS p
               WHERE r.role_key = 'administrator'
                 AND p.permission_key IN ('ticket.comment.all', 'ticket.assign')
               ON CONFLICT DO NOTHING"""
        )
    )
    # Create table.
    op.create_table(
        # Use “ticket_assignment_audit_events” in the operation started above.
        "ticket_assignment_audit_events",
        # Give this call yes for primary key.
        sa.Column("event_id", postgresql.UUID(as_uuid=True), primary_key=True),
        # Give this call no for nullable.
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tickets.ticket_id", ondelete="RESTRICT"), nullable=False),
        # Give this call no for nullable.
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        # Give this call yes for nullable.
        sa.Column("previous_support_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True),
        # Give this call yes for nullable.
        sa.Column("new_support_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True),
        # Give this call no for nullable.
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Use check constraint using “previous_support_user_id IS DISTINCT FROM new_support_user_id” on sa in the operation started above.
        sa.CheckConstraint(
            # Use “previous_support_user_id IS DISTINCT FROM new_support_user_id” in the operation started above.
            "previous_support_user_id IS DISTINCT FROM new_support_user_id",
            # Give this call “ck_ticket_assignment_audit_changed” for name.
            name="ck_ticket_assignment_audit_changed",
        ),
    )
    # Create index.
    op.create_index(
        # Use “ix_ticket_assignment_audit_ticket_created” in the operation started above.
        "ix_ticket_assignment_audit_ticket_created",
        # Use “ticket_assignment_audit_events” in the operation started above.
        "ticket_assignment_audit_events",
        # Use “ticket_id” and “created_at” in the operation started above.
        ["ticket_id", "created_at"],
    )
    # Run drop constraint using “ck_security_audit_operation_key”.
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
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
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using “SELECT count(*) FROM ticket_assignment_audit_events” on sa as assignment history.
    assignment_history = bind.execute(
        # Use text using “SELECT count(*) FROM ticket_assignment_audit_events” on sa in the operation started above.
        sa.text("SELECT count(*) FROM ticket_assignment_audit_events")
    ).scalar_one()
    # Save scalar one on the result of running text using “SELECT count(*) FROM security_audit_events WHERE operation_key = 'ti…” on sa as assignment events.
    assignment_events = bind.execute(
        # Use text using “SELECT count(*) FROM security_audit_events WHERE operation_key = 'ti…” on sa in the operation started above.
        sa.text("SELECT count(*) FROM security_audit_events WHERE operation_key = 'ticket.assign'")
    ).scalar_one()
    # Continue here if assignment history or assignment events.
    if assignment_history or assignment_events:
        # Stop this path by raising runtime error using “Ticket assignment audit history exists; preserve revision 0013.”.
        raise RuntimeError("Ticket assignment audit history exists; preserve revision 0013.")
    # Run drop constraint using “ck_security_audit_operation_key”.
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    # Save replace using “'ticket.assign',”, empty text on operation keys as previous keys.
    previous_keys = _OPERATION_KEYS.replace("'ticket.assign', ", "")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_operation_key” in the operation started above.
        "ck_security_audit_operation_key",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use text combining “operation_key IN (” with previous keys in the operation started above.
        f"operation_key IN ({previous_keys})",
    )
    # Run drop index using “ix_ticket_assignment_audit_ticket_created”.
    op.drop_index("ix_ticket_assignment_audit_ticket_created", table_name="ticket_assignment_audit_events")
    # Run drop table using “ticket_assignment_audit_events”.
    op.drop_table("ticket_assignment_audit_events")
    # Run text using a database deletion involving role permissions on sa.
    op.execute(
        # Use text using a database deletion involving role permissions on sa in the operation started above.
        sa.text(
            # Remove the matching records from the role_permissions table. The WHERE conditions decide
            # which rows qualify.
            """DELETE FROM role_permissions AS rp USING roles AS r, permissions AS p
               WHERE rp.role_id = r.role_id AND rp.permission_id = p.permission_id
                 AND r.role_key = 'administrator'
                 AND p.permission_key IN ('ticket.comment.all', 'ticket.assign')"""
        )
    )
    # Run text using “DELETE FROM permissions WHERE permission_key IN ('ticket.comment.all…” on sa.
    op.execute(sa.text("DELETE FROM permissions WHERE permission_key IN ('ticket.comment.all', 'ticket.assign')"))
