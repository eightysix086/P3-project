"""Allow administrator comments and audited Support assignment.

Revision ID: 20261204_0013
Revises: 20261204_0012
"""

from typing import Sequence
from uuid import UUID

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261204_0013"
down_revision: str | None = "20261204_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


PERMISSIONS = (
    (UUID("00000000-0000-4000-8000-000000001030"), "ticket.comment.all", "Comment on any ticket as an administrator."),
    (UUID("00000000-0000-4000-8000-000000001031"), "ticket.assign", "Assign tickets to active Support accounts as an administrator."),
)

_OPERATION_KEYS = (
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


def upgrade() -> None:
    permission_table = sa.table(
        "permissions",
        sa.column("permission_id", postgresql.UUID(as_uuid=True)),
        sa.column("permission_key", sa.String()),
        sa.column("description", sa.Text()),
    )
    op.bulk_insert(
        permission_table,
        [
            {"permission_id": permission_id, "permission_key": key, "description": description}
            for permission_id, key, description in PERMISSIONS
        ],
    )
    op.execute(
        sa.text(
            """INSERT INTO role_permissions (role_id, permission_id)
               SELECT r.role_id, p.permission_id
               FROM roles AS r CROSS JOIN permissions AS p
               WHERE r.role_key = 'administrator'
                 AND p.permission_key IN ('ticket.comment.all', 'ticket.assign')
               ON CONFLICT DO NOTHING"""
        )
    )
    op.create_table(
        "ticket_assignment_audit_events",
        sa.Column("event_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("ticket_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("tickets.ticket_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("actor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("previous_support_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True),
        sa.Column("new_support_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "previous_support_user_id IS DISTINCT FROM new_support_user_id",
            name="ck_ticket_assignment_audit_changed",
        ),
    )
    op.create_index(
        "ix_ticket_assignment_audit_ticket_created",
        "ticket_assignment_audit_events",
        ["ticket_id", "created_at"],
    )
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        f"operation_key IN ({_OPERATION_KEYS})",
    )


def downgrade() -> None:
    bind = op.get_bind()
    assignment_history = bind.execute(
        sa.text("SELECT count(*) FROM ticket_assignment_audit_events")
    ).scalar_one()
    assignment_events = bind.execute(
        sa.text("SELECT count(*) FROM security_audit_events WHERE operation_key = 'ticket.assign'")
    ).scalar_one()
    if assignment_history or assignment_events:
        raise RuntimeError("Ticket assignment audit history exists; preserve revision 0013.")
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    previous_keys = _OPERATION_KEYS.replace("'ticket.assign', ", "")
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        f"operation_key IN ({previous_keys})",
    )
    op.drop_index("ix_ticket_assignment_audit_ticket_created", table_name="ticket_assignment_audit_events")
    op.drop_table("ticket_assignment_audit_events")
    op.execute(
        sa.text(
            """DELETE FROM role_permissions AS rp USING roles AS r, permissions AS p
               WHERE rp.role_id = r.role_id AND rp.permission_id = p.permission_id
                 AND r.role_key = 'administrator'
                 AND p.permission_key IN ('ticket.comment.all', 'ticket.assign')"""
        )
    )
    op.execute(sa.text("DELETE FROM permissions WHERE permission_key IN ('ticket.comment.all', 'ticket.assign')"))
