"""Store ticket reviews and company-published Google Doc snapshots."""

# Bring in op for changing the database structure in order.
from alembic import op
# Make sa available in this file.
import sqlalchemy as sa
# Make postgresql available in this file.
from sqlalchemy.dialects import postgresql

# Name this step in the database migration history. Alembic records this identifier when it applies the
# change.
revision = "20261206_0014"
# Point Alembic to the migration that comes immediately before this one.
down_revision = "20261204_0013"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on = None


# Add fields for reviewing ticket requests and preserving copies published from Google Docs. The imported
# material enters the Company X library with a recorded association to its import owner.
def upgrade() -> None:
    """Extend existing records while preserving ordinary tickets and documents.

    Request review is independent of the existing support lifecycle. A Drive
    snapshot carries its publisher and a unique fingerprint for safe retries.
    """
    # Save a standard unique ID using as uuid set to yes on postgresql as uuid type.
    uuid_type = postgresql.UUID(as_uuid=True)
    # Run add column using “tickets”.
    op.add_column("tickets", sa.Column("request_kind", sa.String(16), nullable=True))
    # Run add column using “tickets”.
    op.add_column("tickets", sa.Column("review_state", sa.String(16), nullable=True))
    # Run add column using “tickets”.
    op.add_column("tickets", sa.Column("reviewed_by", uuid_type, sa.ForeignKey("users.user_id", name="fk_ticket_reviewer", ondelete="RESTRICT"), nullable=True))
    # Run add column using “tickets”.
    op.add_column("tickets", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_ticket_request_review” in the operation started above.
        "ck_ticket_request_review",
        # Use “tickets” in the operation started above.
        "tickets",
        # Use the multiline text below in the operation started above.
        """(request_kind IS NULL AND review_state IS NULL AND reviewed_by IS NULL AND reviewed_at IS NULL)
           OR (request_kind IS NOT NULL AND request_kind IN ('support', 'meeting')
               AND review_state IS NOT NULL
               AND ((review_state = 'pending' AND reviewed_by IS NULL AND reviewed_at IS NULL)
                   OR (review_state IN ('approved', 'rejected') AND reviewed_by IS NOT NULL
                       AND reviewed_at IS NOT NULL AND reviewed_by <> owner_user_id)))""",
    )
    # Run add column using “documents”.
    op.add_column("documents", sa.Column("drive_import_owner_id", uuid_type, sa.ForeignKey("users.user_id", name="fk_drive_import_owner", ondelete="RESTRICT"), nullable=True))
    # Run add column using “documents”.
    op.add_column("documents", sa.Column("drive_import_key", sa.String(64), nullable=True))
    # Create unique constraint using “uq_document_drive_import”.
    op.create_unique_constraint("uq_document_drive_import", "documents", ["drive_import_key"])
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_document_drive_import” in the operation started above.
        "ck_document_drive_import",
        # Use “documents” in the operation started above.
        "documents",
        # Use “(drive_import_owner_id IS NULL) = (drive_import_key IS NULL)” in the operation started above.
        "(drive_import_owner_id IS NULL) = (drive_import_key IS NULL)",
    )
    # Run a database insert involving permissions.
    op.execute(
        # Add a row to the permissions table.
        """INSERT INTO permissions (permission_id, permission_key, description)
           VALUES ('00000000-0000-4000-8000-000000001032', 'ticket.review',
                   'Approve or reject submitted ticket requests.')"""
    )
    # Run a database insert involving role permissions, roles.
    op.execute(
        # Add a row to the role_permissions table. The WHERE conditions decide which rows qualify.
        """INSERT INTO role_permissions (role_id, permission_id)
           SELECT role_id, '00000000-0000-4000-8000-000000001032'
           FROM roles WHERE role_key = 'administrator'"""
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Remove unused columns, refusing to discard published content or reviews."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Save scalar one on the result of running text using a database read involving tickets, documents on sa as occupied.
    occupied = bind.execute(sa.text(
        # Read matching data from the tickets table. The WHERE conditions decide which rows qualify.
        """SELECT EXISTS (SELECT 1 FROM tickets WHERE request_kind IS NOT NULL)
               OR EXISTS (SELECT 1 FROM documents WHERE drive_import_key IS NOT NULL)"""
    )).scalar_one()
    # Continue here if occupied.
    if occupied:
        # Stop this path by raising runtime error using “Preserve published Drive documents and ticket reviews before downgra…”.
        raise RuntimeError("Preserve published Drive documents and ticket reviews before downgrading.")
    # Run “DELETE FROM role_permissions WHERE permission_id = '00000000-0000-40…”.
    op.execute("DELETE FROM role_permissions WHERE permission_id = '00000000-0000-4000-8000-000000001032'")
    # Run “DELETE FROM permissions WHERE permission_key = 'ticket.review'”.
    op.execute("DELETE FROM permissions WHERE permission_key = 'ticket.review'")
    # Run drop constraint using “ck_document_drive_import”.
    op.drop_constraint("ck_document_drive_import", "documents", type_="check")
    # Run drop constraint using “uq_document_drive_import”.
    op.drop_constraint("uq_document_drive_import", "documents", type_="unique")
    # Run drop column using “documents”.
    op.drop_column("documents", "drive_import_key")
    # Run drop column using “documents”.
    op.drop_column("documents", "drive_import_owner_id")
    # Run drop constraint using “ck_ticket_request_review”.
    op.drop_constraint("ck_ticket_request_review", "tickets", type_="check")
    # Repeat these steps for each column in a group of 4 items.
    for column in ("reviewed_at", "reviewed_by", "review_state", "request_kind"):
        # Run drop column using “tickets”.
        op.drop_column("tickets", column)
