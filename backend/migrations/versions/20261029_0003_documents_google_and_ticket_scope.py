"""Add role-scoped documents, Google connections, and precise ticket access.

Revision ID: 20261029_0003
Revises: 20261023_0002
Create Date: 2026-10-29
"""

from typing import Sequence
from uuid import UUID

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261029_0003"
down_revision: str | None = "20261023_0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

uuid_type = postgresql.UUID(as_uuid=True)
timestamp_type = sa.DateTime(timezone=True)


DOCUMENTS = (
    ("synthetic-leadership-brief", "Synthetic Demo: Leadership Brief", "A fictional quarterly overview for the Company X demo. All figures and examples are invented for this local environment.", ("administrator",)),
    ("synthetic-strategy-snapshot", "Synthetic Demo: Strategy Snapshot", "A fictional strategy summary describing broad demo priorities: reliable service, clear ownership, and thoughtful communication. No real company plans are included.", ("administrator",)),
    ("synthetic-risk-summary", "Synthetic Demo: Risk Summary", "A fictional risk overview for demonstrating executive-only access. It contains no real systems, people, incidents, or sensitive information.", ("administrator",)),
    ("synthetic-leadership-notes", "Synthetic Demo: Leadership Notes", "Fictional meeting notes for the Company X demo: review service quality, document decisions, and share follow-up work with the appropriate team.", ("administrator",)),
    ("synthetic-operating-principles", "Synthetic Demo: Operating Principles", "Fictional leadership principles for this demo: protect customer information, use synthetic data in development, and make decisions through clear review.", ("administrator",)),
    ("synthetic-support-handoff", "Synthetic Demo: Support Handoff Guide", "Fictional handoff guidance: include a concise summary, the current owner, relevant context, and the next agreed step. Do not include real personal or customer data.", ("administrator", "support")),
    ("synthetic-escalation-guide", "Synthetic Demo: Escalation Guide", "Fictional support guidance: preserve the report, confirm scope, and route unresolved issues to the appropriate support contact. No real incident procedures are represented.", ("administrator", "support")),
    ("synthetic-service-coverage", "Synthetic Demo: Service Coverage Overview", "Fictional coverage overview for the local demo. It describes example team responsibilities only and contains no real schedules or contact details.", ("administrator", "support")),
    ("synthetic-employee-start", "Synthetic Demo: Employee Getting Started", "Fictional onboarding note: use your own demo account, create a ticket for a sample issue, and review only the tickets assigned to your account.", ("administrator", "support", "employee")),
    ("synthetic-company-directory", "Synthetic Demo: Company Directory", "Fictional directory note: Company X is a demo organization. No real people, email addresses, phone numbers, or departments are listed here.", ("administrator", "support", "employee")),
)

PERMISSIONS = (
    (UUID("00000000-0000-4000-8000-000000001010"), "ticket.read.assigned", "Read tickets assigned to the current support user or explicitly designated to that user."),
    (UUID("00000000-0000-4000-8000-000000001011"), "ticket.comment.assigned", "Comment on tickets assigned to the current support user or explicitly designated to that user."),
    (UUID("00000000-0000-4000-8000-000000001012"), "ticket.read.all", "Read all tickets as an administrator."),
    (UUID("00000000-0000-4000-8000-000000001013"), "document.read.role", "Read documents granted to one of the current user's database roles."),
)


