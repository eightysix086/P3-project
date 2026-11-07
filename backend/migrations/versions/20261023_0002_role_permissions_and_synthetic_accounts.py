"""Add support access, explicit role grants, and synthetic-account admin scope.

Revision ID: 20261023_0002
Revises: 20261023_0001
Create Date: 2026-10-23
"""

from typing import Sequence
from uuid import UUID

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261023_0002"
down_revision: str | None = "20261023_0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


ROLE_PERMISSION_KEYS = (
    "ticket.create.own",
    "ticket.read.own",
    "ticket.comment.own",
    "ticket.read.synthetic",
    "ticket.comment.synthetic",
    "demo_accounts.read",
    "demo_accounts.create",
    "demo_accounts.assign_role",
    "demo_accounts.set_active",
)


def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.add_column(
        "users",
        sa.Column(
            "is_synthetic",
            sa.Boolean(),
            nullable=False,
            server_default=sa.false(),
        ),
    )
    op.execute(
        sa.text(
            """
            UPDATE users
            SET is_synthetic = TRUE
            WHERE identity_subject IN (
                'employee.demo', 'administrator.demo', 'approver.demo'
            )
            """
        )
    )

    op.execute(
        sa.text(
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
            role_id=UUID("00000000-0000-4000-8000-000000000004")
        )
    )

    permission_table = sa.table(
        "permissions",
        sa.column("permission_id", postgresql.UUID(as_uuid=True)),
        sa.column("permission_key", sa.String()),
        sa.column("description", sa.Text()),
    )
    op.bulk_insert(
        permission_table,
        [
            {
                "permission_id": UUID(f"00000000-0000-4000-8000-0000000001{index:02d}"),
                "permission_key": key,
                "description": description,
            }
            for index, (key, description) in enumerate(
                (
                    ("ticket.create.own", "Create tickets owned by the current user."),
                    ("ticket.read.own", "Read tickets owned by the current user."),
                    ("ticket.comment.own", "Comment on tickets owned by the current user."),
                    (
                        "ticket.read.synthetic",
                        "Read tickets owned by synthetic demo accounts for support.",
                    ),
                    (
                        "ticket.comment.synthetic",
                        "Comment on tickets owned by synthetic demo accounts for support.",
                    ),
                    ("demo_accounts.read", "List synthetic demo accounts."),
                    ("demo_accounts.create", "Create synthetic demo accounts."),
                    (
                        "demo_accounts.assign_role",
                        "Assign one approved role to another synthetic demo account.",
                    ),
                    (
                        "demo_accounts.set_active",
                        "Activate or deactivate another synthetic demo account.",
                    ),
                ),
                start=1,
            )
        ],
    )

    # The named permissions are the only grants used by this demo milestone.
    # Existing identities and role links remain untouched.
    op.execute(
        sa.text(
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

    op.create_table(
        "demo_account_audit_events",
        sa.Column("event_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "actor_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "target_user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("action_key", sa.String(length=64), nullable=False),
        sa.Column(
            "event_details",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default=sa.text("'{}'::jsonb"),
        ),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint(
            "action_key IN ("
            "'demo_account.created', 'demo_account.roles_changed', "
            "'demo_account.activated', 'demo_account.deactivated'"
            ")",
            name="ck_demo_account_audit_action_key",
        ),
    )
    op.create_index(
        "ix_demo_account_audit_events_created_at",
        "demo_account_audit_events",
        ["created_at"],
    )


def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    bind = op.get_bind()
    support_accounts = bind.execute(
        sa.text(
            """
            SELECT count(*)
            FROM user_roles AS ur
            JOIN roles AS r ON r.role_id = ur.role_id
            WHERE r.role_key = 'support'
            """
        )
    ).scalar_one()
    audit_events = bind.execute(
        sa.text("SELECT count(*) FROM demo_account_audit_events")
    ).scalar_one()
    additional_synthetic_accounts = bind.execute(
        sa.text(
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
    if support_accounts or audit_events or additional_synthetic_accounts:
        raise RuntimeError(
            "This revision contains support assignments, synthetic-account "
            "markers, or audit records. Preserve them by keeping this revision applied."
        )

    # Apply the schema change in Alembic order so this revision remains reversible.
    op.drop_index(
        "ix_demo_account_audit_events_created_at",
        table_name="demo_account_audit_events",
    )
    op.drop_table("demo_account_audit_events")
    op.execute(
        sa.text(
            """
            DELETE FROM role_permissions
            WHERE permission_id IN (
                SELECT permission_id
                FROM permissions
                WHERE permission_key = ANY(:permission_keys)
            )
            """
        ).bindparams(permission_keys=list(ROLE_PERMISSION_KEYS))
    )
    op.execute(sa.text("DELETE FROM roles WHERE role_key = 'support'"))
    op.execute(
        sa.text(
            "DELETE FROM permissions WHERE permission_key = ANY(:permission_keys)"
        ).bindparams(permission_keys=list(ROLE_PERMISSION_KEYS))
    )
    op.drop_column("users", "is_synthetic")
