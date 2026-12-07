# These cases check whether synthetic account changes are restricted to accounts with the relevant
# administration grants and whether those changes affect later server requests.

"""Exercise administrator account mutations and their security/audit boundaries.

The tests communicate with account-management HTTP routes using synthetic identities
and assert role, activation, self-mutation, identity, CSRF, and attributable-audit
rules without changing real accounts.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in a random unique ID for working with unique IDs.
from uuid import uuid4

# Bring in pytest for running automated checks.
import pytest

# Make login available in this file.
from tests.helpers import login

# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database


# Work with CSRF.
def _csrf(client) -> str:
    # Return “csrf_token” in JSON on a GET request from client to “/auth/me” to the caller.
    return client.get("/auth/me").json()["csrf_token"]


# Check that non administrator cannot administer accounts.
def test_non_administrator_cannot_administer_accounts(client, make_user):
    # Save make user using “employee” as employee.
    employee = make_user("employee")
    # Run login using client.
    login(client, employee)
    # Save CSRF using client as token.
    token = _csrf(client)

    # Fail this check unless status code from a GET request from client to “/admin/accounts” equals 403.
    assert client.get("/admin/accounts").status_code == 403
    # Fail this check unless status code from post using “/admin/accounts” on client equals 403.
    assert client.post(
        # Use “/admin/accounts” in the operation started above.
        "/admin/accounts",
        # Give this call a record with “identity_subject”, “role” for JSON.
        json={"identity_subject": "denied-user.demo", "role": "employee"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    # Use 403 in the operation started above.
    ).status_code == 403


# Check that admin create is synthetic only and audited.
def test_admin_create_is_synthetic_only_and_audited(client, make_user, db):
    # Save make user using “administrator” as administrator.
    administrator = make_user("administrator")
    # Run login using client.
    login(client, administrator)
    # Save CSRF using client as token.
    token = _csrf(client)
    # Save text combining “created-” with the part of hex from a random unique ID from the beginning up to 10 as identity.
    identity = f"created-{uuid4().hex[:10]}.demo"

    # Save post using “/admin/accounts” on client as response.
    response = client.post(
        # Use “/admin/accounts” in the operation started above.
        "/admin/accounts",
        # Give this call a record with “identity_subject”, “role” for JSON.
        json={"identity_subject": identity, "role": "support"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )

    # Expect HTTP 201, the status used when the server saves a new resource.
    assert response.status_code == 201
    # Save “account” in JSON on response as account.
    account = response.json()["account"]
    # Fail this check unless “identity_subject” in account equals identity.
    assert account["identity_subject"] == identity
    # Fail this check unless “roles” in account equals “support”.
    assert account["roles"] == ["support"]
    # Save one result row from the result of running “SELECT user_id, is_synthetic FROM users WHERE identity_subject = %s” with identity as stored.
    stored = db["connection"].execute(
        # Use “SELECT user_id, is_synthetic FROM users WHERE identity_subject = %s” in the operation started above.
        "SELECT user_id, is_synthetic FROM users WHERE identity_subject = %s", (identity,)
    ).fetchone()
    # Fail this check unless “is_synthetic” in stored is yes.
    assert stored["is_synthetic"] is True
    # Append “user_id” in stored to “created_users” in db.
    db["created_users"].append(stored["user_id"])
    # Save one result row from the result of running a database read involving demo account audit events with “user_id” in stored as audit.
    audit = db["connection"].execute(
        # Read matching data from the demo_account_audit_events table. The WHERE conditions decide which
        # rows qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT actor_user_id, target_user_id, action_key, event_details
           FROM demo_account_audit_events WHERE target_user_id = %s""",
        # Use “user_id” in stored in the operation started above.
        (stored["user_id"],),
    ).fetchone()
    # Fail this check unless “actor_user_id” in audit equals “user_id” in administrator.
    assert audit["actor_user_id"] == administrator["user_id"]
    # Fail this check unless “action_key” in audit equals “demo_account.created”.
    assert audit["action_key"] == "demo_account.created"
    # Fail this check unless “roles” in “event_details” in audit equals “support”.
    assert audit["event_details"]["roles"] == ["support"]


