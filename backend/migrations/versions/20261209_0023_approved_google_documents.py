"""Track approved Google Docs creation without changing earlier tickets."""

from alembic import op

revision = "20261209_0023"
down_revision = "20261209_0022"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Preserve the ID independently of the final result so a partial external
    # write can be reconciled without issuing another create request.
    op.execute("""
        ALTER TABLE assistant_action_tickets
            DROP CONSTRAINT assistant_action_tickets_operation_check,
            DROP CONSTRAINT assistant_action_tickets_check,
            ADD COLUMN drive_file_id text UNIQUE,
            ADD CONSTRAINT ck_assistant_action_operation CHECK (
                operation IN ('calendar.create', 'document.create', 'google.document.create', 'support.create')
            ),
            ADD CONSTRAINT ck_assistant_action_google_binding CHECK (
                (operation IN ('calendar.create', 'google.document.create')) = (google_subject IS NOT NULL)
            ),
            ADD CONSTRAINT ck_assistant_action_drive_reference CHECK (
                drive_file_id IS NULL OR (operation = 'google.document.create' AND status IN ('approved', 'executed', 'failed'))
            );
        ALTER TABLE google_drive_selections ADD COLUMN provider_created_at timestamptz;
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve approved Google document references before downgrading.")
