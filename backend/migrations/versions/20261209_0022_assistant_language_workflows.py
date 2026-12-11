"""Grant administrators owner-confirmed support proposals and bind source-based drafts."""

from alembic import op

revision = "20261209_0022"
down_revision = "20261209_0021"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Preserve the ordinary ticket endpoint's role policy. The new grant
    # applies only after the administrator confirms their own action ticket.
    op.execute("""
        INSERT INTO permissions (permission_id, permission_key, description)
        VALUES ('00000000-0000-4000-8000-000000001035', 'ticket.create.assistant',
                'Open an owned support record through a confirmed assistant action.');
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT role_id, '00000000-0000-4000-8000-000000001035'
        FROM roles WHERE role_key = 'administrator';
        ALTER TABLE assistant_action_tickets ADD COLUMN source_refs jsonb NOT NULL DEFAULT '[]';
    """)


def downgrade() -> None:
    raise RuntimeError("Preserve source bindings for generated documents before downgrading.")
