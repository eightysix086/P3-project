"""Keep one active P3 connection per verified Google identity."""

from alembic import op

revision = "20261210_0025"
down_revision = "20261210_0024"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Preserve the records and their document references. A verified dedicated CEO account keeps
    # its connection if a duplicate exists. Other duplicates require the respective owner to reconnect.
    op.execute("""
        ALTER TABLE google_connections ADD COLUMN identity_conflict boolean NOT NULL DEFAULT false;
        UPDATE google_connections AS g
        SET identity_conflict = true
        FROM users u
        WHERE u.user_id = g.user_id AND u.identity_subject <> 'administrator.demo'
          AND EXISTS (SELECT 1 FROM google_connections other
                      WHERE other.google_subject = g.google_subject AND other.user_id <> g.user_id);
        CREATE UNIQUE INDEX uq_google_connections_active_subject
            ON google_connections (google_subject) WHERE NOT identity_conflict;
    """)


def downgrade() -> None:
    raise RuntimeError("Resolve Google identity conflicts before downgrading.")
