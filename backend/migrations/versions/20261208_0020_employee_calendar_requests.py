"""Add administrator review to stored Calendar actions."""

from alembic import op

revision = "20261208_0020"
down_revision = "20261206_0019"
branch_labels = None
depends_on = None

_OPERATIONS = """
    'ticket.search', 'ticket.read', 'ticket.assign', 'document.search', 'document.read',
    'assistant.request', 'assistant.tool.search_tickets', 'assistant.tool.get_ticket',
    'assistant.tool.search_documents', 'assistant.tool.get_document', 'assistant.tool.unknown',
    'assistant.tool.request_access', 'assistant.tool.list_google_docs',
    'assistant.tool.search_google_docs', 'assistant.tool.get_google_doc',
    'assistant.tool.read_calendar', 'assistant.tool.draft_calendar_event',
    'assistant.chat.create', 'assistant.chat.list', 'assistant.chat.read', 'assistant.chat.delete',
    'google.calendar.create', 'access.request', 'approval.review', 'access.execute', 'audit.read',
    'authentication.login', 'authentication.logout'
, 'document.create', 'google.calendar.approve', 'ticket.create', 'ticket.comment', 'ticket.review', 'document.publish', 'document.withdraw'"""


def upgrade() -> None:
    # Keep one stored proposal. Self-confirmed drafts and administrator requests
    # use the same event parameters, one-use claim and Google account binding.
    op.execute("""
        ALTER TABLE calendar_event_approvals
            ADD COLUMN requires_admin boolean NOT NULL DEFAULT false,
            ADD COLUMN requested_at timestamptz NOT NULL DEFAULT now(),
            ADD COLUMN calendar_identity text,
            ADD COLUMN reviewed_by uuid REFERENCES users(user_id),
            ADD COLUMN failed_at timestamptz,
            ADD CONSTRAINT ck_calendar_admin_decision CHECK (
                NOT requires_admin OR (
                    (approved_at IS NULL AND cancelled_at IS NULL AND reviewed_by IS NULL)
                    OR (reviewed_by IS NOT NULL AND reviewed_by <> owner_user_id
                        AND (approved_at IS NULL) <> (cancelled_at IS NULL))
                )
            ),
            ADD CONSTRAINT ck_calendar_failure CHECK (failed_at IS NULL OR completed_at IS NULL);
        CREATE INDEX ix_calendar_admin_requests ON calendar_event_approvals
            (requested_at DESC) WHERE requires_admin;
    """)
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_operation_key", "security_audit_events",
        f"operation_key IN ({_OPERATIONS}, 'google.calendar.request', 'google.calendar.review')",
    )
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_target_type", "security_audit_events",
        "target_type IN ('ticket', 'document', 'access_request', 'user', 'assistant_chat', 'calendar_request')",
    )


def downgrade() -> None:
    # Review decisions are persistent workflow records and must be preserved.
    raise RuntimeError("Preserve employee Calendar requests and their audit records before downgrading.")
