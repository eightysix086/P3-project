# A role groups permissions, and a permission names one specific action such as reading assigned tickets.
# The database supplies the account’s grants. Helpers here let callers ask whether a grant exists and
# return a forbidden response when a required grant is missing. Other modules use these shared names when
# they check access.

"""Server-side permission keys and fail-closed authorization helpers."""

# Bring in any for describing what kind of values the code expects.
from typing import Any

# Bring in HTTP exception, status for receiving web requests and sending responses.
from fastapi import HTTPException, status


# Keep a fixed list of the four roles the application recognizes.
ALLOWED_ROLE_KEYS = frozenset(
    # Use a set of 4 items in the operation started above.
    {"employee", "support", "administrator", "human_approver"}
)

# Name the permission the server checks for ticket create own.
TICKET_CREATE_OWN = "ticket.create.own"
TICKET_CREATE_ASSISTANT = "ticket.create.assistant"
# Name the permission the server checks for ticket read own.
TICKET_READ_OWN = "ticket.read.own"
# Name the permission the server checks for ticket comment own.
TICKET_COMMENT_OWN = "ticket.comment.own"
# Name the permission the server checks for ticket read assigned.
TICKET_READ_ASSIGNED = "ticket.read.assigned"
# Name the permission the server checks for ticket comment assigned.
TICKET_COMMENT_ASSIGNED = "ticket.comment.assigned"
# Name the permission the server checks for ticket read all.
TICKET_READ_ALL = "ticket.read.all"
# Name the permission the server checks for ticket comment all.
TICKET_COMMENT_ALL = "ticket.comment.all"
# Name the permission the server checks for ticket assign.
TICKET_ASSIGN = "ticket.assign"
# Name the permission the server checks for ticket review.
TICKET_REVIEW = "ticket.review"
# Name the permission the server checks for document create.
DOCUMENT_CREATE = "document.create"
# Name the permission the server checks for document read role.
DOCUMENT_READ_ROLE = "document.read.role"
# Name the permission the server checks for demo accounts read.
DEMO_ACCOUNTS_READ = "demo_accounts.read"
# Name the permission the server checks for demo accounts create.
DEMO_ACCOUNTS_CREATE = "demo_accounts.create"
# Name the permission the server checks for demo accounts assign role.
DEMO_ACCOUNTS_ASSIGN_ROLE = "demo_accounts.assign_role"
# Name the permission the server checks for demo accounts set active.
DEMO_ACCOUNTS_SET_ACTIVE = "demo_accounts.set_active"
# Name the permission the server checks for access request create.
ACCESS_REQUEST_CREATE = "access_request.create"
# Name the permission the server checks for action approval review.
ACTION_APPROVAL_REVIEW = "action_approval.review"
# Name the permission the server checks for Google calendar create.
GOOGLE_CALENDAR_CREATE = "google.calendar.create"
# Name the permission the server checks for audit read.
AUDIT_READ = "audit.read"


# Check whether the signed-in account has the permission this action needs.
def has_permission(user: dict[str, Any], permission: str) -> bool:
    """Return whether the database-resolved current user has a permission."""
    # Look for the requested permission in the account’s permissions. A missing list gives the account no permissions.
    return permission in user.get("permissions", ())


# Stop a protected action if this account is missing the required permission.
def require_permission(user: dict[str, Any], permission: str) -> None:
    """Reject a protected operation unless the current user has its grant."""
    # Enter the denial path when the account lacks the required permission.
    if not has_permission(user, permission):
        # Stop this path by raising a web error response using status code set to HTTP 403 forbidden from status, detail set to “You do not have permission to perform this action.”.
        raise HTTPException(
            # Return HTTP 403 to indicate that a security or permission rule blocked the requested action.
            status_code=status.HTTP_403_FORBIDDEN,
            # Give the caller a clear explanation of the denial.
            detail="You do not have permission to perform this action.",
        )
