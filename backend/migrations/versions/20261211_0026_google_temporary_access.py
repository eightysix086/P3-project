"""Allow the document approval queue to track provider-expiring Google grants."""

from alembic import op

revision = "20261211_0026"
down_revision = "20261210_0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keep every existing internal request and approval reference intact.
    op.execute("""
        ALTER TABLE access_requests
            ALTER COLUMN document_id DROP NOT NULL,
            ADD COLUMN google_document_id uuid REFERENCES assistant_action_tickets(ticket_id) ON DELETE RESTRICT,
            ADD COLUMN google_requester_binding char(64),
            ADD COLUMN google_grant_expires_at timestamptz,
            ADD COLUMN google_permission_id text,
            ADD COLUMN google_grant_failure text,
            DROP CONSTRAINT ck_access_requests_status,
            ADD CONSTRAINT ck_access_requests_status
                CHECK (status IN ('pending', 'approved', 'rejected', 'expired', 'executed', 'failed')),
            ADD CONSTRAINT ck_access_requests_resource CHECK (
                (document_id IS NOT NULL AND google_document_id IS NULL AND google_requester_binding IS NULL
                 AND google_grant_expires_at IS NULL AND google_permission_id IS NULL
                 AND google_grant_failure IS NULL AND status <> 'failed')
                OR (document_id IS NULL AND google_document_id IS NOT NULL
                    AND google_requester_binding IS NOT NULL
                    AND (status = 'executed') = (google_grant_expires_at IS NOT NULL)
                    AND (google_grant_expires_at IS NULL) = (google_permission_id IS NULL)
                    AND (status = 'failed') = (google_grant_failure IS NOT NULL))
            );
        CREATE UNIQUE INDEX uq_access_requests_one_open_google_target
            ON access_requests (requester_user_id, google_document_id)
            WHERE google_document_id IS NOT NULL AND status IN ('pending', 'approved');
        CREATE INDEX ix_access_requests_google_grant
            ON access_requests (requester_user_id, google_document_id, google_grant_expires_at)
            WHERE status = 'executed' AND google_document_id IS NOT NULL;
    """)


def downgrade() -> None:
    # A downgrade would otherwise destroy the approval and expiration ledger for live grants.
    raise RuntimeError("Archive Google document access requests before downgrading.")
