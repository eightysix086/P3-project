"""Store revocable sessions and single-use Google Calendar approvals."""

# Bring in op for changing the database structure in order.
from alembic import op

# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision = "20261206_0015"
# Point Alembic to the migration that comes immediately before this one.
down_revision = "20261206_0014"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on = None


# Store login sessions in the database so deletion can revoke them even before the cookie expires. Add the
# Calendar approval records that associate a draft with a local account, a Google account and a one-time
# state.
def upgrade() -> None:
    # Run a table definition involving auth sessions.
    op.execute("""
        CREATE TABLE auth_sessions (
            session_id uuid PRIMARY KEY,
            user_id uuid NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            expires_at timestamptz NOT NULL
        )
    """)
    # Run “CREATE INDEX ix_auth_sessions_user ON auth_sessions (user_id)”.
    op.execute("CREATE INDEX ix_auth_sessions_user ON auth_sessions (user_id)")
    # Run a table definition involving calendar event approvals.
    op.execute("""
        CREATE TABLE calendar_event_approvals (
            draft_id uuid PRIMARY KEY,
            owner_user_id uuid NOT NULL REFERENCES users(user_id) ON DELETE CASCADE,
            google_subject text NOT NULL,
            operation text NOT NULL CHECK (operation = 'google.calendar.create'),
            parameters jsonb NOT NULL,
            expires_at timestamptz NOT NULL,
            approved_at timestamptz,
            consumed_at timestamptz,
            CHECK (consumed_at IS NULL OR approved_at IS NOT NULL)
        )
    """)
    # Run a database insert involving permissions.
    op.execute("""
        INSERT INTO permissions (permission_id, permission_key, description)
        VALUES ('00000000-0000-4000-8000-000000001033', 'google.calendar.create',
                'Confirm and create events on the connected primary calendar.')
    """)
    # Run a database insert involving role permissions, roles.
    op.execute("""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT role_id, '00000000-0000-4000-8000-000000001033'
        FROM roles WHERE role_key IN ('administrator', 'support', 'employee')
    """)


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    # Run “DELETE FROM role_permissions WHERE permission_id = '00000000-0000-40…”.
    op.execute("DELETE FROM role_permissions WHERE permission_id = '00000000-0000-4000-8000-000000001033'")
    # Run “DELETE FROM permissions WHERE permission_key = 'google.calendar.crea…”.
    op.execute("DELETE FROM permissions WHERE permission_key = 'google.calendar.create'")
    # Run drop table using “calendar_event_approvals”.
    op.drop_table("calendar_event_approvals")
    # Run drop table using “auth_sessions”.
    op.drop_table("auth_sessions")
