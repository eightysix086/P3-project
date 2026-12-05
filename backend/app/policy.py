"""Server-side permission keys and fail-closed authorization helpers."""

from typing import Any

from fastapi import HTTPException, status


ALLOWED_ROLE_KEYS = frozenset(
    {"employee", "support", "administrator", "human_approver"}
)

TICKET_CREATE_OWN = "ticket.create.own"
TICKET_READ_OWN = "ticket.read.own"
TICKET_COMMENT_OWN = "ticket.comment.own"
TICKET_READ_ASSIGNED = "ticket.read.assigned"
TICKET_COMMENT_ASSIGNED = "ticket.comment.assigned"
TICKET_READ_ALL = "ticket.read.all"
TICKET_COMMENT_ALL = "ticket.comment.all"
TICKET_ASSIGN = "ticket.assign"
DOCUMENT_READ_ROLE = "document.read.role"
DEMO_ACCOUNTS_READ = "demo_accounts.read"
DEMO_ACCOUNTS_CREATE = "demo_accounts.create"
DEMO_ACCOUNTS_ASSIGN_ROLE = "demo_accounts.assign_role"
DEMO_ACCOUNTS_SET_ACTIVE = "demo_accounts.set_active"
ACCESS_REQUEST_CREATE = "access_request.create"
ACTION_APPROVAL_REVIEW = "action_approval.review"
AUDIT_READ = "audit.read"


def has_permission(user: dict[str, Any], permission: str) -> bool:
    """Return whether the database-resolved current user has a permission."""
    return permission in user.get("permissions", ())


def require_permission(user: dict[str, Any], permission: str) -> None:
    """Reject a protected operation unless the current user has its grant."""
    # Fail closed when the database-resolved permission set does not include the requested grant.
    if not has_permission(user, permission):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You do not have permission to perform this action.",
        )
