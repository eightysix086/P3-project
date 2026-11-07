"""Create users, roles, tickets, and ticket comments.

Revision ID: 20261023_0001
Revises: None
Create Date: 2026-10-23
"""

from typing import Sequence
from uuid import UUID

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261023_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid_type = postgresql.UUID(as_uuid=True)
timestamp_type = sa.DateTime(timezone=True)


def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.create_table(
        "users",
        sa.Column("user_id", uuid_type, primary_key=True),
        sa.Column("identity_subject", sa.String(length=255), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=True),
        # Local synthetic login only; this stores an Argon2 hash, never a password.
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("identity_subject", name="uq_users_identity_subject"),
        sa.CheckConstraint("length(identity_subject) > 0", name="ck_users_identity_subject_nonempty"),
        sa.CheckConstraint("length(display_name) > 0", name="ck_users_display_name_nonempty"),
    )

    op.create_table(
        "roles",
        sa.Column("role_id", uuid_type, primary_key=True),
        sa.Column("role_key", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("role_key", name="uq_roles_role_key"),
    )

    op.create_table(
        "permissions",
        sa.Column("permission_id", uuid_type, primary_key=True),
        sa.Column("permission_key", sa.String(length=128), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.UniqueConstraint("permission_key", name="uq_permissions_permission_key"),
    )

    op.create_table(
        "user_roles",
        sa.Column(
            "user_id",
            uuid_type,
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "role_id",
            uuid_type,
            sa.ForeignKey("roles.role_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "assigned_by_user_id",
            uuid_type,
            sa.ForeignKey("users.user_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("assigned_at", timestamp_type, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"])

    op.create_table(
        "role_permissions",
        sa.Column(
            "role_id",
            uuid_type,
            sa.ForeignKey("roles.role_id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "permission_id",
            uuid_type,
            sa.ForeignKey("permissions.permission_id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])

    role_table = sa.table(
        "roles",
        sa.column("role_id", uuid_type),
        sa.column("role_key", sa.String()),
        sa.column("display_name", sa.String()),
    )
    op.bulk_insert(
        role_table,
        [
            {
                "role_id": UUID("00000000-0000-4000-8000-000000000001"),
                "role_key": "employee",
                "display_name": "Employee",
            },
            {
                "role_id": UUID("00000000-0000-4000-8000-000000000002"),
                "role_key": "administrator",
                "display_name": "Administrator",
            },
            {
                "role_id": UUID("00000000-0000-4000-8000-000000000003"),
                "role_key": "human_approver",
                "display_name": "Human Approver",
            },
        ],
    )

    op.create_table(
        "tickets",
        sa.Column("ticket_id", uuid_type, primary_key=True),
        sa.Column("ticket_number", sa.String(length=32), nullable=False),
        sa.Column(
            "created_by_user_id",
            uuid_type,
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "owner_user_id",
            uuid_type,
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "assignee_user_id",
            uuid_type,
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            nullable=True,
        ),
        sa.Column("subject", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        # Priority remains unset until the design defines its allow-list.
        sa.Column("priority", sa.String(length=32), nullable=True),
        # The only initialized state is open. No transitions are approved yet.
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("ticket_number", name="uq_tickets_ticket_number"),
        sa.CheckConstraint("length(subject) > 0", name="ck_tickets_subject_nonempty"),
        sa.CheckConstraint("length(description) > 0", name="ck_tickets_description_nonempty"),
        sa.CheckConstraint("priority IS NULL", name="ck_tickets_priority_unset"),
        sa.CheckConstraint("status = 'open'", name="ck_tickets_status_open_only"),
    )
    op.create_index(
        "ix_tickets_owner_created_at",
        "tickets",
        ["owner_user_id", "created_at"],
    )
    op.create_index("ix_tickets_assignee_user_id", "tickets", ["assignee_user_id"])

    op.create_table(
        "ticket_comments",
        sa.Column("comment_id", uuid_type, primary_key=True),
        sa.Column(
            "ticket_id",
            uuid_type,
            sa.ForeignKey("tickets.ticket_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "author_user_id",
            uuid_type,
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        sa.Column("source_channel", sa.String(length=16), nullable=False, server_default="web"),
        sa.Column("correlation_id", uuid_type, nullable=False),
        sa.CheckConstraint("length(body) > 0", name="ck_ticket_comments_body_nonempty"),
        sa.CheckConstraint(
            "source_channel IN ('web', 'agent')",
            name="ck_ticket_comments_source_channel",
        ),
    )
    op.create_index(
        "ix_ticket_comments_ticket_created_at",
        "ticket_comments",
        ["ticket_id", "created_at"],
    )


def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.drop_index("ix_ticket_comments_ticket_created_at", table_name="ticket_comments")
    op.drop_table("ticket_comments")
    op.drop_index("ix_tickets_assignee_user_id", table_name="tickets")
    op.drop_index("ix_tickets_owner_created_at", table_name="tickets")
    op.drop_table("tickets")
    op.drop_index("ix_role_permissions_permission_id", table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_index("ix_user_roles_role_id", table_name="user_roles")
    op.drop_table("user_roles")
    op.drop_table("permissions")
    op.drop_table("roles")
    op.drop_table("users")
