"""Save bounded per-chat workflow state and allow audited ticket replacement."""

from alembic import op

revision = "20261212_0027"
down_revision = "20261211_0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE assistant_messages ADD COLUMN workflow_state jsonb NOT NULL DEFAULT '{}'::jsonb;
        ALTER TABLE assistant_messages ADD CONSTRAINT ck_assistant_workflow_state
            CHECK (jsonb_typeof(workflow_state) = 'object' AND octet_length(workflow_state::text) <= 8192);
        ALTER TABLE assistant_action_tickets DROP CONSTRAINT assistant_action_tickets_status_check;
        ALTER TABLE assistant_action_tickets ADD CONSTRAINT assistant_action_tickets_status_check
            CHECK (status IN ('pending', 'approved', 'declined', 'executed', 'failed', 'expired', 'superseded'));
        DO $$ DECLARE old_check text; BEGIN
            SELECT pg_get_expr(conbin, conrelid) INTO STRICT old_check FROM pg_constraint
            WHERE conrelid = 'security_audit_events'::regclass AND conname = 'ck_security_audit_operation_key';
            ALTER TABLE security_audit_events DROP CONSTRAINT ck_security_audit_operation_key;
            EXECUTE format('ALTER TABLE security_audit_events ADD CONSTRAINT ck_security_audit_operation_key '
                           'CHECK ((%s) OR operation_key = %L)', old_check, 'action_ticket.supersede');
        END $$;
    """)


def downgrade() -> None:
    raise RuntimeError("Archive saved workflows and superseded action tickets before downgrading.")
