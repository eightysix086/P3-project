"""Validate deterministic demo-account setup against its public manifest.

The tests compare seeded synthetic identities, password behavior, roles, and
idempotence through the seed module and HTTP login path without introducing secrets
or relying on production accounts.
"""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
from uuid import uuid4

import pytest
from pwdlib import PasswordHash

from app import seed_demo_accounts as seed
from tests.helpers import login


pytestmark = pytest.mark.database
ROOT = Path(__file__).resolve().parents[1]
_hasher = PasswordHash.recommended()
_manifest = json.loads((ROOT / "demo-accounts.public.json").read_text(encoding="utf-8"))
_accounts = _manifest["accounts"]


class _Result:
    def __init__(self, *, one=None, many=None):
        self._one = one
        self._many = many or []

    def fetchone(self):
        return self._one

    def fetchall(self):
        return self._many


class _FakeSeedConnection:
    """In-memory PostgreSQL stand-in; it never opens a database connection."""

    def __init__(self, *, database="p3_dev", privileged=False, users=None, unrelated=None):
        self.database = database
        self.privileged = privileged
        self.role_ids = {role: uuid4() for role in ("administrator", "employee", "support")}
        self.role_by_id = {value: key for key, value in self.role_ids.items()}
        self.users = users or {}
        self.unrelated = unrelated
        self.mutations = []
        self._snapshot = None

    def __enter__(self):
        self._snapshot = (deepcopy(self.users), deepcopy(self.unrelated), list(self.mutations))
        return self

    def __exit__(self, error_type, _error, _traceback):
        if error_type is not None and self._snapshot:
            self.users, self.unrelated, self.mutations = self._snapshot
        return False

    def execute(self, statement, parameters=()):
        sql = " ".join(str(statement).split()).lower()
        if sql.startswith("select current_database()"):
            return _Result(
                one={
                    "database_name": self.database,
                    "role_name": "p3_dev",
                    "is_superuser": self.privileged,
                    "can_create_database": False,
                    "can_create_roles": False,
                }
            )
        if sql.startswith("select role_key, role_id from roles"):
            return _Result(
                many=[{"role_key": role, "role_id": self.role_ids[role]} for role in parameters[0]]
            )
        if "from users as u" in sql:
            identities = set(parameters[0])
            return _Result(many=[row for name, row in self.users.items() if name in identities])
        if sql.startswith("insert into users"):
            user_id, identity, display_name, email, password_hash = parameters
            self.users[identity] = {
                "user_id": user_id,
                "identity_subject": identity,
                "display_name": display_name,
                "email": email,
                "password_hash": password_hash,
                "is_active": True,
                "is_synthetic": True,
                "roles": [],
            }
            self.mutations.append(("insert_user", identity))
            return _Result()
        if sql.startswith("insert into user_roles"):
            user_id, role_id = parameters
            row = next(value for value in self.users.values() if value["user_id"] == user_id)
            row["roles"] = [self.role_by_id[role_id]]
            self.mutations.append(("insert_role", row["identity_subject"]))
            return _Result()
        if sql.startswith("update users set display_name"):
            display_name, user_id = parameters
            row = next(value for value in self.users.values() if value["user_id"] == user_id)
            row["display_name"] = display_name
            self.mutations.append(("update_display_name", row["identity_subject"]))
            return _Result()
        raise AssertionError(f"Unexpected seeder SQL in fake connection: {statement}")


def _settings(**overrides):
    values = {
        "POSTGRES_DB": "p3_dev",
        "POSTGRES_USER": "local_app_role",
        "POSTGRES_PASSWORD": "synthetic-test-config-not-used-for-a-connection",
        "DATABASE_HOST": "127.0.0.1",
        "DATABASE_PORT": "5433",
    }
    values.update(overrides)
    return values


def _existing_row(account, password, role_id):
    return {
        "user_id": uuid4(),
        "identity_subject": account["identity_subject"],
        "display_name": account["display_name"],
        "email": f"{account['identity_subject']}@example.test",
        "password_hash": _hasher.hash(password),
        "is_active": True,
        "is_synthetic": True,
        "roles": [account["role"]],
    }


@pytest.mark.parametrize(
    ("target", "settings"),
    [
        ("p3_test", _settings(POSTGRES_DB="p3_test")),
        ("p3_dev", _settings(POSTGRES_DB="p3_test")),
        ("p3_dev", _settings(DATABASE_HOST="192.0.2.10")),
        ("p3_dev", _settings(DATABASE_PORT="5432")),
        ("p3_prod", _settings(POSTGRES_DB="p3_prod")),
    ],
)
def test_seed_refuses_wrong_database_or_remote_target_before_connecting(target, settings):
    called = False

    def unexpected_connection():
        nonlocal called
        called = True
        raise AssertionError("Target safety must reject before connecting.")

    with pytest.raises(RuntimeError):
        seed.prepare_demo_accounts(target, settings=settings, connection_factory=unexpected_connection)
    assert called is False


def test_seed_refuses_privileged_or_misdirected_connection_before_writes():
    for fake in (_FakeSeedConnection(privileged=True), _FakeSeedConnection(database="p3_test")):
        with pytest.raises(RuntimeError):
            seed.prepare_demo_accounts(
                "p3_dev", settings=_settings(), connection_factory=lambda: fake
            )
        assert fake.mutations == []