# Check that create rejects non demo identity and client controlled synthetic flag.
def test_create_rejects_non_demo_identity_and_client_controlled_synthetic_flag(client, make_user):
    # Save make user using “administrator” as administrator.
    administrator = make_user("administrator")
    # Run login using client.
    login(client, administrator)
    # Save CSRF using client as token.
    token = _csrf(client)

    # Save post using “/admin/accounts” on client as invalid identity.
    invalid_identity = client.post(
        # Use “/admin/accounts” in the operation started above.
        "/admin/accounts",
        # Give this call a record with “identity_subject”, “role” for JSON.
        json={"identity_subject": "real.person@example.com", "role": "employee"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Save post using “/admin/accounts” on client as forged flag.
    forged_flag = client.post(
        # Use “/admin/accounts” in the operation started above.
        "/admin/accounts",
        # Give this call a record with “identity_subject”, “role”, “is_synthetic” for JSON.
        json={"identity_subject": "forged.demo", "role": "employee", "is_synthetic": False},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Expect HTTP 422 because some submitted values do not match what the endpoint accepts.
    assert invalid_identity.status_code == 422
    # Expect HTTP 422 because some submitted values do not match what the endpoint accepts.
    assert forged_flag.status_code == 422


# Apply parametrize using “endpoint”, “role” and “active” on mark from pytest to test admin cannot change own role or active state.
@pytest.mark.parametrize("endpoint", ["role", "active"])
# Check that admin cannot change own role or active state.
def test_admin_cannot_change_own_role_or_active_state(client, make_user, endpoint):
    # Save make user using “administrator” as administrator.
    administrator = make_user("administrator")
    # Run login using client.
    login(client, administrator)
    # Save CSRF using client as token.
    token = _csrf(client)
    # Continue here if endpoint equals “role”.
    if endpoint == "role":
        # Save put using text combining “/admin/accounts/” with “user_id” in administrator on client as response.
        response = client.put(
            # Use text combining “/admin/accounts/” with “user_id” in administrator in the operation started above.
            f"/admin/accounts/{administrator['user_id']}/role",
            # Give this call a record with “role” for JSON.
            json={"role": "employee"},
            # Give this call a record with “X-CSRF-Token” for headers.
            headers={"X-CSRF-Token": token},
        )
    # Use this path when none of the preceding conditions matched.
    else:
        # Save patch using text combining “/admin/accounts/” with “user_id” in administrator on client as response.
        response = client.patch(
            # Use text combining “/admin/accounts/” with “user_id” in administrator in the operation started above.
            f"/admin/accounts/{administrator['user_id']}/active",
            # Give this call a record with “is_active” for JSON.
            json={"is_active": False},
            # Give this call a record with “X-CSRF-Token” for headers.
            headers={"X-CSRF-Token": token},
        )
    # Expect HTTP 403 because a security or permission check refused the action.
    assert response.status_code == 403


# Apply parametrize using “endpoint”, “role” and “active” on mark from pytest to test admin cannot change non synthetic target.
@pytest.mark.parametrize("endpoint", ["role", "active"])
# Check that admin cannot change non synthetic target.
def test_admin_cannot_change_non_synthetic_target(client, make_user, db, endpoint):
    # Save make user using “administrator” as administrator.
    administrator = make_user("administrator")
    # Save make user using “employee” as non synthetic.
    non_synthetic = make_user("employee", synthetic=False)
    # Run login using client.
    login(client, administrator)
    # Save CSRF using client as token.
    token = _csrf(client)
    # Continue here if endpoint equals “role”.
    if endpoint == "role":
        # Save put using text combining “/admin/accounts/” with “user_id” in non synthetic on client as response.
        response = client.put(
            # Use text combining “/admin/accounts/” with “user_id” in non synthetic in the operation started above.
            f"/admin/accounts/{non_synthetic['user_id']}/role",
            # Give this call a record with “role” for JSON.
            json={"role": "support"},
            # Give this call a record with “X-CSRF-Token” for headers.
            headers={"X-CSRF-Token": token},
        )
    # Use this path when none of the preceding conditions matched.
    else:
        # Save patch using text combining “/admin/accounts/” with “user_id” in non synthetic on client as response.
        response = client.patch(
            # Use text combining “/admin/accounts/” with “user_id” in non synthetic in the operation started above.
            f"/admin/accounts/{non_synthetic['user_id']}/active",
            # Give this call a record with “is_active” for JSON.
            json={"is_active": False},
            # Give this call a record with “X-CSRF-Token” for headers.
            headers={"X-CSRF-Token": token},
        )
    # Expect HTTP 404 because this resource is unavailable to the caller. A scoped lookup can give this
    # answer for a hidden record too.
    assert response.status_code == 404


# Check that role and active changes write attributable audit events.
def test_role_and_active_changes_write_attributable_audit_events(client, make_user, db):
    # Save make user using “administrator” as administrator.
    administrator = make_user("administrator")
    # Save make user using “employee” as target.
    target = make_user("employee")
    # Run login using client.
    login(client, administrator)
    # Save CSRF using client as token.
    token = _csrf(client)

    # Save put using text combining “/admin/accounts/” with “user_id” in target on client as role response.
    role_response = client.put(
        # Use text combining “/admin/accounts/” with “user_id” in target in the operation started above.
        f"/admin/accounts/{target['user_id']}/role",
        # Give this call a record with “role” for JSON.
        json={"role": "support"},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Save patch using text combining “/admin/accounts/” with “user_id” in target on client as active response.
    active_response = client.patch(
        # Use text combining “/admin/accounts/” with “user_id” in target in the operation started above.
        f"/admin/accounts/{target['user_id']}/active",
        # Give this call a record with “is_active” for JSON.
        json={"is_active": False},
        # Give this call a record with “X-CSRF-Token” for headers.
        headers={"X-CSRF-Token": token},
    )
    # Save all result rows from the result of running a database read involving demo account audit events with “user_id” in target as events.
    events = db["connection"].execute(
        # Read matching data from the demo_account_audit_events table. The WHERE conditions decide which
        # rows qualify. The driver receives the values for the placeholders separately from the query text.
        """SELECT actor_user_id, target_user_id, action_key, event_details
           FROM demo_account_audit_events WHERE target_user_id = %s""",
        # Use “user_id” in target in the operation started above.
        (target["user_id"],),
    ).fetchall()

    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert role_response.status_code == 200
    # Expect HTTP 200, which means this request succeeded and can return a response body.
    assert active_response.status_code == 200
    # Fail this check unless “action_key” in event for each event in events equals “demo_account.roles_changed” and “demo_account.deactivated”.
    assert {event["action_key"] for event in events} == {
        # Use “demo_account.roles_changed” in the operation started above.
        "demo_account.roles_changed",
        # Use “demo_account.deactivated” in the operation started above.
        "demo_account.deactivated",
    }
    # Fail this check unless whether every item meets the check in “actor_user_id” in event equals “user_id” in administrator for each event in events.
    assert all(event["actor_user_id"] == administrator["user_id"] for event in events)


# Check that admin mutations reject missing CSRF.
def test_admin_mutations_reject_missing_csrf(client, make_user):
    # Save make user using “administrator” as administrator.
    administrator = make_user("administrator")
    # Run login using client.
    login(client, administrator)
    # Save post using “/admin/accounts” on client as response.
    response = client.post(
        # Use “/admin/accounts” in the operation started above.
        "/admin/accounts",
        # Give this call a record with “identity_subject”, “role” for JSON.
        json={"identity_subject": "no-csrf.demo", "role": "employee"},
    )
    # Expect HTTP 403 because a security or permission check refused the action.
    assert response.status_code == 403
