"""Keep Calendar previews and their lifecycle available in saved chats."""

# Bring in op for changing the database structure in order.
from alembic import op

# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision = "20261206_0019"
# Point Alembic to the migration that comes immediately before this one.
down_revision = "20261206_0018"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on = None


# Record Calendar draft references with chat messages and track more of the draft’s lifecycle. When a chat
# is reopened, the backend can use those references to recover the current preview state.
def upgrade() -> None:
    # Run a change to a database table involving assistant messages, calendar event approvals.
    op.execute("""
        ALTER TABLE assistant_messages
        ADD COLUMN calendar_draft_ids uuid[] NOT NULL DEFAULT '{}';
        ALTER TABLE calendar_event_approvals
        ADD COLUMN cancelled_at timestamptz,
        ADD COLUMN completed_at timestamptz,
        ADD CONSTRAINT ck_calendar_draft_lifecycle CHECK (
            (cancelled_at IS NULL OR consumed_at IS NULL)
            AND (completed_at IS NULL OR consumed_at IS NOT NULL)
        );
    """)


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    # Stop this path by raising runtime error using “Preserve Calendar cancellation and execution state before downgradin…”.
    raise RuntimeError("Preserve Calendar cancellation and execution state before downgrading.")
