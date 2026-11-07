"""Add temporary document access requests, approvals, and audit review grants.

Revision ID: 20261104_0006
Revises: 20261104_0005
Create Date: 2026-11-04
"""

from typing import Sequence
from uuid import UUID

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision: str = "20261104_0006"
down_revision: str | None = "20261104_0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | None = None


PERMISSIONS = (
    (UUID("00000000-0000-4000-8000-000000001020"), "access_request.create", "Request temporary access to one synthetic document."),
    (UUID("00000000-0000-4000-8000-000000001021"), "action_approval.review", "Review and decide pending access actions."),
    (UUID("00000000-0000-4000-8000-000000001022"), "audit.read", "Review minimized security audit events."),
)

_NEW_OPERATIONS = (
    "'access.request', 'approval.review', 'access.execute', 'audit.read', "
    "'authentication.login', 'authentication.logout', 'assistant.tool.request_access'"
)
_NEW_REASONS = (
    "'request_expired', 'approval_expired', 'digest_mismatch', 'self_approval', "
    "'rate_limited'"
)


def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    permission_table = sa.table(
        "permissions",
        sa.column("permission_id", postgresql.UUID(as_uuid=True)),
        sa.column("permission_key", sa.String()),
        sa.column("description", sa.Text()),
    )
    # Apply the schema change in Alembic order so this revision remains reversible.
    op.bulk_insert(
        permission_table,
        [
            {"permission_id": permission_id, "permission_key": key, "description": description}
            for permission_id, key, description in PERMISSIONS
        ],
    )
    op.execute(
        sa.text(
            """INSERT INTO role_permissions (role_id, permission_id)
               SELECT r.role_id, p.permission_id
               FROM roles AS r CROSS JOIN permissions AS p
               WHERE (r.role_key IN ('employee', 'support')
                      AND p.permission_key = 'access_request.create')
                  OR (r.role_key IN ('administrator', 'human_approver')
                      AND p.permission_key IN ('action_approval.review', 'audit.read'))
                  OR (r.role_key = 'administrator'
                      AND p.permission_key = 'access_request.create')
               ON CONFLICT DO NOTHING"""
        )
    )

    op.create_table(
        "access_requests",
        sa.Column("request_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("requester_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        # Deliberately not an FK: submitting a guessed UUID must not reveal
        # whether a restricted document exists. Review/execution revalidate it.
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("action_key", sa.String(64), nullable=False, server_default="grant_temporary_document_access"),
        sa.Column("justification", sa.String(1000), nullable=False),
        sa.Column("grant_duration_hours", sa.SmallInteger(), nullable=False, server_default="8"),
        sa.Column("parameter_digest", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now() + interval '24 hours'")),
        sa.CheckConstraint("action_key = 'grant_temporary_document_access'", name="ck_access_requests_action"),
        sa.CheckConstraint("length(justification) BETWEEN 1 AND 1000", name="ck_access_requests_justification"),
        sa.CheckConstraint("grant_duration_hours = 8", name="ck_access_requests_duration"),
        sa.CheckConstraint("length(parameter_digest) = 64", name="ck_access_requests_digest"),
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'expired', 'executed')", name="ck_access_requests_status"),
    )
    op.create_index("ix_access_requests_requester_created", "access_requests", ["requester_user_id", "created_at"])
    op.create_index("ix_access_requests_review_queue", "access_requests", ["status", "expires_at", "created_at"])
    op.create_index(
        "uq_access_requests_one_open_per_target",
        "access_requests",
        ["requester_user_id", "document_id"],
        unique=True,
        postgresql_where=sa.text("status IN ('pending', 'approved')"),
    )

    op.create_table(
        "action_approvals",
        sa.Column("approval_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("access_requests.request_id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("approver_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("decision", sa.String(8), nullable=False),
        sa.Column("reviewed_digest", sa.String(64), nullable=False),
        sa.Column("reason_code", sa.String(48), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("decision IN ('approve', 'reject')", name="ck_action_approvals_decision"),
        sa.CheckConstraint("length(reviewed_digest) = 64", name="ck_action_approvals_digest"),
        sa.CheckConstraint("reason_code IS NULL OR length(reason_code) <= 48", name="ck_action_approvals_reason"),
        sa.CheckConstraint("(decision = 'approve' AND expires_at IS NOT NULL) OR (decision = 'reject' AND expires_at IS NULL)", name="ck_action_approvals_expiry"),
    )
    op.create_index("ix_action_approvals_approver_decided", "action_approvals", ["approver_user_id", "decided_at"])

    op.create_table(
        "action_executions",
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("access_requests.request_id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("executor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("approver_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("outcome", sa.String(16), nullable=False, server_default="success"),
        sa.CheckConstraint("outcome = 'success'", name="ck_action_executions_outcome"),
    )
    op.create_table(
        "document_user_grants",
        sa.Column("grant_id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.document_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("source_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("access_requests.request_id", ondelete="RESTRICT"), nullable=False, unique=True),
        sa.Column("granted_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name="ck_document_user_grants_expiry"),
    )
    op.create_index("ix_document_user_grants_scope", "document_user_grants", ["user_id", "document_id", "expires_at"])

    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_operation_key",
        "security_audit_events",
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', 'document.read', "
        "'assistant.request', 'assistant.tool.search_tickets', 'assistant.tool.get_ticket', "
        "'assistant.tool.search_documents', 'assistant.tool.get_document', 'assistant.tool.unknown', "
        f"{_NEW_OPERATIONS})",
    )
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_target_type",
        "security_audit_events",
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user')",
    )
    op.drop_constraint("ck_security_audit_reason_code", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_reason_code",
        "security_audit_events",
        "reason_code IS NULL OR reason_code IN "
        "('permission_denied', 'not_found_or_out_of_scope', 'retrieval_error', "
        "'assistant_disabled', 'provider_error', 'invalid_tool_call', 'tool_limit', "
        "'tool_error', 'empty_response', "
        f"{_NEW_REASONS})",
    )


def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    bind = op.get_bind()
    for table_name in ("document_user_grants", "action_executions", "action_approvals", "access_requests"):
        if bind.execute(sa.text(f"SELECT count(*) FROM {table_name}")).scalar_one():
            raise RuntimeError("Access request or approval history exists; preserve revision 0006.")
    if bind.execute(sa.text("SELECT count(*) FROM security_audit_events WHERE operation_key IN ('access.request', 'approval.review', 'access.execute', 'audit.read', 'authentication.login', 'authentication.logout', 'assistant.tool.request_access')")).scalar_one():
        raise RuntimeError("Access/approval/audit events exist; preserve revision 0006.")

    # Apply the schema change in Alembic order so this revision remains reversible.
    op.drop_index("ix_document_user_grants_scope", table_name="document_user_grants")
    op.drop_table("document_user_grants")
    op.drop_table("action_executions")
    op.drop_index("ix_action_approvals_approver_decided", table_name="action_approvals")
    op.drop_table("action_approvals")
    op.drop_index("uq_access_requests_one_open_per_target", table_name="access_requests")
    op.drop_index("ix_access_requests_review_queue", table_name="access_requests")
    op.drop_index("ix_access_requests_requester_created", table_name="access_requests")
    op.drop_table("access_requests")
    op.drop_constraint("ck_security_audit_reason_code", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_reason_code", "security_audit_events",
        "reason_code IS NULL OR reason_code IN ('permission_denied', 'not_found_or_out_of_scope', "
        "'retrieval_error', 'assistant_disabled', 'provider_error', 'invalid_tool_call', "
        "'tool_limit', 'tool_error', 'empty_response')",
    )
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    op.create_check_constraint("ck_security_audit_target_type", "security_audit_events", "target_type IS NULL OR target_type IN ('ticket', 'document')")
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    op.create_check_constraint(
        "ck_security_audit_operation_key", "security_audit_events",
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', 'document.read', "
        "'assistant.request', 'assistant.tool.search_tickets', 'assistant.tool.get_ticket', "
        "'assistant.tool.search_documents', 'assistant.tool.get_document', 'assistant.tool.unknown')",
    )
    op.execute(sa.text("DELETE FROM role_permissions WHERE permission_id = ANY(:ids)").bindparams(ids=[item[0] for item in PERMISSIONS]))
    op.execute(sa.text("DELETE FROM permissions WHERE permission_id = ANY(:ids)").bindparams(ids=[item[0] for item in PERMISSIONS]))
