# These cases exercise the setup logic with controlled inputs. They verify that the synthetic accounts and
# public descriptions can be prepared consistently and that local credentials are handled through the
# intended paths.

"""Validate deterministic demo-account setup against its public manifest.

The tests compare seeded synthetic identities, password behavior, roles, and
idempotence through the seed module and HTTP login path without introducing secrets
or relying on production accounts.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Make deepcopy available in this file.
from copy import deepcopy
# Bring in JSON for reading and writing JSON data.
import json
# Bring in path for handling file and folder paths.
from pathlib import Path
# Bring in a random unique ID for working with unique IDs.
from uuid import uuid4

# Bring in pytest for running automated checks.
import pytest
# Make password hash available in this file.
from pwdlib import PasswordHash

# Make seed available in this file.
from app import seed_demo_accounts as seed
# Make login available in this file.
from tests.helpers import login


# Save database from mark from pytest as pytestmark.
pytestmark = pytest.mark.database
# Save item at position 1 in parents from resolve on a filesystem path using file (counting from zero) as root.
ROOT = Path(__file__).resolve().parents[1]
# Save recommended on password hash as hasher.
_hasher = PasswordHash.recommended()
# Save loads using read text using encoding set to “utf-8” on root divided by “demo-accounts.public.json” on JSON as manifest.
_manifest = json.loads((ROOT / "demo-accounts.public.json").read_text(encoding="utf-8"))
# Save “accounts” in manifest as accounts.
_accounts = _manifest["accounts"]


# Define the fields and behavior for result.
class _Result:
    # Work with init.
    def __init__(self, *, one=None, many=None):
        # Save one as one from self.
        self._one = one
        # Save many or an empty list as many from self.
        self._many = many or []

    # Work with fetchone.
    def fetchone(self):
        # Return one from self to the caller.
        return self._one

    # Work with fetchall.
    def fetchall(self):
        # Return many from self to the caller.
        return self._many


# Define the fields and behavior for fake seed connection.
class _FakeSeedConnection:
    """In-memory PostgreSQL stand-in; it never opens a database connection."""

    # Work with init.
    def __init__(self, *, database="p3_dev", privileged=False, users=None, unrelated=None):
        # Save database as database from self.
        self.database = database
        # Save privileged as privileged from self.
        self.privileged = privileged
        # Save role paired with a random unique ID for each role in “administrator” and “employee” and “support” as role IDs from self.
        self.role_ids = {role: uuid4() for role in ("administrator", "employee", "support")}
        # Save value paired with key for each key and value in items on role IDs from self as role by ID from self.
        self.role_by_id = {value: key for key, value in self.role_ids.items()}
        # Save users or an empty lookup table as users from self.
        self.users = users or {}
        # Save unrelated as unrelated from self.
        self.unrelated = unrelated
        # Start a list named mutations from self.
        self.mutations = []
        # Start with an empty value for snapshot from self.
        self._snapshot = None

    # Work with enter.
    def __enter__(self):
        # Save deepcopy using users from self and deepcopy using unrelated from self and a list made from mutations from self as snapshot from self.
        self._snapshot = (deepcopy(self.users), deepcopy(self.unrelated), list(self.mutations))
        # Return self to the caller.
        return self

    # Work with exit.
    def __exit__(self, error_type, _error, _traceback):
        # Continue here if error type is different from no value and snapshot from self.
        if error_type is not None and self._snapshot:
            # Save snapshot from self as users from self and unrelated from self and mutations from self.
            self.users, self.unrelated, self.mutations = self._snapshot
        # Return no to the caller.
        return False

    # Work with execute.
    def execute(self, statement, parameters=()):
        # Save join using split on statement as text on “” in lowercase as SQL.
        sql = " ".join(str(statement).split()).lower()
        # Continue here if startswith using “select current_database()” on SQL.
        if sql.startswith("select current_database()"):
            # Return result using one set to a record with “database_name”, “role_name”, “is_superuser”, “can_create_database” and more fields to the caller.
            return _Result(
                # Give this call a record with “database_name”, “role_name”, “is_superuser”, “can_create_database” and more fields for one.
                one={
                    # Put database from self in the “database_name” field.
                    "database_name": self.database,
                    # Put “p3_dev” in the “role_name” field.
                    "role_name": "p3_dev",
                    # Put privileged from self in the “is_superuser” field.
                    "is_superuser": self.privileged,
                    # Put no in the “can_create_database” field.
                    "can_create_database": False,
                    # Put no in the “can_create_roles” field.
                    "can_create_roles": False,
                }
            )
        # Continue here if startswith using “select role_key, role_id from roles” on SQL.
        if sql.startswith("select role_key, role_id from roles"):
            # Return result using many set to a record with “role_key”, “role_id” for each role in item at position 0 in parameters (counting from zero) to the caller.
            return _Result(
                # Give this call a record with “role_key”, “role_id” for each role in item at position 0 in parameters (counting from zero) for many.
                many=[{"role_key": role, "role_id": self.role_ids[role]} for role in parameters[0]]
            )
        # Continue here if “from users as u” appears in SQL.
        if "from users as u" in sql:
            # Save the unique items in item at position 0 in parameters (counting from zero) as identities.
            identities = set(parameters[0])
            # Return result using many set to row for each name and row in items on users from self where name appears in identities to the caller.
            return _Result(many=[row for name, row in self.users.items() if name in identities])
        # Continue here if startswith using “insert into users” on SQL.
        if sql.startswith("insert into users"):
            # Save parameters as a group of 5 items.
            user_id, identity, display_name, email, password_hash = parameters
            # Save a record with “user_id”, “identity_subject”, “display_name”, “email” and more fields as identity in users from self.
            self.users[identity] = {
                # Put user ID in the “user_id” field.
                "user_id": user_id,
                # Put identity in the “identity_subject” field.
                "identity_subject": identity,
                # Put display name in the “display_name” field.
                "display_name": display_name,
                # Put email in the “email” field.
                "email": email,
                # Put password hash in the “password_hash” field.
                "password_hash": password_hash,
                # Put yes in the “is_active” field.
                "is_active": True,
                # Put yes in the “is_synthetic” field.
                "is_synthetic": True,
                # Put an empty list in the “roles” field.
                "roles": [],
            }
            # Append “insert_user” and identity to mutations from self.
            self.mutations.append(("insert_user", identity))
            # Return result to the caller.
            return _Result()
        # Continue here if startswith using “insert into user_roles” on SQL.
        if sql.startswith("insert into user_roles"):
            # Save parameters as user ID and role ID.
            user_id, role_id = parameters
            # Save next using value for each value in values on users from self where “user_id” in value equals user ID as row.
            row = next(value for value in self.users.values() if value["user_id"] == user_id)
            # Save role ID in role by ID from self as “roles” in row.
            row["roles"] = [self.role_by_id[role_id]]
            # Append “insert_role” and “identity_subject” in row to mutations from self.
            self.mutations.append(("insert_role", row["identity_subject"]))
            # Return result to the caller.
            return _Result()
        # Continue here if startswith using “update users set display_name” on SQL.
        if sql.startswith("update users set display_name"):
            # Save parameters as display name and user ID.
            display_name, user_id = parameters
            # Save next using value for each value in values on users from self where “user_id” in value equals user ID as row.
            row = next(value for value in self.users.values() if value["user_id"] == user_id)
            # Save display name as “display_name” in row.
            row["display_name"] = display_name
            # Append “update_display_name” and “identity_subject” in row to mutations from self.
            self.mutations.append(("update_display_name", row["identity_subject"]))
            # Return result to the caller.
            return _Result()
        # Stop this path by raising assertion error using text combining “Unexpected seeder SQL in fake connection:” with statement.
        raise AssertionError(f"Unexpected seeder SQL in fake connection: {statement}")


# Work with settings.
def _settings(**overrides):
    # Save a record with “POSTGRES_DB”, “POSTGRES_USER”, “POSTGRES_PASSWORD”, “DATABASE_HOST” and more fields as values.
    values = {
        # Put “p3_dev” in the “POSTGRES_DB” field.
        "POSTGRES_DB": "p3_dev",
        # Put “local_app_role” in the “POSTGRES_USER” field.
        "POSTGRES_USER": "local_app_role",
        # Put “synthetic-test-config-not-used-for-a-connection” in the “POSTGRES_PASSWORD” field.
        "POSTGRES_PASSWORD": "synthetic-test-config-not-used-for-a-connection",
        # Put “127.0.0.1” in the “DATABASE_HOST” field.
        "DATABASE_HOST": "127.0.0.1",
        # Put “5433” in the “DATABASE_PORT” field.
        "DATABASE_PORT": "5433",
    }
    # Update overrides to values.
    values.update(overrides)
    # Return values to the caller.
    return values


# Work with existing row.
def _existing_row(account, password, role_id):
    # Return a record with “user_id”, “identity_subject”, “display_name”, “email” and more fields to the caller.
    return {
        # Put a random unique ID in the “user_id” field.
        "user_id": uuid4(),
        # Put “identity_subject” in account in the “identity_subject” field.
        "identity_subject": account["identity_subject"],
        # Put “display_name” in account in the “display_name” field.
        "display_name": account["display_name"],
        # Put text combining “@example.test” with “identity_subject” in account in the “email” field.
        "email": f"{account['identity_subject']}@example.test",
        # Put hash using password on hasher in the “password_hash” field.
        "password_hash": _hasher.hash(password),
        # Put yes in the “is_active” field.
        "is_active": True,
        # Put yes in the “is_synthetic” field.
        "is_synthetic": True,
        # Put “role” in account in the “roles” field.
        "roles": [account["role"]],
    }


# Apply parametrize using “target” and “settings”, a list of 5 items on mark from pytest to test seed refuses wrong database or remote target before connecting.
@pytest.mark.parametrize(
    # Use “target” and “settings” in the operation started above.
    ("target", "settings"),
    # Use a list of 5 items in the operation started above.
    [
        # Give this call “p3_test” for postgres db.
        ("p3_test", _settings(POSTGRES_DB="p3_test")),
        # Give this call “p3_test” for postgres db.
        ("p3_dev", _settings(POSTGRES_DB="p3_test")),
        # Give this call “192.0.2.10” for database host.
        ("p3_dev", _settings(DATABASE_HOST="192.0.2.10")),
        # Give this call “5432” for database port.
        ("p3_dev", _settings(DATABASE_PORT="5432")),
        # Give this call “p3_prod” for postgres db.
        ("p3_prod", _settings(POSTGRES_DB="p3_prod")),
    ],
)
# Check that seed refuses wrong database or remote target before connecting.
def test_seed_refuses_wrong_database_or_remote_target_before_connecting(target, settings):
    # Mark called as false for the checks that follow.
    called = False

    # Work with unexpected connection.
    def unexpected_connection():
        nonlocal called
        # Mark called as true for the checks that follow.
        called = True
        # Stop this path by raising assertion error using “Target safety must reject before connecting.”.
        raise AssertionError("Target safety must reject before connecting.")

    # Open or temporarily use raises using runtime error on pytest for the indented steps, then clean up on exit.
    with pytest.raises(RuntimeError):
        # Run prepare demo accounts using target.
        seed.prepare_demo_accounts(target, settings=settings, connection_factory=unexpected_connection)
    # Fail this check unless called is no.
    assert called is False


# Check that seed refuses privileged or misdirected connection before writes.
def test_seed_refuses_privileged_or_misdirected_connection_before_writes():
    # Repeat these steps for each fake in fake seed connection using privileged set to yes and fake seed connection using database set to “p3_test”.
    for fake in (_FakeSeedConnection(privileged=True), _FakeSeedConnection(database="p3_test")):
        # Open or temporarily use raises using runtime error on pytest for the indented steps, then clean up on exit.
        with pytest.raises(RuntimeError):
            # Run prepare demo accounts.
            seed.prepare_demo_accounts(
                # Give this call settings for settings.
                "p3_dev", settings=_settings(), connection_factory=lambda: fake
            )
        # Fail this check unless mutations from fake equals an empty list.
        assert fake.mutations == []


# Check that seed is repeatable and leaves matching passwords roles and unrelated users unchanged.
def test_seed_is_repeatable_and_leaves_matching_passwords_roles_and_unrelated_users_unchanged():
    # Save a random unique ID as unrelated ID.
    unrelated_id = uuid4()
    # Save a record with “user_id”, “display_name” as unrelated.
    unrelated = {"user_id": unrelated_id, "display_name": "Unrelated synthetic account"}
    # Save fake seed connection using unrelated set to unrelated as fake.
    fake = _FakeSeedConnection(unrelated=unrelated)
    # Save settings as settings.
    settings = _settings()

    # Save prepare demo accounts using “p3_dev” on seed as first.
    first = seed.prepare_demo_accounts(
        # Give this call settings for settings.
        "p3_dev", settings=settings, connection_factory=lambda: fake
    )
    # Fail this check unless first equals a record with “created”, “renamed”, “preserved”.
    assert first == {"created": 3, "renamed": 0, "preserved": 0}
    # Fail this check unless the unique items in users from fake equals “identity_subject” in row for each row in accounts.
    assert set(fake.users) == {row["identity_subject"] for row in _accounts}
    # Save name paired with “password_hash” in row for each name and row in items on users from fake as initial hashes.
    initial_hashes = {name: row["password_hash"] for name, row in fake.users.items()}
    # Fail this check unless “roles” in “administrator.demo” in users from fake equals “administrator”.
    assert fake.users["administrator.demo"]["roles"] == ["administrator"]
    # Fail this check unless “roles” in “employee.demo” in users from fake equals “employee”.
    assert fake.users["employee.demo"]["roles"] == ["employee"]
    # Fail this check unless “roles” in “support.demo” in users from fake equals “support”.
    assert fake.users["support.demo"]["roles"] == ["support"]
    # Fail this check unless unrelated from fake equals unrelated.
    assert fake.unrelated == unrelated
    # Save the length of mutations from fake as mutation count.
    mutation_count = len(fake.mutations)

    # Save prepare demo accounts using “p3_dev” on seed as second.
    second = seed.prepare_demo_accounts(
        # Give this call settings for settings.
        "p3_dev", settings=settings, connection_factory=lambda: fake
    )

    # Fail this check unless second equals a record with “created”, “renamed”, “preserved”.
    assert second == {"created": 0, "renamed": 0, "preserved": 3}
    # Fail this check unless the length of mutations from fake equals mutation count.
    assert len(fake.mutations) == mutation_count
    # Fail this check unless name paired with “password_hash” in row for each name and row in items on users from fake equals initial hashes.
    assert {name: row["password_hash"] for name, row in fake.users.items()} == initial_hashes
    # Repeat these steps for each account in accounts.
    for account in _accounts:
        # Save “identity_subject” in account in users from fake as row.
        row = fake.users[account["identity_subject"]]
        # Fail this check unless verify using “password” in account, “password_hash” in row on hasher.
        assert _hasher.verify(account["password"], row["password_hash"])


# Check that seed refuses existing password mismatch without changing any account.
def test_seed_refuses_existing_password_mismatch_without_changing_any_account():
    # Save item at position 0 in accounts (counting from zero) as account.
    account = _accounts[0]
    # Save fake seed connection using users set to a record with “identity_subject” in account as fake.
    fake = _FakeSeedConnection(
        # Give this call a record with “identity_subject” in account for users.
        users={
            # Put existing row using account, “different-old-synthetic-password”, a random unique ID in the “identity_subject” in account field.
            account["identity_subject"]: _existing_row(
                # Use account in the operation started above.
                account, "different-old-synthetic-password", uuid4()
            )
        }
    )
    # Save “password_hash” in “identity_subject” in account in users from fake as stored hash.
    stored_hash = fake.users[account["identity_subject"]]["password_hash"]

    # Open or temporarily use raises using runtime error on pytest for the indented steps, then clean up on exit.
    with pytest.raises(RuntimeError, match="refusing to change its password"):
        # Run prepare demo accounts.
        seed.prepare_demo_accounts(
            # Give this call settings for settings.
            "p3_dev", settings=_settings(), connection_factory=lambda: fake
        )

    # Fail this check unless mutations from fake equals an empty list.
    assert fake.mutations == []
    # Fail this check unless “password_hash” in “identity_subject” in account in users from fake equals stored hash.
    assert fake.users[account["identity_subject"]]["password_hash"] == stored_hash


# Check that seed renames only known legacy demo accounts and never changes their passwords.
def test_seed_renames_only_known_legacy_demo_accounts_and_never_changes_their_passwords():
    # Save fake seed connection as fake.
    fake = _FakeSeedConnection()
    # Repeat these steps for each account in accounts.
    for account in _accounts:
        # Save existing row using account, “password” in account, “role” in account in role IDs from fake as row.
        row = _existing_row(account, account["password"], fake.role_ids[account["role"]])
        # Save “identity_subject” in account in a record with “administrator.demo”, “employee.demo”, “support.demo” as “display_name” in row.
        row["display_name"] = {
            # Put “CEO Demo” in the “administrator.demo” field.
            "administrator.demo": "CEO Demo",
            # Put “Employee Demo” in the “employee.demo” field.
            "employee.demo": "Employee Demo",
            # Put “Support Demo” in the “support.demo” field.
            "support.demo": "Support Demo",
        # Use “identity_subject” in account in the operation started above.
        }[account["identity_subject"]]
        # Save row as “identity_subject” in account in users from fake.
        fake.users[account["identity_subject"]] = row
    # Save name paired with “password_hash” in row for each name and row in items on users from fake as initial hashes.
    initial_hashes = {name: row["password_hash"] for name, row in fake.users.items()}

    # Save prepare demo accounts using “p3_dev” on seed as result.
    result = seed.prepare_demo_accounts(
        # Give this call settings for settings.
        "p3_dev", settings=_settings(), connection_factory=lambda: fake
    )

    # Fail this check unless result equals a record with “created”, “renamed”, “preserved”.
    assert result == {"created": 0, "renamed": 3, "preserved": 0}
    # Fail this check unless name paired with “display_name” in row for each name and row in items on users from fake equals a record with “administrator.demo”, “employee.demo”, “support.demo”.
    assert {name: row["display_name"] for name, row in fake.users.items()} == {
        # Put “Bob” in the “administrator.demo” field.
        "administrator.demo": "Bob",
        # Put “John” in the “employee.demo” field.
        "employee.demo": "John",
        # Put “Michael” in the “support.demo” field.
        "support.demo": "Michael",
    }
    # Fail this check unless name paired with “password_hash” in row for each name and row in items on users from fake equals initial hashes.
    assert {name: row["password_hash"] for name, row in fake.users.items()} == initial_hashes
    # Fail this check unless whether every item meets the check in action equals “update_display_name” for each action and the unused value in mutations from fake.
    assert all(action == "update_display_name" for action, _ in fake.mutations)


# Check that local credential override must match tracked public values.
def test_local_credential_override_must_match_tracked_public_values(monkeypatch, tmp_path):
    # Save deepcopy using manifest as altered.
    altered = deepcopy(_manifest)
    # Save “different-but-long-enough-demo-password” as “password” in item at position 0 in “accounts” in altered (counting from zero).
    altered["accounts"][0]["password"] = "different-but-long-enough-demo-password"
    # Save tmp path divided by “p3-demo-credentials.local.json” as local file.
    local_file = tmp_path / "p3-demo-credentials.local.json"
    # Run write text using dumps using altered on JSON.
    local_file.write_text(json.dumps(altered), encoding="utf-8")
    # Run setattr using seed.
    monkeypatch.setattr(seed, "LOCAL_CREDENTIALS_PATH", local_file)

    # Open or temporarily use raises using runtime error on pytest for the indented steps, then clean up on exit.
    with pytest.raises(RuntimeError, match="differ from the shared public"):
        # Load demo credentials.
        seed._load_demo_credentials()


# Apply parametrize using a group of 4 items, a group of 4 items and a group of 4 items and a group of 4 items on mark from pytest to test shared demo credentials authenticate with expected roles and permissions.
@pytest.mark.parametrize(
    # Use a group of 4 items in the operation started above.
    ("identity", "expected_role", "required_permissions", "forbidden_permissions"),
    # Use a group of 4 items and a group of 4 items and a group of 4 items in the operation started above.
    [
        # Use a group of 4 items in the operation started above.
        (
            # Use “administrator.demo” in the operation started above.
            "administrator.demo",
            # Use “administrator” in the operation started above.
            "administrator",
            # Use “ticket.read.all” and “demo_accounts.read” and “demo_accounts.create” in the operation started above.
            {"ticket.read.all", "demo_accounts.read", "demo_accounts.create"},
            # Use “ticket.create.own” and “ticket.comment.own” in the operation started above.
            {"ticket.create.own", "ticket.comment.own"},
        ),
        # Use a group of 4 items in the operation started above.
        (
            # Use “employee.demo” in the operation started above.
            "employee.demo",
            # Use “employee” in the operation started above.
            "employee",
            # Use “ticket.create.own” and “ticket.read.own” and “ticket.comment.own” in the operation started above.
            {"ticket.create.own", "ticket.read.own", "ticket.comment.own"},
            # Use “ticket.read.all” and “demo_accounts.read” in the operation started above.
            {"ticket.read.all", "demo_accounts.read"},
        ),
        # Use a group of 4 items in the operation started above.
        (
            # Use “support.demo” in the operation started above.
            "support.demo",
            # Use “support” in the operation started above.
            "support",
            # Use “ticket.read.assigned” and “ticket.comment.assigned” and “document.read.role” in the operation started above.
            {"ticket.read.assigned", "ticket.comment.assigned", "document.read.role"},
            # Use “ticket.create.own” and “demo_accounts.create” in the operation started above.
            {"ticket.create.own", "demo_accounts.create"},
        ),
    ],
)
# Check that shared demo credentials authenticate with expected roles and permissions.
def test_shared_demo_credentials_authenticate_with_expected_roles_and_permissions(
    # Accept client.
    client, db, identity, expected_role, required_permissions, forbidden_permissions
):
    # Save next using row for each row in accounts where “identity_subject” in row equals identity as account.
    account = next(row for row in _accounts if row["identity_subject"] == identity)
    # Save one result row from the result of running “SELECT 1 FROM users WHERE identity_subject = %s” with identity as existing.
    existing = db["connection"].execute(
        # Use “SELECT 1 FROM users WHERE identity_subject = %s” in the operation started above.
        "SELECT 1 FROM users WHERE identity_subject = %s", (identity,)
    ).fetchone()
    # Fail this check unless existing is no value.
    assert existing is None, "The test seeder must not share fixed identities with existing p3_test rows."
    # Save one result row from the result of running “SELECT role_id FROM roles WHERE role_key = %s” with expected role as role.
    role = db["connection"].execute(
        # Use “SELECT role_id FROM roles WHERE role_key = %s” in the operation started above.
        "SELECT role_id FROM roles WHERE role_key = %s", (expected_role,)
    ).fetchone()
    # Save a random unique ID as user ID.
    user_id = uuid4()
    # Run a database insert involving users.
    db["connection"].execute(
        # Add a row to the users table. The driver receives the values for the placeholders separately from
        # the query text.
        """INSERT INTO users (
               user_id, identity_subject, display_name, email, password_hash,
               is_active, is_synthetic
           ) VALUES (%s, %s, %s, %s, %s, TRUE, TRUE)""",
        # Use a group of 5 items in the operation started above.
        (
            # Use user ID in the operation started above.
            user_id,
            # Use identity in the operation started above.
            identity,
            # Use “display_name” in account in the operation started above.
            account["display_name"],
            # Use text combining “@example.test” with identity in the operation started above.
            f"{identity}@example.test",
            # Use hash using “password” in account on hasher in the operation started above.
            _hasher.hash(account["password"]),
        ),
    )
    # Run “INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)”.
    db["connection"].execute(
        # Add a row to the user_roles table. The driver receives the values for the placeholders separately
        # from the query text.
        "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
        # Use user ID and “role_id” in role in the operation started above.
        (user_id, role["role_id"]),
    )
    # Append user ID to “created_users” in db.
    db["created_users"].append(user_id)

    # Save login using client, a record with “identity_subject”, “password” as authenticated.
    authenticated = login(client, {"identity_subject": identity, "password": account["password"]})
    # Fail this check unless “roles” in “user” in authenticated equals expected role.
    assert authenticated["user"]["roles"] == [expected_role]
    # Save the unique items in “permissions” in “user” in authenticated as permissions.
    permissions = set(authenticated["user"]["permissions"])
    # Fail this check unless required permissions is at most permissions.
    assert required_permissions <= permissions
    # Fail this check unless isdisjoint using permissions on forbidden permissions.
    assert forbidden_permissions.isdisjoint(permissions)


# Check that public demo credential document matches tracked manifest.
def test_public_demo_credential_document_matches_tracked_manifest():
    # Save read text using encoding set to “utf-8” on root divided by “docs/demo-accounts.md” as documentation.
    documentation = (ROOT / "docs/demo-accounts.md").read_text(encoding="utf-8")
    # Repeat these steps for each account in accounts.
    for account in _accounts:
        # Fail this check unless “identity_subject” in account appears in documentation.
        assert account["identity_subject"] in documentation
        # Fail this check unless “password” in account appears in documentation.
        assert account["password"] in documentation
        # Fail this check unless “role” in account appears in documentation.
        assert account["role"] in documentation