def test_seed_is_repeatable_and_leaves_matching_passwords_roles_and_unrelated_users_unchanged():
    unrelated_id = uuid4()
    unrelated = {"user_id": unrelated_id, "display_name": "Unrelated synthetic account"}
    fake = _FakeSeedConnection(unrelated=unrelated)
    settings = _settings()

    first = seed.prepare_demo_accounts(
        "p3_dev", settings=settings, connection_factory=lambda: fake
    )
    assert first == {"created": 3, "renamed": 0, "preserved": 0}
    assert set(fake.users) == {row["identity_subject"] for row in _accounts}
    initial_hashes = {name: row["password_hash"] for name, row in fake.users.items()}
    assert fake.users["administrator.demo"]["roles"] == ["administrator"]
    assert fake.users["employee.demo"]["roles"] == ["employee"]
    assert fake.users["support.demo"]["roles"] == ["support"]
    assert fake.unrelated == unrelated
    mutation_count = len(fake.mutations)

    second = seed.prepare_demo_accounts(
        "p3_dev", settings=settings, connection_factory=lambda: fake
    )

    assert second == {"created": 0, "renamed": 0, "preserved": 3}
    assert len(fake.mutations) == mutation_count
    assert {name: row["password_hash"] for name, row in fake.users.items()} == initial_hashes
    for account in _accounts:
        row = fake.users[account["identity_subject"]]
        assert _hasher.verify(account["password"], row["password_hash"])


def test_seed_refuses_existing_password_mismatch_without_changing_any_account():
    account = _accounts[0]
    fake = _FakeSeedConnection(
        users={
            account["identity_subject"]: _existing_row(
                account, "different-old-synthetic-password", uuid4()
            )
        }
    )
    stored_hash = fake.users[account["identity_subject"]]["password_hash"]

    with pytest.raises(RuntimeError, match="refusing to change its password"):
        seed.prepare_demo_accounts(
            "p3_dev", settings=_settings(), connection_factory=lambda: fake
        )

    assert fake.mutations == []
    assert fake.users[account["identity_subject"]]["password_hash"] == stored_hash


def test_seed_renames_only_known_legacy_demo_accounts_and_never_changes_their_passwords():
    fake = _FakeSeedConnection()
    for account in _accounts:
        row = _existing_row(account, account["password"], fake.role_ids[account["role"]])
        row["display_name"] = {
            "administrator.demo": "CEO Demo",
            "employee.demo": "Employee Demo",
            "support.demo": "Support Demo",
        }[account["identity_subject"]]
        fake.users[account["identity_subject"]] = row
    initial_hashes = {name: row["password_hash"] for name, row in fake.users.items()}

    result = seed.prepare_demo_accounts(
        "p3_dev", settings=_settings(), connection_factory=lambda: fake
    )

    assert result == {"created": 0, "renamed": 3, "preserved": 0}
    assert {name: row["display_name"] for name, row in fake.users.items()} == {
        "administrator.demo": "Bob",
        "employee.demo": "John",
        "support.demo": "Michael",
    }
    assert {name: row["password_hash"] for name, row in fake.users.items()} == initial_hashes
    assert all(action == "update_display_name" for action, _ in fake.mutations)


def test_local_credential_override_must_match_tracked_public_values(monkeypatch, tmp_path):
    altered = deepcopy(_manifest)
    altered["accounts"][0]["password"] = "different-but-long-enough-demo-password"
    local_file = tmp_path / "p3-demo-credentials.local.json"
    local_file.write_text(json.dumps(altered), encoding="utf-8")
    monkeypatch.setattr(seed, "LOCAL_CREDENTIALS_PATH", local_file)

    with pytest.raises(RuntimeError, match="differ from the shared public"):
        seed._load_demo_credentials()


@pytest.mark.parametrize(
    ("identity", "expected_role", "required_permissions", "forbidden_permissions"),
    [
        (
            "administrator.demo",
            "administrator",
            {"ticket.read.all", "demo_accounts.read", "demo_accounts.create"},
            {"ticket.create.own", "ticket.comment.own"},
        ),
        (
            "employee.demo",
            "employee",
            {"ticket.create.own", "ticket.read.own", "ticket.comment.own"},
            {"ticket.read.all", "demo_accounts.read"},
        ),
        (
            "support.demo",
            "support",
            {"ticket.read.assigned", "ticket.comment.assigned", "document.read.role"},
            {"ticket.create.own", "demo_accounts.create"},
        ),
    ],
)
def test_shared_demo_credentials_authenticate_with_expected_roles_and_permissions(
    client, db, identity, expected_role, required_permissions, forbidden_permissions
):
    account = next(row for row in _accounts if row["identity_subject"] == identity)
    existing = db["connection"].execute(
        "SELECT 1 FROM users WHERE identity_subject = %s", (identity,)
    ).fetchone()
    assert existing is None, "The test seeder must not share fixed identities with existing p3_test rows."
    role = db["connection"].execute(
        "SELECT role_id FROM roles WHERE role_key = %s", (expected_role,)
    ).fetchone()
    user_id = uuid4()
    db["connection"].execute(
        """INSERT INTO users (
               user_id, identity_subject, display_name, email, password_hash,
               is_active, is_synthetic
           ) VALUES (%s, %s, %s, %s, %s, TRUE, TRUE)""",
        (
            user_id,
            identity,
            account["display_name"],
            f"{identity}@example.test",
            _hasher.hash(account["password"]),
        ),
    )
    db["connection"].execute(
        "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
        (user_id, role["role_id"]),
    )
    db["created_users"].append(user_id)

    authenticated = login(client, {"identity_subject": identity, "password": account["password"]})
    assert authenticated["user"]["roles"] == [expected_role]
    permissions = set(authenticated["user"]["permissions"])
    assert required_permissions <= permissions
    assert forbidden_permissions.isdisjoint(permissions)


def test_public_demo_credential_document_matches_tracked_manifest():
    documentation = (ROOT / "docs/demo-accounts.md").read_text(encoding="utf-8")
    for account in _accounts:
        assert account["identity_subject"] in documentation
        assert account["password"] in documentation
        assert account["role"] in documentation
