"""Add support access, explicit role grants, and synthetic-account admin scope.

Revision ID: 20261023_0002
Revises: 20261023_0001
Create Date: 2026-10-23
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
revision: str = "20261023_0002"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261023_0001"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None


# Save a group of 9 items as role permission keys.
ROLE_PERMISSION_KEYS = (
    # Use “ticket.create.own” in the operation started above.
    "ticket.create.own",
    # Use “ticket.read.own” in the operation started above.
    "ticket.read.own",
    # Use “ticket.comment.own” in the operation started above.
    "ticket.comment.own",
    # Use “ticket.read.synthetic” in the operation started above.
    "ticket.read.synthetic",
    # Use “ticket.comment.synthetic” in the operation started above.
    "ticket.comment.synthetic",
    # Use “demo_accounts.read” in the operation started above.
    "demo_accounts.read",
    # Use “demo_accounts.create” in the operation started above.
    "demo_accounts.create",
    # Use “demo_accounts.assign_role” in the operation started above.
    "demo_accounts.assign_role",
    # Use “demo_accounts.set_active” in the operation started above.
    "demo_accounts.set_active",
)


# Add individual permission keys and connect them to roles. This lets ticket handlers check a specific
# action and scope, and it lets the demo expose account administration through explicit grants.
def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Run add column.
    op.add_column(
        # Use “users” in the operation started above.
        "users",
        # Use column using “is_synthetic”, boolean on sa on sa in the operation started above.
        sa.Column(
            # Use “is_synthetic” in the operation started above.
            "is_synthetic",
            # Use boolean on sa in the operation started above.
            sa.Boolean(),
            # Give this call no for nullable.
            nullable=False,
            # Give this call false on sa for server default.
            server_default=sa.false(),
        ),
    )
    # Run text using a database update involving users on sa.
    op.execute(
        # Use text using a database update involving users on sa in the operation started above.
        sa.text(
            # Change the matching records in the users table. The WHERE conditions decide which rows
            # qualify.
            """
            UPDATE users
            SET is_synthetic = TRUE
            WHERE identity_subject IN (
                'employee.demo', 'administrator.demo', 'approver.demo'
            )
            """
        )
    )

    # Run bindparams using role ID set to a standard unique ID using “00000000-0000-4000-8000-000000000004” on text using a database insert involving roles on sa.
    op.execute(
        # Use bindparams using role ID set to a standard unique ID using “00000000-0000-4000-8000-000000000004” on text using a database insert involving roles on sa in the operation started above.
        sa.text(
            # Add a row to the roles table. Apply the stated update if the insert hits an existing key.
            """
            INSERT INTO roles (role_id, role_key, display_name)
            VALUES (
                :role_id,
                'support',
                'Support'
            )
            ON CONFLICT (role_key) DO NOTHING
            """
        ).bindparams(
            # Give this call a standard unique ID using “00000000-0000-4000-8000-000000000004” for role ID.
            role_id=UUID("00000000-0000-4000-8000-000000000004")
        )
    )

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
        # Use a record with “permission_id”, “permission_key”, “description” for each index and key and description in enumerate using a group of 9 items in the operation started above.
        [
            # Use a record with “permission_id”, “permission_key”, “description” in the operation started above.
            {
                # Put a standard unique ID using text combining “00000000-0000-4000-8000-0000000001” with index in the “permission_id” field.
                "permission_id": UUID(f"00000000-0000-4000-8000-0000000001{index:02d}"),
                # Put key in the “permission_key” field.
                "permission_key": key,
                # Put description in the “description” field.
                "description": description,
            }
            # Use index and key and description in the operation started above.
            for index, (key, description) in enumerate(
                # Use a group of 9 items in the operation started above.
                (
                    # Use “ticket.create.own” and “Create tickets owned by the current user.” in the operation started above.
                    ("ticket.create.own", "Create tickets owned by the current user."),
                    # Use “ticket.read.own” and “Read tickets owned by the current user.” in the operation started above.
                    ("ticket.read.own", "Read tickets owned by the current user."),
                    # Use “ticket.comment.own” and “Comment on tickets owned by the current user.” in the operation started above.
                    ("ticket.comment.own", "Comment on tickets owned by the current user."),
                    # Use “ticket.read.synthetic” and “Read tickets owned by synthetic demo accounts for support.” in the operation started above.
                    (
                        # Use “ticket.read.synthetic” in the operation started above.
                        "ticket.read.synthetic",
                        # Use “Read tickets owned by synthetic demo accounts for support.” in the operation started above.
                        "Read tickets owned by synthetic demo accounts for support.",
                    ),
                    # Use “ticket.comment.synthetic” and “Comment on tickets owned by synthetic demo accounts for support.” in the operation started above.
                    (
                        # Use “ticket.comment.synthetic” in the operation started above.
                        "ticket.comment.synthetic",
                        # Use “Comment on tickets owned by synthetic demo accounts for support.” in the operation started above.
                        "Comment on tickets owned by synthetic demo accounts for support.",
                    ),
                    # Use “demo_accounts.read” and “List synthetic demo accounts.” in the operation started above.
                    ("demo_accounts.read", "List synthetic demo accounts."),
                    # Use “demo_accounts.create” and “Create synthetic demo accounts.” in the operation started above.
                    ("demo_accounts.create", "Create synthetic demo accounts."),
                    # Use “demo_accounts.assign_role” and “Assign one approved role to another synthetic demo account.” in the operation started above.
                    (
                        # Use “demo_accounts.assign_role” in the operation started above.
                        "demo_accounts.assign_role",
                        # Use “Assign one approved role to another synthetic demo account.” in the operation started above.
                        "Assign one approved role to another synthetic demo account.",
                    ),
                    # Use “demo_accounts.set_active” and “Activate or deactivate another synthetic demo account.” in the operation started above.
                    (
                        # Use “demo_accounts.set_active” in the operation started above.
                        "demo_accounts.set_active",
                        # Use “Activate or deactivate another synthetic demo account.” in the operation started above.
                        "Activate or deactivate another synthetic demo account.",
                    ),
                ),
                # Give this call 1 for start.
                start=1,
            )
        ],
    )

    # Run text using a database insert involving role permissions, roles, permissions on sa.
    op.execute(
        # Use text using a database insert involving role permissions, roles, permissions on sa in the operation started above.
        sa.text(
            # Add a row to the role_permissions table. Leave the existing row alone if the new row would
            # conflict with it. The WHERE conditions decide which rows qualify.
            """
            INSERT INTO role_permissions (role_id, permission_id)
            SELECT r.role_id, p.permission_id
            FROM roles AS r
            CROSS JOIN permissions AS p
            WHERE (
                r.role_key = 'employee'
                AND p.permission_key IN (
                    'ticket.create.own', 'ticket.read.own', 'ticket.comment.own'
                )
            ) OR (
                r.role_key = 'support'
                AND p.permission_key IN (
                    'ticket.read.synthetic', 'ticket.comment.synthetic'
                )
            ) OR (
                r.role_key = 'administrator'
                AND p.permission_key IN (
                    'demo_accounts.read', 'demo_accounts.create',
                    'demo_accounts.assign_role', 'demo_accounts.set_active'
                )
            )
            ON CONFLICT DO NOTHING
            """
        )
    )

    # Create table.
    op.create_table(
        # Use “demo_account_audit_events” in the operation started above.
        "demo_account_audit_events",
        # Give this call yes for primary key.
        sa.Column("event_id", postgresql.UUID(as_uuid=True), primary_key=True),
        # Use column using “actor_user_id”, a standard unique ID using as uuid set to yes on postgresql, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “actor_user_id” in the operation started above.
            "actor_user_id",
            # Give this call yes for as uuid.
            postgresql.UUID(as_uuid=True),
            # Give this call “RESTRICT” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            # Give this call no for nullable.
            nullable=False,
        ),
        # Use column using “target_user_id”, a standard unique ID using as uuid set to yes on postgresql, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “target_user_id” in the operation started above.
            "target_user_id",
            # Give this call yes for as uuid.
            postgresql.UUID(as_uuid=True),
            # Give this call “RESTRICT” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            # Give this call no for nullable.
            nullable=False,
        ),
        # Give this call no for nullable.
        sa.Column("action_key", sa.String(length=64), nullable=False),
        # Use column using “event_details”, jsonb using astext type set to text on sa on postgresql on sa in the operation started above.
        sa.Column(
            # Use “event_details” in the operation started above.
            "event_details",
            # Give this call text on sa for astext type.
            postgresql.JSONB(astext_type=sa.Text()),
            # Give this call no for nullable.
            nullable=False,
            # Give this call text using “'{}'::jsonb” on sa for server default.
            server_default=sa.text("'{}'::jsonb"),
        ),
        # Give this call no for nullable.
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Use check constraint using “action_key IN ('demo_account.created', 'demo_account.roles_changed',…” on sa in the operation started above.
        sa.CheckConstraint(
            # Use “action_key IN ('demo_account.created', 'demo_account.roles_changed',…” in the operation started above.
            "action_key IN ("
            "'demo_account.created', 'demo_account.roles_changed', "
            "'demo_account.activated', 'demo_account.deactivated'"
            ")",
            # Give this call “ck_demo_account_audit_action_key” for name.
            name="ck_demo_account_audit_action_key",
        ),
    )
    # Create index.
    op.create_index(
        # Use “ix_demo_account_audit_events_created_at” in the operation started above.
        "ix_demo_account_audit_events_created_at",
        # Use “demo_account_audit_events” in the operation started above.
        "demo_account_audit_events",
        # Use “created_at” in the operation started above.
        ["created_at"],
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using a database read involving user roles, roles on sa as support accounts.
    support_accounts = bind.execute(
        # Use text using a database read involving user roles, roles on sa in the operation started above.
        sa.text(
            # Read matching data from the user_roles table. The WHERE conditions decide which rows qualify.
            """
            SELECT count(*)
            FROM user_roles AS ur
            JOIN roles AS r ON r.role_id = ur.role_id
            WHERE r.role_key = 'support'
            """
        )
    ).scalar_one()
    # Save scalar one on the result of running text using “SELECT count(*) FROM demo_account_audit_events” on sa as audit events.
    audit_events = bind.execute(
        # Use text using “SELECT count(*) FROM demo_account_audit_events” on sa in the operation started above.
        sa.text("SELECT count(*) FROM demo_account_audit_events")
    ).scalar_one()
    # Save scalar one on the result of running text using a database read involving users on sa as additional synthetic accounts.
    additional_synthetic_accounts = bind.execute(
        # Use text using a database read involving users on sa in the operation started above.
        sa.text(
            # Read matching data from the users table. The WHERE conditions decide which rows qualify.
            """
            SELECT count(*)
            FROM users
            WHERE is_synthetic
              AND identity_subject NOT IN (
                  'employee.demo', 'administrator.demo', 'approver.demo'
              )
            """
        )
    ).scalar_one()
    # Continue here if support accounts or audit events or additional synthetic accounts.
    if support_accounts or audit_events or additional_synthetic_accounts:
        # Stop this path by raising runtime error using “This revision contains support assignments, synthetic-account marker…”.
        raise RuntimeError(
            # Use “This revision contains support assignments, synthetic-account marker…” in the operation started above.
            "This revision contains support assignments, synthetic-account "
            "markers, or audit records. Preserve them by keeping this revision applied."
        )

    # Run drop index.
    op.drop_index(
        # Use “ix_demo_account_audit_events_created_at” in the operation started above.
        "ix_demo_account_audit_events_created_at",
        # Give this call “demo_account_audit_events” for table name.
        table_name="demo_account_audit_events",
    )
    # Run drop table using “demo_account_audit_events”.
    op.drop_table("demo_account_audit_events")
    # Run bindparams using permission keys set to a list made from role permission keys on text using a database deletion involving role permissions, permissions on sa.
    op.execute(
        # Use bindparams using permission keys set to a list made from role permission keys on text using a database deletion involving role permissions, permissions on sa in the operation started above.
        sa.text(
            # Remove the matching records from the role_permissions table. The WHERE conditions decide
            # which rows qualify.
            """
            DELETE FROM role_permissions
            WHERE permission_id IN (
                SELECT permission_id
                FROM permissions
                WHERE permission_key = ANY(:permission_keys)
            )
            """
        # Give this call a list made from role permission keys for permission keys.
        ).bindparams(permission_keys=list(ROLE_PERMISSION_KEYS))
    )
    # Run text using “DELETE FROM roles WHERE role_key = 'support'” on sa.
    op.execute(sa.text("DELETE FROM roles WHERE role_key = 'support'"))
    # Run bindparams using permission keys set to a list made from role permission keys on text using “DELETE FROM permissions WHERE permission_key = ANY(:permission_keys)” on sa.
    op.execute(
        # Use bindparams using permission keys set to a list made from role permission keys on text using “DELETE FROM permissions WHERE permission_key = ANY(:permission_keys)” on sa in the operation started above.
        sa.text(
            # Remove the matching records from the permissions table. The WHERE conditions decide which
            # rows qualify.
            "DELETE FROM permissions WHERE permission_key = ANY(:permission_keys)"
        # Give this call a list made from role permission keys for permission keys.
        ).bindparams(permission_keys=list(ROLE_PERMISSION_KEYS))
    )
    # Run drop column using “users”.
    op.drop_column("users", "is_synthetic")
