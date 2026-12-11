"""Store owner-confirmed assistant actions and their execution outcomes."""

from alembic import op

revision = "20261209_0021"
down_revision = "20261208_0020"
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
    # Keep existing Calendar and support records. Only new assistant proposals
    # use this operation catalogue and owner-confirmed lifecycle.
    op.execute("""
        CREATE TABLE assistant_action_tickets (
            ticket_id uuid PRIMARY KEY,
            owner_user_id uuid NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            requester_roles text[] NOT NULL,
            original_request text NOT NULL,
            operation text NOT NULL CHECK (operation IN ('calendar.create', 'document.create', 'support.create')),
            parameters jsonb NOT NULL,
            google_subject text,
            calendar_identity text,
            created_at timestamptz NOT NULL DEFAULT now(),
            expires_at timestamptz NOT NULL,
            status text NOT NULL DEFAULT 'pending'
                CHECK (status IN ('pending', 'approved', 'declined', 'executed', 'failed', 'expired')),
            decided_at timestamptz,
            finished_at timestamptz,
            result jsonb,
            CHECK ((operation = 'calendar.create') = (google_subject IS NOT NULL))
        );
        CREATE INDEX ix_assistant_actions_owner
            ON assistant_action_tickets (owner_user_id, created_at DESC);
        ALTER TABLE assistant_messages ADD COLUMN action_ticket_ids uuid[] NOT NULL DEFAULT '{}';
    """)
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_operation_key", "security_audit_events",
        f"operation_key IN ({_OPERATIONS}, 'google.calendar.request', 'google.calendar.review', "
        "'action_ticket.prepare', 'action_ticket.approve', 'action_ticket.decline', 'action_ticket.execute')",
    )
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_target_type", "security_audit_events",
        "target_type IN ('ticket', 'document', 'access_request', 'user', 'assistant_chat', 'calendar_request', 'action_ticket')",
    )


def downgrade() -> None:
    raise RuntimeError("Preserve assistant action tickets and their audit records before downgrading.")