def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    permission_table = sa.table(
        "permissions",
        sa.column("permission_id", uuid_type),
        sa.column("permission_key", sa.String()),
        sa.column("description", sa.Text()),
    )
    for permission_id, permission_key, description in PERMISSIONS:
        # Apply the schema change in Alembic order so this revision remains reversible.
        op.execute(
            sa.text(
                """INSERT INTO permissions (permission_id, permission_key, description)
                   VALUES (:permission_id, :permission_key, :description)
                   ON CONFLICT (permission_key) DO NOTHING"""
            ).bindparams(
                permission_id=permission_id,
                permission_key=permission_key,
                description=description,
            )
        )

    # The previous support grant exposed every synthetic owner's ticket. Remove
    # that grant and replace it with assignment/designation scope.
    op.execute(
        sa.text(
            """DELETE FROM role_permissions AS rp
               USING roles AS r, permissions AS p
               WHERE rp.role_id = r.role_id AND rp.permission_id = p.permission_id
                 AND r.role_key = 'support'
                 AND p.permission_key IN ('ticket.read.synthetic', 'ticket.comment.synthetic')"""
        )
    )
    op.execute(
        sa.text(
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

    op.create_table(
        "ticket_support_user_grants",
        sa.Column("ticket_id", uuid_type, sa.ForeignKey("tickets.ticket_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("support_user_id", uuid_type, sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("designated_by_user_id", uuid_type, sa.ForeignKey("users.user_id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_ticket_support_user_grants_user", "ticket_support_user_grants", ["support_user_id", "ticket_id"])

    op.create_table(
        "documents",
        sa.Column("document_id", uuid_type, primary_key=True),
        sa.Column("slug", sa.String(length=96), nullable=False, unique=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
        sa.CheckConstraint("length(title) > 0", name="ck_documents_title_nonempty"),
        sa.CheckConstraint("length(body) > 0", name="ck_documents_body_nonempty"),
    )
    op.create_table(
        "document_role_grants",
        sa.Column("document_id", uuid_type, sa.ForeignKey("documents.document_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("role_id", uuid_type, sa.ForeignKey("roles.role_id", ondelete="CASCADE"), primary_key=True),
    )
    op.create_index("ix_document_role_grants_role", "document_role_grants", ["role_id", "document_id"])

    for index, (slug, title, body, roles) in enumerate(DOCUMENTS, start=1):
        document_id = UUID(f"00000000-0000-4000-8000-{index:012d}")
        op.execute(
            sa.text(
                """INSERT INTO documents (document_id, slug, title, body)
                   VALUES (:document_id, :slug, :title, :body)
                   ON CONFLICT (slug) DO NOTHING"""
            ).bindparams(document_id=document_id, slug=slug, title=title, body=body)
        )
        op.execute(
            sa.text(
                """INSERT INTO document_role_grants (document_id, role_id)
                   SELECT d.document_id, r.role_id FROM documents AS d
                   CROSS JOIN roles AS r
                   WHERE d.slug = :slug AND r.role_key = ANY(:roles)
                   ON CONFLICT DO NOTHING"""
            ).bindparams(slug=slug, roles=list(roles))
        )

    op.create_table(
        "google_connections",
        sa.Column("user_id", uuid_type, sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("google_subject", sa.String(length=255), nullable=False),
        sa.Column("google_email", sa.String(length=254), nullable=True),
        sa.Column("token_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("updated_at", timestamp_type, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_google_connections_google_subject", "google_connections", ["google_subject"])

    op.create_table(
        "google_drive_selections",
        sa.Column("owner_user_id", uuid_type, sa.ForeignKey("users.user_id", ondelete="CASCADE"), primary_key=True),
        sa.Column("file_id", sa.String(length=256), primary_key=True),
        sa.Column("name", sa.String(length=500), nullable=False),
        sa.Column("mime_type", sa.String(length=128), nullable=False),
        sa.Column("modified_time", timestamp_type, nullable=True),
        sa.Column("created_at", timestamp_type, nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_google_drive_selections_owner", "google_drive_selections", ["owner_user_id", "created_at"])


def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    bind = op.get_bind()
    connections = bind.execute(sa.text("SELECT count(*) FROM google_connections")).scalar_one()
    selections = bind.execute(sa.text("SELECT count(*) FROM google_drive_selections")).scalar_one()
    ticket_grants = bind.execute(sa.text("SELECT count(*) FROM ticket_support_user_grants")).scalar_one()
    if connections or selections or ticket_grants:
        raise RuntimeError(
            "This revision contains Google connections or explicit ticket grants. "
            "Preserve them by keeping this revision applied."
        )

    # Apply the schema change in Alembic order so this revision remains reversible.
    op.drop_index("ix_google_drive_selections_owner", table_name="google_drive_selections")
    op.drop_table("google_drive_selections")
    op.drop_index("ix_google_connections_google_subject", table_name="google_connections")
    op.drop_table("google_connections")
    op.drop_index("ix_document_role_grants_role", table_name="document_role_grants")
    op.drop_table("document_role_grants")
    op.drop_table("documents")
    op.drop_index("ix_ticket_support_user_grants_user", table_name="ticket_support_user_grants")
    op.drop_table("ticket_support_user_grants")
    op.execute(
        sa.text(
            """DELETE FROM role_permissions WHERE permission_id IN (
                   SELECT permission_id FROM permissions WHERE permission_key = ANY(:keys))"""
        ).bindparams(keys=[item[1] for item in PERMISSIONS])
    )
    op.execute(
        sa.text("DELETE FROM permissions WHERE permission_key = ANY(:keys)")
        .bindparams(keys=[item[1] for item in PERMISSIONS])
    )
    # Restore the earlier support grants when rolling back to revision 0002.
    op.execute(
        sa.text(
            """INSERT INTO role_permissions (role_id, permission_id)
               SELECT r.role_id, p.permission_id FROM roles AS r CROSS JOIN permissions AS p
               WHERE r.role_key = 'support'
                 AND p.permission_key IN ('ticket.read.synthetic', 'ticket.comment.synthetic')
               ON CONFLICT DO NOTHING"""
        )
    )
