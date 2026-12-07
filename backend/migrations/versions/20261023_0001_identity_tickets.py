"""Create users, roles, tickets, and ticket comments.

Revision ID: 20261023_0001
Revises: None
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
revision: str = "20261023_0001"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = None
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None

# Save a standard unique ID using as uuid set to yes on postgresql as uuid type.
uuid_type = postgresql.UUID(as_uuid=True)
# Save date time using timezone set to yes on sa as timestamp type.
timestamp_type = sa.DateTime(timezone=True)


# Start with the tables a support portal needs. A user can have roles and own tickets, and each comment
# points to its ticket and author. A foreign key is a database rule that keeps those links pointed at real
# rows. Write the upgrade that builds the starting structure and the downgrade that reverses it.
def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Create table.
    op.create_table(
        # Use “users” in the operation started above.
        "users",
        # Give this call yes for primary key.
        sa.Column("user_id", uuid_type, primary_key=True),
        # Give this call no for nullable.
        sa.Column("identity_subject", sa.String(length=255), nullable=False),
        # Give this call no for nullable.
        sa.Column("display_name", sa.String(length=120), nullable=False),
        # Give this call yes for nullable.
        sa.Column("email", sa.String(length=254), nullable=True),
        # Give this call no for nullable.
        sa.Column("password_hash", sa.Text(), nullable=False),
        # Give this call no for nullable.
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        # Give this call no for nullable.
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        # Give this call no for nullable.
        sa.Column("updated_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        # Give this call “uq_users_identity_subject” for name.
        sa.UniqueConstraint("identity_subject", name="uq_users_identity_subject"),
        # Give this call “ck_users_identity_subject_nonempty” for name.
        sa.CheckConstraint("length(identity_subject) > 0", name="ck_users_identity_subject_nonempty"),
        # Give this call “ck_users_display_name_nonempty” for name.
        sa.CheckConstraint("length(display_name) > 0", name="ck_users_display_name_nonempty"),
    )

    # Create table.
    op.create_table(
        # Use “roles” in the operation started above.
        "roles",
        # Give this call yes for primary key.
        sa.Column("role_id", uuid_type, primary_key=True),
        # Give this call no for nullable.
        sa.Column("role_key", sa.String(length=64), nullable=False),
        # Give this call no for nullable.
        sa.Column("display_name", sa.String(length=120), nullable=False),
        # Give this call no for nullable.
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        # Give this call no for nullable.
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        # Give this call “uq_roles_role_key” for name.
        sa.UniqueConstraint("role_key", name="uq_roles_role_key"),
    )

    # Create table.
    op.create_table(
        # Use “permissions” in the operation started above.
        "permissions",
        # Give this call yes for primary key.
        sa.Column("permission_id", uuid_type, primary_key=True),
        # Give this call no for nullable.
        sa.Column("permission_key", sa.String(length=128), nullable=False),
        # Give this call no for nullable.
        sa.Column("description", sa.Text(), nullable=False),
        # Give this call “uq_permissions_permission_key” for name.
        sa.UniqueConstraint("permission_key", name="uq_permissions_permission_key"),
    )

    # Create table.
    op.create_table(
        # Use “user_roles” in the operation started above.
        "user_roles",
        # Use column using “user_id”, uuid type, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “user_id” in the operation started above.
            "user_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “CASCADE” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="CASCADE"),
            # Give this call yes for primary key.
            primary_key=True,
        ),
        # Use column using “role_id”, uuid type, foreign key using “roles.role_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “role_id” in the operation started above.
            "role_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “CASCADE” for ondelete.
            sa.ForeignKey("roles.role_id", ondelete="CASCADE"),
            # Give this call yes for primary key.
            primary_key=True,
        ),
        # Use column using “assigned_by_user_id”, uuid type, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “assigned_by_user_id” in the operation started above.
            "assigned_by_user_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “SET NULL” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="SET NULL"),
            # Give this call yes for nullable.
            nullable=True,
        ),
        # Give this call no for nullable.
        sa.Column("assigned_at", timestamp_type, nullable=False, server_default=sa.func.now()),
    )
    # Create index using “ix_user_roles_role_id”.
    op.create_index("ix_user_roles_role_id", "user_roles", ["role_id"])

    # Create table.
    op.create_table(
        # Use “role_permissions” in the operation started above.
        "role_permissions",
        # Use column using “role_id”, uuid type, foreign key using “roles.role_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “role_id” in the operation started above.
            "role_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “CASCADE” for ondelete.
            sa.ForeignKey("roles.role_id", ondelete="CASCADE"),
            # Give this call yes for primary key.
            primary_key=True,
        ),
        # Use column using “permission_id”, uuid type, foreign key using “permissions.permission_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “permission_id” in the operation started above.
            "permission_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “CASCADE” for ondelete.
            sa.ForeignKey("permissions.permission_id", ondelete="CASCADE"),
            # Give this call yes for primary key.
            primary_key=True,
        ),
    )
    # Create index using “ix_role_permissions_permission_id”.
    op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])

    # Save table using “roles”, column using “role_id”, uuid type on sa, column using “role_key”, string on sa on sa on sa as role table.
    role_table = sa.table(
        # Use “roles” in the operation started above.
        "roles",
        # Use column using “role_id”, uuid type on sa in the operation started above.
        sa.column("role_id", uuid_type),
        # Use column using “role_key”, string on sa on sa in the operation started above.
        sa.column("role_key", sa.String()),
        # Use column using “display_name”, string on sa on sa in the operation started above.
        sa.column("display_name", sa.String()),
    )
    # Run bulk insert.
    op.bulk_insert(
        # Use role table in the operation started above.
        role_table,
        # Use a record with “role_id”, “role_key”, “display_name” and a record with “role_id”, “role_key”, “display_name” and a record with “role_id”, “role_key”, “display_name” in the operation started above.
        [
            # Use a record with “role_id”, “role_key”, “display_name” in the operation started above.
            {
                # Put a standard unique ID using “00000000-0000-4000-8000-000000000001” in the “role_id” field.
                "role_id": UUID("00000000-0000-4000-8000-000000000001"),
                # Put “employee” in the “role_key” field.
                "role_key": "employee",
                # Put “Employee” in the “display_name” field.
                "display_name": "Employee",
            },
            # Use a record with “role_id”, “role_key”, “display_name” in the operation started above.
            {
                # Put a standard unique ID using “00000000-0000-4000-8000-000000000002” in the “role_id” field.
                "role_id": UUID("00000000-0000-4000-8000-000000000002"),
                # Put “administrator” in the “role_key” field.
                "role_key": "administrator",
                # Put “Administrator” in the “display_name” field.
                "display_name": "Administrator",
            },
            # Use a record with “role_id”, “role_key”, “display_name” in the operation started above.
            {
                # Put a standard unique ID using “00000000-0000-4000-8000-000000000003” in the “role_id” field.
                "role_id": UUID("00000000-0000-4000-8000-000000000003"),
                # Put “human_approver” in the “role_key” field.
                "role_key": "human_approver",
                # Put “Human Approver” in the “display_name” field.
                "display_name": "Human Approver",
            },
        ],
    )

    # Create table.
    op.create_table(
        # Use “tickets” in the operation started above.
        "tickets",
        # Give this call yes for primary key.
        sa.Column("ticket_id", uuid_type, primary_key=True),
        # Give this call no for nullable.
        sa.Column("ticket_number", sa.String(length=32), nullable=False),
        # Use column using “created_by_user_id”, uuid type, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “created_by_user_id” in the operation started above.
            "created_by_user_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “RESTRICT” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            # Give this call no for nullable.
            nullable=False,
        ),
        # Use column using “owner_user_id”, uuid type, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “owner_user_id” in the operation started above.
            "owner_user_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “RESTRICT” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            # Give this call no for nullable.
            nullable=False,
        ),
        # Use column using “assignee_user_id”, uuid type, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “assignee_user_id” in the operation started above.
            "assignee_user_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “RESTRICT” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            # Give this call yes for nullable.
            nullable=True,
        ),
        # Give this call no for nullable.
        sa.Column("subject", sa.String(length=200), nullable=False),
        # Give this call no for nullable.
        sa.Column("description", sa.Text(), nullable=False),
        # Give this call yes for nullable.
        sa.Column("priority", sa.String(length=32), nullable=True),
        # Give this call no for nullable.
        sa.Column("status", sa.String(length=32), nullable=False, server_default="open"),
        # Give this call no for nullable.
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        # Give this call no for nullable.
        sa.Column("updated_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        # Give this call “uq_tickets_ticket_number” for name.
        sa.UniqueConstraint("ticket_number", name="uq_tickets_ticket_number"),
        # Give this call “ck_tickets_subject_nonempty” for name.
        sa.CheckConstraint("length(subject) > 0", name="ck_tickets_subject_nonempty"),
        # Give this call “ck_tickets_description_nonempty” for name.
        sa.CheckConstraint("length(description) > 0", name="ck_tickets_description_nonempty"),
        # Give this call “ck_tickets_priority_unset” for name.
        sa.CheckConstraint("priority IS NULL", name="ck_tickets_priority_unset"),
        # Give this call “ck_tickets_status_open_only” for name.
        sa.CheckConstraint("status = 'open'", name="ck_tickets_status_open_only"),
    )
    # Create index.
    op.create_index(
        # Use “ix_tickets_owner_created_at” in the operation started above.
        "ix_tickets_owner_created_at",
        # Use “tickets” in the operation started above.
        "tickets",
        # Use “owner_user_id” and “created_at” in the operation started above.
        ["owner_user_id", "created_at"],
    )
    # Create index using “ix_tickets_assignee_user_id”.
    op.create_index("ix_tickets_assignee_user_id", "tickets", ["assignee_user_id"])

    # Create table.
    op.create_table(
        # Use “ticket_comments” in the operation started above.
        "ticket_comments",
        # Give this call yes for primary key.
        sa.Column("comment_id", uuid_type, primary_key=True),
        # Use column using “ticket_id”, uuid type, foreign key using “tickets.ticket_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “ticket_id” in the operation started above.
            "ticket_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “RESTRICT” for ondelete.
            sa.ForeignKey("tickets.ticket_id", ondelete="RESTRICT"),
            # Give this call no for nullable.
            nullable=False,
        ),
        # Use column using “author_user_id”, uuid type, foreign key using “users.user_id” on sa on sa in the operation started above.
        sa.Column(
            # Use “author_user_id” in the operation started above.
            "author_user_id",
            # Use uuid type in the operation started above.
            uuid_type,
            # Give this call “RESTRICT” for ondelete.
            sa.ForeignKey("users.user_id", ondelete="RESTRICT"),
            # Give this call no for nullable.
            nullable=False,
        ),
        # Give this call no for nullable.
        sa.Column("body", sa.Text(), nullable=False),
        # Give this call no for nullable.
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        # Give this call no for nullable.
        sa.Column("source_channel", sa.String(length=16), nullable=False, server_default="web"),
        # Give this call no for nullable.
        sa.Column("correlation_id", uuid_type, nullable=False),
        # Give this call “ck_ticket_comments_body_nonempty” for name.
        sa.CheckConstraint("length(body) > 0", name="ck_ticket_comments_body_nonempty"),
        # Use check constraint using “source_channel IN ('web', 'agent')” on sa in the operation started above.
        sa.CheckConstraint(
            # Use “source_channel IN ('web', 'agent')” in the operation started above.
            "source_channel IN ('web', 'agent')",
            # Give this call “ck_ticket_comments_source_channel” for name.
            name="ck_ticket_comments_source_channel",
        ),
    )
    # Create index.
    op.create_index(
        # Use “ix_ticket_comments_ticket_created_at” in the operation started above.
        "ix_ticket_comments_ticket_created_at",
        # Use “ticket_comments” in the operation started above.
        "ticket_comments",
        # Use “ticket_id” and “created_at” in the operation started above.
        ["ticket_id", "created_at"],
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    # Run drop index using “ix_ticket_comments_ticket_created_at”.
    op.drop_index("ix_ticket_comments_ticket_created_at", table_name="ticket_comments")
    # Run drop table using “ticket_comments”.
    op.drop_table("ticket_comments")
    # Run drop index using “ix_tickets_assignee_user_id”.
    op.drop_index("ix_tickets_assignee_user_id", table_name="tickets")
    # Run drop index using “ix_tickets_owner_created_at”.
    op.drop_index("ix_tickets_owner_created_at", table_name="tickets")
    # Run drop table using “tickets”.
    op.drop_table("tickets")
    # Run drop index using “ix_role_permissions_permission_id”.
    op.drop_index("ix_role_permissions_permission_id", table_name="role_permissions")
    # Run drop table using “role_permissions”.
    op.drop_table("role_permissions")
    # Run drop index using “ix_user_roles_role_id”.
    op.drop_index("ix_user_roles_role_id", table_name="user_roles")
    # Run drop table using “user_roles”.
    op.drop_table("user_roles")
    # Run drop table using “permissions”.
    op.drop_table("permissions")
    # Run drop table using “roles”.
    op.drop_table("roles")
    # Run drop table using “users”.
    op.drop_table("users")
