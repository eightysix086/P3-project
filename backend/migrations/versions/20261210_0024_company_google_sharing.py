"""Allow owner-confirmed Google reader sharing without rewriting existing tickets."""

from alembic import op

revision = "20261210_0024"
down_revision = "20261209_0023"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE assistant_action_tickets
            DROP CONSTRAINT ck_assistant_action_operation,
            DROP CONSTRAINT ck_assistant_action_google_binding,
            ADD CONSTRAINT ck_assistant_action_operation CHECK (
                operation IN ('calendar.create', 'document.create', 'google.document.create',
                              'google.document.share', 'support.create')
            ),
            ADD CONSTRAINT ck_assistant_action_google_binding CHECK (
                (operation IN ('calendar.create', 'google.document.create', 'google.document.share'))
                = (google_subject IS NOT NULL)
            );
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve approved Google sharing tickets before downgrading.")
