"""Add temporary document access requests, approvals, and audit review grants.

Revision ID: 20261104_0006
Revises: 20261104_0005
Create Date: 2026-11-04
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
revision: str = "20261104_0006"
# Point Alembic to the migration that comes immediately before this one.
down_revision: str | None = "20261104_0005"
# Allow this step to belong to a named migration branch. A value of None means no branch label is set here.
branch_labels: str | Sequence[str] | None = None
# List any extra migration that must already be applied. None means the normal revision chain supplies the
# prerequisites.
depends_on: str | None = None


# Save a standard unique ID using “00000000-0000-4000-8000-000000001020” and “access_request.create” and “Request temporary access to one synthetic document.” and a standard unique ID using “00000000-0000-4000-8000-000000001021” and “action_approval.review” and “Review and decide pending access actions.” and a standard unique ID using “00000000-0000-4000-8000-000000001022” and “audit.read” and “Review minimized security audit events.” as permissions.
PERMISSIONS = (
    # Use a standard unique ID using “00000000-0000-4000-8000-000000001020” and “access_request.create” and “Request temporary access to one synthetic document.” in the operation started above.
    (UUID("00000000-0000-4000-8000-000000001020"), "access_request.create", "Request temporary access to one synthetic document."),
    # Use a standard unique ID using “00000000-0000-4000-8000-000000001021” and “action_approval.review” and “Review and decide pending access actions.” in the operation started above.
    (UUID("00000000-0000-4000-8000-000000001021"), "action_approval.review", "Review and decide pending access actions."),
    # Use a standard unique ID using “00000000-0000-4000-8000-000000001022” and “audit.read” and “Review minimized security audit events.” in the operation started above.
    (UUID("00000000-0000-4000-8000-000000001022"), "audit.read", "Review minimized security audit events."),
)

# Save “'access.request', 'approval.review', 'access.execute', 'audit.read',…” as new operations.
_NEW_OPERATIONS = (
    # Use “'access.request', 'approval.review', 'access.execute', 'audit.read',…” in the operation started above.
    "'access.request', 'approval.review', 'access.execute', 'audit.read', "
    "'authentication.login', 'authentication.logout', 'assistant.tool.request_access'"
)
# Save “'request_expired', 'approval_expired', 'digest_mismatch', 'self_appr…” as new reasons.
_NEW_REASONS = (
    # Use “'request_expired', 'approval_expired', 'digest_mismatch', 'self_appr…” in the operation started above.
    "'request_expired', 'approval_expired', 'digest_mismatch', 'self_approval', "
    "'rate_limited'"
)


# Add the records for requesting, approving and granting temporary document access. These tables let the
# app know what was requested, who reviewed it and how long each step is valid.
def upgrade() -> None:
    """Apply this migration revision, creating the schema objects described by the SQL operations below."""
    # Save table using “permissions”, column using “permission_id”, a standard unique ID using as uuid set to yes on postgresql on sa, column using “permission_key”, string on sa on sa on sa as permission table.
    permission_table = sa.table(
        # Use “permissions” in the operation started above.
        "permissions",
        # Give this call yes for as uuid.
        sa.column("permission_id", postgresql.UUID(as_uuid=True)),
        # Use column using “permission_key”, string on sa on sa in the operation started above.
        sa.column("permission_key", sa.String()),
        # Use column using “description”, text on sa on sa in the operation started above.
        sa.column("description", sa.Text()),
    )
    # Run bulk insert.
    op.bulk_insert(
        # Use permission table in the operation started above.
        permission_table,
        # Use a record with “permission_id”, “permission_key”, “description” for each permission ID and key and description in permissions in the operation started above.
        [
            # Use a record with “permission_id”, “permission_key”, “description” in the operation started above.
            {"permission_id": permission_id, "permission_key": key, "description": description}
            # Use permission ID and key and description in the operation started above.
            for permission_id, key, description in PERMISSIONS
        ],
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
               WHERE (r.role_key IN ('employee', 'support')
                      AND p.permission_key = 'access_request.create')
                  OR (r.role_key IN ('administrator', 'human_approver')
                      AND p.permission_key IN ('action_approval.review', 'audit.read'))
                  OR (r.role_key = 'administrator'
                      AND p.permission_key = 'access_request.create')
               ON CONFLICT DO NOTHING"""
        )
    )

    # Create table.
    op.create_table(
        # Use “access_requests” in the operation started above.
        "access_requests",
        # Give this call yes for primary key.
        sa.Column("request_id", postgresql.UUID(as_uuid=True), primary_key=True),
        # Give this call no for nullable.
        sa.Column("requester_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        # Give this call no for nullable.
        sa.Column("document_id", postgresql.UUID(as_uuid=True), nullable=False),
        # Give this call no for nullable.
        sa.Column("action_key", sa.String(64), nullable=False, server_default="grant_temporary_document_access"),
        # Give this call no for nullable.
        sa.Column("justification", sa.String(1000), nullable=False),
        # Give this call no for nullable.
        sa.Column("grant_duration_hours", sa.SmallInteger(), nullable=False, server_default="8"),
        # Give this call no for nullable.
        sa.Column("parameter_digest", sa.String(64), nullable=False),
        # Give this call no for nullable.
        sa.Column("status", sa.String(16), nullable=False, server_default="pending"),
        # Give this call no for nullable.
        sa.Column("correlation_id", postgresql.UUID(as_uuid=True), nullable=False),
        # Give this call no for nullable.
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Give this call no for nullable.
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now() + interval '24 hours'")),
        # Give this call “ck_access_requests_action” for name.
        sa.CheckConstraint("action_key = 'grant_temporary_document_access'", name="ck_access_requests_action"),
        # Give this call “ck_access_requests_justification” for name.
        sa.CheckConstraint("length(justification) BETWEEN 1 AND 1000", name="ck_access_requests_justification"),
        # Give this call “ck_access_requests_duration” for name.
        sa.CheckConstraint("grant_duration_hours = 8", name="ck_access_requests_duration"),
        # Give this call “ck_access_requests_digest” for name.
        sa.CheckConstraint("length(parameter_digest) = 64", name="ck_access_requests_digest"),
        # Give this call “ck_access_requests_status” for name.
        sa.CheckConstraint("status IN ('pending', 'approved', 'rejected', 'expired', 'executed')", name="ck_access_requests_status"),
    )
    # Create index using “ix_access_requests_requester_created”.
    op.create_index("ix_access_requests_requester_created", "access_requests", ["requester_user_id", "created_at"])
    # Create index using “ix_access_requests_review_queue”.
    op.create_index("ix_access_requests_review_queue", "access_requests", ["status", "expires_at", "created_at"])
    # Create index.
    op.create_index(
        # Use “uq_access_requests_one_open_per_target” in the operation started above.
        "uq_access_requests_one_open_per_target",
        # Use “access_requests” in the operation started above.
        "access_requests",
        # Use “requester_user_id” and “document_id” in the operation started above.
        ["requester_user_id", "document_id"],
        # Give this call yes for unique.
        unique=True,
        # Give this call text using “status IN ('pending', 'approved')” on sa for postgresql where.
        postgresql_where=sa.text("status IN ('pending', 'approved')"),
    )

    # Create table.
    op.create_table(
        # Use “action_approvals” in the operation started above.
        "action_approvals",
        # Give this call yes for primary key.
        sa.Column("approval_id", postgresql.UUID(as_uuid=True), primary_key=True),
        # Give this call no for nullable.
        sa.Column("request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("access_requests.request_id", ondelete="RESTRICT"), nullable=False, unique=True),
        # Give this call no for nullable.
        sa.Column("approver_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        # Give this call no for nullable.
        sa.Column("decision", sa.String(8), nullable=False),
        # Give this call no for nullable.
        sa.Column("reviewed_digest", sa.String(64), nullable=False),
        # Give this call yes for nullable.
        sa.Column("reason_code", sa.String(48), nullable=True),
        # Give this call no for nullable.
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Give this call yes for nullable.
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        # Give this call “ck_action_approvals_decision” for name.
        sa.CheckConstraint("decision IN ('approve', 'reject')", name="ck_action_approvals_decision"),
        # Give this call “ck_action_approvals_digest” for name.
        sa.CheckConstraint("length(reviewed_digest) = 64", name="ck_action_approvals_digest"),
        # Give this call “ck_action_approvals_reason” for name.
        sa.CheckConstraint("reason_code IS NULL OR length(reason_code) <= 48", name="ck_action_approvals_reason"),
        # Give this call “ck_action_approvals_expiry” for name.
        sa.CheckConstraint("(decision = 'approve' AND expires_at IS NOT NULL) OR (decision = 'reject' AND expires_at IS NULL)", name="ck_action_approvals_expiry"),
    )
    # Create index using “ix_action_approvals_approver_decided”.
    op.create_index("ix_action_approvals_approver_decided", "action_approvals", ["approver_user_id", "decided_at"])

    # Create table.
    op.create_table(
        # Use “action_executions” in the operation started above.
        "action_executions",
        # Give this call yes for primary key.
        sa.Column("execution_id", postgresql.UUID(as_uuid=True), primary_key=True),
        # Give this call no for nullable.
        sa.Column("request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("access_requests.request_id", ondelete="RESTRICT"), nullable=False, unique=True),
        # Give this call no for nullable.
        sa.Column("executor_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        # Give this call no for nullable.
        sa.Column("approver_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        # Give this call no for nullable.
        sa.Column("executed_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Give this call no for nullable.
        sa.Column("outcome", sa.String(16), nullable=False, server_default="success"),
        # Give this call “ck_action_executions_outcome” for name.
        sa.CheckConstraint("outcome = 'success'", name="ck_action_executions_outcome"),
    )
    # Create table.
    op.create_table(
        # Use “document_user_grants” in the operation started above.
        "document_user_grants",
        # Give this call yes for primary key.
        sa.Column("grant_id", postgresql.UUID(as_uuid=True), primary_key=True),
        # Give this call no for nullable.
        sa.Column("document_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("documents.document_id", ondelete="RESTRICT"), nullable=False),
        # Give this call no for nullable.
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        # Give this call no for nullable.
        sa.Column("source_request_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("access_requests.request_id", ondelete="RESTRICT"), nullable=False, unique=True),
        # Give this call no for nullable.
        sa.Column("granted_by_user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.user_id", ondelete="RESTRICT"), nullable=False),
        # Give this call no for nullable.
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        # Give this call no for nullable.
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        # Give this call “ck_document_user_grants_expiry” for name.
        sa.CheckConstraint("expires_at > created_at", name="ck_document_user_grants_expiry"),
    )
    # Create index using “ix_document_user_grants_scope”.
    op.create_index("ix_document_user_grants_scope", "document_user_grants", ["user_id", "document_id", "expires_at"])

    # Run drop constraint using “ck_security_audit_operation_key”.
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_operation_key” in the operation started above.
        "ck_security_audit_operation_key",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use text combining “operation_key IN ('ticket.search', 'ticket.read', 'document.search',…” with new operations in the operation started above.
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', 'document.read', "
        "'assistant.request', 'assistant.tool.search_tickets', 'assistant.tool.get_ticket', "
        "'assistant.tool.search_documents', 'assistant.tool.get_document', 'assistant.tool.unknown', "
        f"{_NEW_OPERATIONS})",
    )
    # Run drop constraint using “ck_security_audit_target_type”.
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_target_type” in the operation started above.
        "ck_security_audit_target_type",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use “target_type IS NULL OR target_type IN ('ticket', 'document', 'access…” in the operation started above.
        "target_type IS NULL OR target_type IN ('ticket', 'document', 'access_request', 'user')",
    )
    # Run drop constraint using “ck_security_audit_reason_code”.
    op.drop_constraint("ck_security_audit_reason_code", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_reason_code” in the operation started above.
        "ck_security_audit_reason_code",
        # Use “security_audit_events” in the operation started above.
        "security_audit_events",
        # Use text combining “reason_code IS NULL OR reason_code IN ('permission_denied', 'not_fou…” with new reasons in the operation started above.
        "reason_code IS NULL OR reason_code IN "
        "('permission_denied', 'not_found_or_out_of_scope', 'retrieval_error', "
        "'assistant_disabled', 'provider_error', 'invalid_tool_call', 'tool_limit', "
        "'tool_error', 'empty_response', "
        f"{_NEW_REASONS})",
    )


# Run this when moving the database back across this revision. Reverse the pieces introduced by the upgrade
# so the previous version of the app can use the database structure it expects.
def downgrade() -> None:
    """Reverse this migration revision in dependency-safe order, removing only the objects introduced here."""
    # Save get bind on op as bind.
    bind = op.get_bind()
    # Repeat these steps for each table name in a group of 4 items.
    for table_name in ("document_user_grants", "action_executions", "action_approvals", "access_requests"):
        # Continue here if scalar one on the result of running text using text combining “SELECT count(*) FROM” with table name on sa.
        if bind.execute(sa.text(f"SELECT count(*) FROM {table_name}")).scalar_one():
            # Stop this path by raising runtime error using “Access request or approval history exists; preserve revision 0006.”.
            raise RuntimeError("Access request or approval history exists; preserve revision 0006.")
    # Continue here if scalar one on the result of running text using “SELECT count(*) FROM security_audit_events WHERE operation_key IN ('…” on sa.
    if bind.execute(sa.text("SELECT count(*) FROM security_audit_events WHERE operation_key IN ('access.request', 'approval.review', 'access.execute', 'audit.read', 'authentication.login', 'authentication.logout', 'assistant.tool.request_access')")).scalar_one():
        # Stop this path by raising runtime error using “Access/approval/audit events exist; preserve revision 0006.”.
        raise RuntimeError("Access/approval/audit events exist; preserve revision 0006.")

    # Run drop index using “ix_document_user_grants_scope”.
    op.drop_index("ix_document_user_grants_scope", table_name="document_user_grants")
    # Run drop table using “document_user_grants”.
    op.drop_table("document_user_grants")
    # Run drop table using “action_executions”.
    op.drop_table("action_executions")
    # Run drop index using “ix_action_approvals_approver_decided”.
    op.drop_index("ix_action_approvals_approver_decided", table_name="action_approvals")
    # Run drop table using “action_approvals”.
    op.drop_table("action_approvals")
    # Run drop index using “uq_access_requests_one_open_per_target”.
    op.drop_index("uq_access_requests_one_open_per_target", table_name="access_requests")
    # Run drop index using “ix_access_requests_review_queue”.
    op.drop_index("ix_access_requests_review_queue", table_name="access_requests")
    # Run drop index using “ix_access_requests_requester_created”.
    op.drop_index("ix_access_requests_requester_created", table_name="access_requests")
    # Run drop table using “access_requests”.
    op.drop_table("access_requests")
    # Run drop constraint using “ck_security_audit_reason_code”.
    op.drop_constraint("ck_security_audit_reason_code", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_reason_code” in the operation started above.
        "ck_security_audit_reason_code", "security_audit_events",
        # Use “reason_code IS NULL OR reason_code IN ('permission_denied', 'not_fou…” in the operation started above.
        "reason_code IS NULL OR reason_code IN ('permission_denied', 'not_found_or_out_of_scope', "
        "'retrieval_error', 'assistant_disabled', 'provider_error', 'invalid_tool_call', "
        "'tool_limit', 'tool_error', 'empty_response')",
    )
    # Run drop constraint using “ck_security_audit_target_type”.
    op.drop_constraint("ck_security_audit_target_type", "security_audit_events", type_="check")
    # Create check constraint using “ck_security_audit_target_type”.
    op.create_check_constraint("ck_security_audit_target_type", "security_audit_events", "target_type IS NULL OR target_type IN ('ticket', 'document')")
    # Run drop constraint using “ck_security_audit_operation_key”.
    op.drop_constraint("ck_security_audit_operation_key", "security_audit_events", type_="check")
    # Create check constraint.
    op.create_check_constraint(
        # Use “ck_security_audit_operation_key” in the operation started above.
        "ck_security_audit_operation_key", "security_audit_events",
        # Use “operation_key IN ('ticket.search', 'ticket.read', 'document.search',…” in the operation started above.
        "operation_key IN ('ticket.search', 'ticket.read', 'document.search', 'document.read', "
        "'assistant.request', 'assistant.tool.search_tickets', 'assistant.tool.get_ticket', "
        "'assistant.tool.search_documents', 'assistant.tool.get_document', 'assistant.tool.unknown')",
    )
    # Run bindparams using IDs set to item at position 0 in item (counting from zero) for each item in permissions on text using “DELETE FROM role_permissions WHERE permission_id = ANY(:ids)” on sa.
    op.execute(sa.text("DELETE FROM role_permissions WHERE permission_id = ANY(:ids)").bindparams(ids=[item[0] for item in PERMISSIONS]))
    # Run bindparams using IDs set to item at position 0 in item (counting from zero) for each item in permissions on text using “DELETE FROM permissions WHERE permission_id = ANY(:ids)” on sa.
    op.execute(sa.text("DELETE FROM permissions WHERE permission_id = ANY(:ids)").bindparams(ids=[item[0] for item in PERMISSIONS]))
