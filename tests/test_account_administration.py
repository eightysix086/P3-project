"""Exercise administrator account mutations and their security/audit boundaries.

The tests communicate with account-management HTTP routes using synthetic identities
and assert role, activation, self-mutation, identity, CSRF, and attributable-audit
rules without changing real accounts.
"""

from __future__ import annotations

from uuid import uuid4

import pytest

from tests.helpers import login

pytestmark = pytest.mark.database


def _csrf(client) -> str:
    return client.get("/auth/me").json()["csrf_token"]


def test_non_administrator_cannot_administer_accounts(client, make_user):
    employee = make_user("employee")
    login(client, employee)
    token = _csrf(client)

    assert client.get("/admin/accounts").status_code == 403
    assert client.post(
        "/admin/accounts",
        json={"identity_subject": "denied-user.demo", "role": "employee"},
        headers={"X-CSRF-Token": token},
    ).status_code == 403


def test_admin_create_is_synthetic_only_and_audited(client, make_user, db):
    administrator = make_user("administrator")
    login(client, administrator)
    token = _csrf(client)
    identity = f"created-{uuid4().hex[:10]}.demo"

    response = client.post(
        "/admin/accounts",
        json={"identity_subject": identity, "role": "support"},
        headers={"X-CSRF-Token": token},
    )

    assert response.status_code == 201
    account = response.json()["account"]
    assert account["identity_subject"] == identity
    assert account["roles"] == ["support"]
    stored = db["connection"].execute(
        "SELECT user_id, is_synthetic FROM users WHERE identity_subject = %s", (identity,)
    ).fetchone()
    assert stored["is_synthetic"] is True
    db["created_users"].append(stored["user_id"])
    audit = db["connection"].execute(
        """SELECT actor_user_id, target_user_id, action_key, event_details
           FROM demo_account_audit_events WHERE target_user_id = %s""",
        (stored["user_id"],),
    ).fetchone()
    assert audit["actor_user_id"] == administrator["user_id"]
    assert audit["action_key"] == "demo_account.created"
    assert audit["event_details"]["roles"] == ["support"]


def test_create_rejects_non_demo_identity_and_client_controlled_synthetic_flag(client, make_user):
    administrator = make_user("administrator")
    login(client, administrator)
    token = _csrf(client)

    invalid_identity = client.post(
        "/admin/accounts",
        json={"identity_subject": "real.person@example.com", "role": "employee"},
        headers={"X-CSRF-Token": token},
    )
    forged_flag = client.post(
        "/admin/accounts",
        json={"identity_subject": "forged.demo", "role": "employee", "is_synthetic": False},
        headers={"X-CSRF-Token": token},
    )
    assert invalid_identity.status_code == 422
    assert forged_flag.status_code == 422


@pytest.mark.parametrize("endpoint", ["role", "active"])
def test_admin_cannot_change_own_role_or_active_state(client, make_user, endpoint):
    administrator = make_user("administrator")
    login(client, administrator)
    token = _csrf(client)
    if endpoint == "role":
        response = client.put(
            f"/admin/accounts/{administrator['user_id']}/role",
            json={"role": "employee"},
            headers={"X-CSRF-Token": token},
        )
    else:
        response = client.patch(
            f"/admin/accounts/{administrator['user_id']}/active",
            json={"is_active": False},
            headers={"X-CSRF-Token": token},
        )
    assert response.status_code == 403


@pytest.mark.parametrize("endpoint", ["role", "active"])
def test_admin_cannot_change_non_synthetic_target(client, make_user, db, endpoint):
    administrator = make_user("administrator")
    non_synthetic = make_user("employee", synthetic=False)
    login(client, administrator)
    token = _csrf(client)
    if endpoint == "role":
        response = client.put(
            f"/admin/accounts/{non_synthetic['user_id']}/role",
            json={"role": "support"},
            headers={"X-CSRF-Token": token},
        )
    else:
        response = client.patch(
            f"/admin/accounts/{non_synthetic['user_id']}/active",
            json={"is_active": False},
            headers={"X-CSRF-Token": token},
        )
    assert response.status_code == 404


def test_role_and_active_changes_write_attributable_audit_events(client, make_user, db):
    administrator = make_user("administrator")
    target = make_user("employee")
    login(client, administrator)
    token = _csrf(client)

    role_response = client.put(
        f"/admin/accounts/{target['user_id']}/role",
        json={"role": "support"},
        headers={"X-CSRF-Token": token},
    )
    active_response = client.patch(
        f"/admin/accounts/{target['user_id']}/active",
        json={"is_active": False},
        headers={"X-CSRF-Token": token},
    )
    events = db["connection"].execute(
        """SELECT actor_user_id, target_user_id, action_key, event_details
           FROM demo_account_audit_events WHERE target_user_id = %s""",
        (target["user_id"],),
    ).fetchall()

    assert role_response.status_code == 200
    assert active_response.status_code == 200
    assert {event["action_key"] for event in events} == {
        "demo_account.roles_changed",
        "demo_account.deactivated",
    }
    assert all(event["actor_user_id"] == administrator["user_id"] for event in events)


def test_admin_mutations_reject_missing_csrf(client, make_user):
    administrator = make_user("administrator")
    login(client, administrator)
    response = client.post(
        "/admin/accounts",
        json={"identity_subject": "no-csrf.demo", "role": "employee"},
    )
    assert response.status_code == 403
