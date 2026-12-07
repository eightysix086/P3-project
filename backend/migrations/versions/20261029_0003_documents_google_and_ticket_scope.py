"""Add role-scoped documents, Google connections, and precise ticket access.

Revision ID: 20261029_0003
Revises: 20261023_0002
Create Date: 2026-10-29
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
revision: str = "20261029_0003"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261023_0002"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | Sequence[str] | None = None

# Save a standard unique ID using as uuid set to yes on postgresql as uuid type.
uuid_type = postgresql.UUID(as_uuid=True)
# Save date time using timezone set to yes on sa as timestamp type.
timestamp_type = sa.DateTime(timezone=True)


# Save a group of 10 items as documents.
DOCUMENTS = (
    # Use a group of 4 items in the operation started above.
    ("synthetic-leadership-brief", "Synthetic Demo: Leadership Brief", "A fictional quarterly overview for the Company X demo. All figures and examples are invented for this local environment.", ("administrator",)),
    # Use a group of 4 items in the operation started above.
    ("synthetic-strategy-snapshot", "Synthetic Demo: Strategy Snapshot", "A fictional strategy summary describing broad demo priorities: reliable service, clear ownership, and thoughtful communication. No real company plans are included.", ("administrator",)),
    # Use a group of 4 items in the operation started above.
    ("synthetic-risk-summary", "Synthetic Demo: Risk Summary", "A fictional risk overview for demonstrating executive-only access. It contains no real systems, people, incidents, or sensitive information.", ("administrator",)),
    # Use a group of 4 items in the operation started above.
    ("synthetic-leadership-notes", "Synthetic Demo: Leadership Notes", "Fictional meeting notes for the Company X demo: review service quality, document decisions, and share follow-up work with the appropriate team.", ("administrator",)),
    # Use a group of 4 items in the operation started above.
    ("synthetic-operating-principles", "Synthetic Demo: Operating Principles", "Fictional leadership principles for this demo: protect customer information, use synthetic data in development, and make decisions through clear review.", ("administrator",)),
    # Use a group of 4 items in the operation started above.
    ("synthetic-support-handoff", "Synthetic Demo: Support Handoff Guide", "Fictional handoff guidance: include a concise summary, the current owner, relevant context, and the next agreed step. Do not include real personal or customer data.", ("administrator", "support")),
    # Use a group of 4 items in the operation started above.
    ("synthetic-escalation-guide", "Synthetic Demo: Escalation Guide", "Fictional support guidance: preserve the report, confirm scope, and route unresolved issues to the appropriate support contact. No real incident procedures are represented.", ("administrator", "support")),
    # Use a group of 4 items in the operation started above.
    ("synthetic-service-coverage", "Synthetic Demo: Service Coverage Overview", "Fictional coverage overview for the local demo. It describes example team responsibilities only and contains no real schedules or contact details.", ("administrator", "support")),
    # Use a group of 4 items in the operation started above.
    ("synthetic-employee-start", "Synthetic Demo: Employee Getting Started", "Fictional onboarding note: use your own demo account, create a ticket for a sample issue, and review only the tickets assigned to your account.", ("administrator", "support", "employee")),
    # Use a group of 4 items in the operation started above.
    ("synthetic-company-directory", "Synthetic Demo: Company Directory", "Fictional directory note: Company X is a demo organization. No real people, email addresses, phone numbers, or departments are listed here.", ("administrator", "support", "employee")),
)

# Save a group of 4 items as permissions.
PERMISSIONS = (
    # Use a standard unique ID using “00000000-0000-4000-8000-000000001010” and “ticket.read.assigned” and “Read tickets assigned to the current support user or explicitly desi…” in the operation started above.
    (UUID("00000000-0000-4000-8000-000000001010"), "ticket.read.assigned", "Read tickets assigned to the current support user or explicitly designated to that user."),
    # Use a standard unique ID using “00000000-0000-4000-8000-000000001011” and “ticket.comment.assigned” and “Comment on tickets assigned to the current support user or explicitl…” in the operation started above.
    (UUID("00000000-0000-4000-8000-000000001011"), "ticket.comment.assigned", "Comment on tickets assigned to the current support user or explicitly designated to that user."),
    # Use a standard unique ID using “00000000-0000-4000-8000-000000001012” and “ticket.read.all” and “Read all tickets as an administrator.” in the operation started above.
    (UUID("00000000-0000-4000-8000-000000001012"), "ticket.read.all", "Read all tickets as an administrator."),
    # Use a standard unique ID using “00000000-0000-4000-8000-000000001013” and “document.read.role” and “Read documents granted to one of the current user's database roles.” in the operation started above.
    (UUID("00000000-0000-4000-8000-000000001013"), "document.read.role", "Read documents granted to one of the current user's database roles."),
)


# Add internal documents, ties between documents and roles, and the tables used for Google connections. Add
# precise ticket visibility so Support access can follow particular users rather than only a broad role.
def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Save table using “permissions”, column using “permission_id”, uuid type on sa, column using “permission_key”, string on sa on sa on sa as permission table.
    permission_table = sa.table(
        # Use “permissions” in the operation started above.
        "permissions",
        # Use column using “permission_id”, uuid type on sa in the operation started above.
        sa.column("permission_id", uuid_type),
        # Use column using “permission_key”, string on sa on sa in the operation started above.
        sa.column("permission_key", sa.String()),
        # Use column using “description”, text on sa on sa in the operation started above.
        sa.column("description", sa.Text()),
    )
    # Repeat these steps for each permission ID and permission key and description in permissions.
    for permission_id, permission_key, description in PERMISSIONS:
        # Run bindparams on text using a database insert involving permissions on sa.
        op.execute(
            # Use bindparams on text using a database insert involving permissions on sa in the operation started above.
            sa.text(
                # Add a row to the permissions table. Apply the stated update if the insert hits an
                # existing key.
                """INSERT INTO permissions (permission_id, permission_key, description)
                   VALUES (:permission_id, :permission_key, :description)
                   ON CONFLICT (permission_key) DO NOTHING"""
            ).bindparams(
                # Give this call permission ID for permission ID.
                permission_id=permission_id,
                # Give this call permission key for permission key.
                permission_key=permission_key,
                # Give this call description for description.
                description=description,
            )
        )

    # Run text using a database deletion involving role permissions on sa.
    op.execute(
        # Use text using a database deletion involving role permissions on sa in the operation started above.
        sa.text(
            # Remove the matching records from the role_permissions table. The WHERE conditions decide
            # which rows qualify.
            """DELETE FROM role_permissions AS rp
               USING roles AS r, permissions AS p
               WHERE rp.role_id = r.role_id AND rp.permission_id = p.permission_id
                 AND r.role_key = 'support'
                 AND p.permission_key IN ('ticket.read.synthetic', 'ticket.comment.synthetic')"""
        )
    )
    # Run text using a database insert involving role permissions, roles, permissions on sa.
    op.execute(
        # Use text using a database insert involving role permissions, roles, permissions on sa in the operation started above.
        sa.text(
            # Add a row to the role_permissions table. Leave the existing row alone if the new row would
            # conflict with it. The WHERE conditions decide which rows qualify.
            """INSERT INTO role_permissions (role_id, permission_id)
               SELECT r.role_id, p.permission_id
               FROM roles AS r CROSS JOIN permissions AS p
               WHERE (r.role_key = 'support' AND p.permission_key IN (
                        'ticket.read.assigned', 'ticket.comment.assigned'))
                  OR (r.role_key = 'administrator' AND p.permission_key = 'ticket.read.all')
                  OR (r.role_key IN ('administrator', 'support', 'employee')
                      AND p.permission_key = 'document.read.role')
               ON CONFLICT DO NOTHING"""
        )
    )

    # Create table.
    op.create_table(
        # Use “ticket_support_user_grants” in the operation started above.
        "ticket_support_user_grants",
        # Give this call yes for primary key.
        sa.Column("ticket_id", uuid_type, sa.ForeignKey("tickets.ticket_id", ondelete="CASCADE"), primary_key=True),
        # Give this call yes for primary key.
        sa.Column("support_user_id", uuid_type, sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        # Give this call yes for nullable.
        sa.Column("designated_by_user_id", uuid_type, sa.ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True),
        # Give this call no for nullable.
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
    )
    # Create index using “ix_ticket_support_user_grants_user”.
    op.create_index("ix_ticket_support_user_grants_user", "ticket_support_user_grants", ["support_user_id", "ticket_id"])

    # Create table.
    op.create_table(
        # Use “documents” in the operation started above.
        "documents",
        # Give this call yes for primary key.
        sa.Column("document_id", uuid_type, primary_key=True),
        # Give this call no for nullable.
        sa.Column("slug", sa.String(length=96), nullable=False, unique=True),
        # Give this call no for nullable.
        sa.Column("title", sa.String(length=200), nullable=False),
        # Give this call no for nullable.
        sa.Column("body", sa.Text(), nullable=False),
        # Give this call no for nullable.
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        # Give this call “ck_documents_title_nonempty” for name.
        sa.CheckConstraint("length(title) > 0", name="ck_documents_title_nonempty"),
        # Give this call “ck_documents_body_nonempty” for name.
        sa.CheckConstraint("length(body) > 0", name="ck_documents_body_nonempty"),
    )
    # Create table.
    op.create_table(
        # Use “document_role_grants” in the operation started above.
        "document_role_grants",
        # Give this call yes for primary key.
        sa.Column("document_id", uuid_type, sa.ForeignKey("documents.document_id", ondelete="CASCADE"), primary_key=True),
        # Give this call yes for primary key.
        sa.Column("role_id", uuid_type, sa.ForeignKey("roles.role_id", ondelete="CASCADE"), primary_key=True),
    )
    # Create index using “ix_document_role_grants_role”.
    op.create_index("ix_document_role_grants_role", "document_role_grants", ["role_id", "document_id"])

    # Repeat these steps for each index and a group of 4 items in enumerate using documents.
    for index, (slug, title, body, roles) in enumerate(DOCUMENTS, start=1):
        # Save a standard unique ID using text combining “00000000-0000-4000-8000-” with index as document ID.
        document_id = UUID(f"00000000-0000-4000-8000-{index:012d}")
        # Run bindparams on text using a database insert involving documents on sa.
        op.execute(
            # Use bindparams on text using a database insert involving documents on sa in the operation started above.
            sa.text(
                # Add a row to the documents table. Apply the stated update if the insert hits an existing
                # key.
                """INSERT INTO documents (document_id, slug, title, body)
                   VALUES (:document_id, :slug, :title, :body)
                   ON CONFLICT (slug) DO NOTHING"""
            # Give this call document ID for document ID.
            ).bindparams(document_id=document_id, slug=slug, title=title, body=body)
        )
        # Run bindparams using slug set to slug, roles set to a list made from roles on text using a database insert involving document role grants, documents, roles on sa.
        op.execute(
            # Use bindparams using slug set to slug, roles set to a list made from roles on text using a database insert involving document role grants, documents, roles on sa in the operation started above.
            sa.text(
                # Add a row to the document_role_grants table. Leave the existing row alone if the new row
                # would conflict with it. The WHERE conditions decide which rows qualify.
                """INSERT INTO document_role_grants (document_id, role_id)
                   SELECT d.document_id, r.role_id FROM documents AS d
                   CROSS JOIN roles AS r
                   WHERE d.slug = :slug AND r.role_key = ANY(:roles)
                   ON CONFLICT DO NOTHING"""
            # Give this call slug for slug.
            ).bindparams(slug=slug, roles=list(roles))
        )

    # Create table.
    op.create_table(
        # Use “google_connections” in the operation started above.
        "google_connections",
        # Give this call yes for primary key.
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        # Give this call no for nullable.
        sa.Column("google_subject", sa.String(length=255), nullable=False),
        # Give this call yes for nullable.
        sa.Column("google_email", sa.String(length=254), nullable=True),
        # Give this call no for nullable.
        sa.Column("token_ciphertext", sa.LargeBinary(), nullable=False),
        # Give this call no for nullable.
        sa.Column("updated_at", timestamp_type, nullable=False, server_default=sa.func.now()),
    )
    # Create index using “ix_google_connections_google_subject”.
    op.create_index("ix_google_connections_google_subject", "google_connections", ["google_subject"])

    # Create table.
    op.create_table(
        # Use “google_drive_selections” in the operation started above.
        "google_drive_selections",
        # Give this call yes for primary key.
        sa.Column("owner_user_id", uuid_type, sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        # Give this call yes for primary key.
        sa.Column("file_id", sa.String(length=256), primary_key=True),
        # Give this call no for nullable.
        sa.Column("name", sa.String(length=500), nullable=False),
        # Give this call no for nullable.
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        # Give this call yes for nullable.
        sa.Column("modified_time", timestamp_type, nullable=True),
        # Give this call no for nullable.
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
    )
    # Create index using “ix_google_drive_selections_owner”.
    op.create_index("ix_google_drive_selections_owner", "google_drive_selections", ["owner_user_id", "created_at"])


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using “SELECT count(*) FROM google_connections” on sa as connections.
    connections = bind.execute(sa.text("SELECT count(*) FROM google_connections")).scalar_one()
    # Save scalar one on the result of running text using “SELECT count(*) FROM google_drive_selections” on sa as selections.
    selections = bind.execute(sa.text("SELECT count(*) FROM google_drive_selections")).scalar_one()
    # Save scalar one on the result of running text using “SELECT count(*) FROM ticket_support_user_grants” on sa as ticket grants.
    ticket_grants = bind.execute(sa.text("SELECT count(*) FROM ticket_support_user_grants")).scalar_one()
    # Continue here if connections or selections or ticket grants.
    if connections or selections or ticket_grants:
        # Stop this path by raising runtime error using “This revision contains Google connections or explicit ticket grants.…”.
        raise RuntimeError(
            # Use “This revision contains Google connections or explicit ticket grants.…” in the operation started above.
            "This revision contains Google connections or explicit ticket grants. "
            "Preserve them by keeping this revision applied."
        )

    # Run drop index using “ix_google_drive_selections_owner”.
    op.drop_index("ix_google_drive_selections_owner", table_name="google_drive_selections")
    # Run drop table using “google_drive_selections”.
    op.drop_table("google_drive_selections")
    # Run drop index using “ix_google_connections_google_subject”.
    op.drop_index("ix_google_connections_google_subject", table_name="google_connections")
    # Run drop table using “google_connections”.
    op.drop_table("google_connections")
    # Run drop index using “ix_document_role_grants_role”.
    op.drop_index("ix_document_role_grants_role", table_name="document_role_grants")
    # Run drop table using “document_role_grants”.
    op.drop_table("document_role_grants")
    # Run drop table using “documents”.
    op.drop_table("documents")
    # Run drop index using “ix_ticket_support_user_grants_user”.
    op.drop_index("ix_ticket_support_user_grants_user", table_name="ticket_support_user_grants")
    # Run drop table using “ticket_support_user_grants”.
    op.drop_table("ticket_support_user_grants")
    # Run bindparams using keys set to item at position 1 in item (counting from zero) for each item in permissions on text using a database deletion involving role permissions, permissions on sa.
    op.execute(
        # Use bindparams using keys set to item at position 1 in item (counting from zero) for each item in permissions on text using a database deletion involving role permissions, permissions on sa in the operation started above.
        sa.text(
            # Remove the matching records from the role_permissions table. The WHERE conditions decide
            # which rows qualify.
            """DELETE FROM role_permissions WHERE permission_id IN (
                   SELECT permission_id FROM permissions WHERE permission_key = ANY(:keys))"""
        # Give this call item at position 1 in item (counting from zero) for each item in permissions for keys.
        ).bindparams(keys=[item[1] for item in PERMISSIONS])
    )
    # Run bindparams using keys set to item at position 1 in item (counting from zero) for each item in permissions on text using “DELETE FROM permissions WHERE permission_key = ANY(:keys)” on sa.
    op.execute(
        # Use bindparams using keys set to item at position 1 in item (counting from zero) for each item in permissions on text using “DELETE FROM permissions WHERE permission_key = ANY(:keys)” on sa in the operation started above.
        sa.text("DELETE FROM permissions WHERE permission_key = ANY(:keys)")
        # Give this call item at position 1 in item (counting from zero) for each item in permissions for keys.
        .bindparams(keys=[item[1] for item in PERMISSIONS])
    )
    # Run text using a database insert involving role permissions, roles, permissions on sa.
    op.execute(
        # Use text using a database insert involving role permissions, roles, permissions on sa in the operation started above.
        sa.text(
            # Add a row to the role_permissions table. Leave the existing row alone if the new row would
            # conflict with it. The WHERE conditions decide which rows qualify.
            """INSERT INTO role_permissions (role_id, permission_id)
               SELECT r.role_id, p.permission_id FROM roles AS r CROSS JOIN permissions AS p
               WHERE r.role_key = 'support'
                 AND p.permission_key IN ('ticket.read.synthetic', 'ticket.comment.synthetic')
               ON CONFLICT DO NOTHING"""
        )
    )
