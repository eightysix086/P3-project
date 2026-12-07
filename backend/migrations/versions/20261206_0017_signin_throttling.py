"""Throttle password checks and record anonymous sign-in denials."""

# Bring in op for changing the database structure in order.
from alembic import op
# Make text available in this file.
from sqlalchemy import text

# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision = "20261206_0017"
# Point Alembic to the migration that comes immediately before this one.
down_revision = "20261206_0016"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on = None


# Store sign-in counters in PostgreSQL so concurrent requests share the same attempt limit. Allow the audit
# trail to represent a blocked attempt before an account has been authenticated.
def upgrade() -> None:
    # Run a table definition involving login rate limit windows.
    op.execute("""
        CREATE TABLE login_rate_limit_windows (
            client_key bytea PRIMARY KEY,
            window_started_at timestamptz NOT NULL,
            request_count integer NOT NULL CHECK (request_count > 0)
        )
    """)
    # Run alter column using “security_audit_events”.
    op.alter_column("security_audit_events", "actor_user_id", nullable=True)
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_anonymous_login” in the operation started above.
        "ck_security_audit_anonymous_login", "security_audit_events",
        # Use “actor_user_id IS NOT NULL OR (operation_key = 'authentication.login'…” in the operation started above.
        "actor_user_id IS NOT NULL OR (operation_key = 'authentication.login' AND outcome = 'denied')",
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    # Save scalar one on the result of running text using “SELECT EXISTS (SELECT 1 FROM security_audit_events WHERE actor_user_…” as failures.
    failures = op.get_bind().execute(text(
        # Read matching data from the security_audit_events table. The WHERE conditions decide which rows
        # qualify.
        "SELECT EXISTS (SELECT 1 FROM security_audit_events WHERE actor_user_id IS NULL)"
    )).scalar_one()
    # Continue here if failures.
    if failures:
        # Stop this path by raising runtime error using “Preserve anonymous sign-in audit records before downgrading.”.
        raise RuntimeError("Preserve anonymous sign-in audit records before downgrading.")
    # Run drop constraint using “ck_security_audit_anonymous_login”.
    op.drop_constraint("ck_security_audit_anonymous_login", "security_audit_events", type_="check")
    # Run alter column using “security_audit_events”.
    op.alter_column("security_audit_events", "actor_user_id", nullable=False)
    # Run drop table using “login_rate_limit_windows”.
    op.drop_table("login_rate_limit_windows")
