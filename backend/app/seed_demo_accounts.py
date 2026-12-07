# The demo needs different accounts to show how the same portal behaves with different roles. This script
# prepares synthetic records and deals with local credentials separately from the public descriptions used
# to identify the demo accounts.

"""Create the three synthetic local demo accounts from public fixed credentials.

The command requires an explicit ``--target p3_dev`` and refuses remote hosts,
any other database, unexpected PostgreSQL ports, and privileged DB roles. The
``--compose`` option selects only the separately published loopback Docker
port. It never creates accounts in p3_test and never changes an existing password.
"""

# Bring in annotations for allowing type descriptions to be resolved later.
from __future__ import annotations

# Bring in argparse for reading command-line options.
import argparse
# Bring in JSON for reading and writing JSON data.
import json
# Bring in os for reading operating-system settings.
import os
# Bring in path for handling file and folder paths.
from pathlib import Path
# Make sys available in this file.
import sys
# Bring in any, mapping for describing what kind of values the code expects.
from typing import Any, Mapping
# Bring in a random unique ID for working with unique IDs.
from uuid import uuid4

# Bring in psycopg for communicating with PostgreSQL.
import psycopg
# Make password hash available in this file.
from pwdlib import PasswordHash

# Use connect local database from the project’s database file.
from app.database import connect_local_database
# Use allowed role keys from the project’s policy file.
from app.policy import ALLOWED_ROLE_KEYS


# Save item at position 2 in parents from resolve on a filesystem path using file (counting from zero) as root.
ROOT = Path(__file__).resolve().parents[2]
# Save root divided by “demo-accounts.public.json” as public credentials path.
PUBLIC_CREDENTIALS_PATH = ROOT / "demo-accounts.public.json"
# Save root divided by “p3-demo-credentials.local.json” as local credentials path.
LOCAL_CREDENTIALS_PATH = ROOT / "p3-demo-credentials.local.json"
# Save “p3_dev” as target database.
TARGET_DATABASE = "p3_dev"
# Save 5433 as target port.
TARGET_PORT = 5433
# Save 55432 as compose target port.
COMPOSE_TARGET_PORT = 55432
# Save “127.0.0.1” and “localhost” and “::1” as allowed database hosts.
ALLOWED_DATABASE_HOSTS = {"127.0.0.1", "localhost", "::1"}
# Save a set of 5 items as database env keys.
DATABASE_ENV_KEYS = {
    # Use “POSTGRES_DB” in the operation started above.
    "POSTGRES_DB",
    # Use “POSTGRES_USER” in the operation started above.
    "POSTGRES_USER",
    # Use “POSTGRES_PASSWORD” in the operation started above.
    "POSTGRES_PASSWORD",
    # Use “DATABASE_HOST” in the operation started above.
    "DATABASE_HOST",
    # Use “DATABASE_PORT” in the operation started above.
    "DATABASE_PORT",
}

# Save a record with “identity_subject”, “display_name”, “previous_display_names”, “email” and more fields and a record with “identity_subject”, “display_name”, “previous_display_names”, “email” and more fields and a record with “identity_subject”, “display_name”, “previous_display_names”, “email” and more fields as demo accounts.
DEMO_ACCOUNTS = (
    # Use a record with “identity_subject”, “display_name”, “previous_display_names”, “email” and more fields in the operation started above.
    {
        # Put “administrator.demo” in the “identity_subject” field.
        "identity_subject": "administrator.demo",
        # Put “Bob” in the “display_name” field.
        "display_name": "Bob",
        # Put “CEO Demo” and “Administrator Demo” in the “previous_display_names” field.
        "previous_display_names": ("CEO Demo", "Administrator Demo"),
        # Put “administrator.demo@example.test” in the “email” field.
        "email": "administrator.demo@example.test",
        # Put “administrator” in the “role” field.
        "role": "administrator",
    },
    # Use a record with “identity_subject”, “display_name”, “previous_display_names”, “email” and more fields in the operation started above.
    {
        # Put “employee.demo” in the “identity_subject” field.
        "identity_subject": "employee.demo",
        # Put “John” in the “display_name” field.
        "display_name": "John",
        # Put “Employee Demo” in the “previous_display_names” field.
        "previous_display_names": ("Employee Demo",),
        # Put “employee.demo@example.test” in the “email” field.
        "email": "employee.demo@example.test",
        # Put “employee” in the “role” field.
        "role": "employee",
    },
    # Use a record with “identity_subject”, “display_name”, “previous_display_names”, “email” and more fields in the operation started above.
    {
        # Put “support.demo” in the “identity_subject” field.
        "identity_subject": "support.demo",
        # Put “Michael” in the “display_name” field.
        "display_name": "Michael",
        # Put “Support Demo” in the “previous_display_names” field.
        "previous_display_names": ("Support Demo",),
        # Put “support.demo@example.test” in the “email” field.
        "email": "support.demo@example.test",
        # Put “support” in the “role” field.
        "role": "support",
    },
)

# Name the permission the server checks for legacy approver identity.
LEGACY_APPROVER_IDENTITY = "approver.demo"
# Save recommended on password hash as password hasher.
password_hasher = PasswordHash.recommended()


# Internal helper for the read credential file step.
def _read_credential_file(path: Path, *, allow_legacy_approver: bool) -> dict[str, dict[str, str]]:
    """Internal helper for the read credential file step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save loads using read text using encoding set to “utf-8” on path on JSON as payload.
        payload = json.loads(path.read_text(encoding="utf-8"))
    # Use this recovery path if os error and value error and JSON decode error from JSON occurs.
    except (OSError, ValueError, json.JSONDecodeError) as error:
        # Stop this path by raising runtime error using “A demo credential file is missing or invalid.”.
        raise RuntimeError("A demo credential file is missing or invalid.") from error

    # Save “identity_subject” in account paired with “role” in account for each account in demo accounts as expected roles.
    expected_roles = {
        # Use “identity_subject” in account in the operation started above.
        account["identity_subject"]: account["role"] for account in DEMO_ACCOUNTS
    }
    # Continue here if allow legacy approver.
    if allow_legacy_approver:
        # Save “human_approver” as legacy approver identity in expected roles.
        expected_roles[LEGACY_APPROVER_IDENTITY] = "human_approver"
    # Save “accounts” from payload if present when isinstance using payload, dict, otherwise no value as rows.
    rows = payload.get("accounts") if isinstance(payload, dict) else None
    # Continue here if the opposite of isinstance using payload, dict or “version” from payload if present differs from 1 or the opposite of isinstance using rows, list.
    if not isinstance(payload, dict) or payload.get("version") != 1 or not isinstance(rows, list):
        # Stop this path by raising runtime error using “A demo credential file has an unsupported format.”.
        raise RuntimeError("A demo credential file has an unsupported format.")

    # Start a lookup table named credentials.
    credentials: dict[str, dict[str, str]] = {}
    # Repeat these steps for each row in rows.
    for row in rows:
        # Continue here if the check for isinstance using row, dict fails.
        if not isinstance(row, dict):
            # Stop this path by raising runtime error using “A demo credential file has an invalid account entry.”.
            raise RuntimeError("A demo credential file has an invalid account entry.")
        # Save “identity_subject” from row if present as identity.
        identity = row.get("identity_subject")
        # Save “password” from row if present as password.
        password = row.get("password")
        # Save “role” from row if present as role.
        role = row.get("role")
        # Continue here if the opposite of isinstance using identity, str or identity is missing from expected roles or identity appears in credentials or role differs from identity in expected roles or the opposite of isinstance using password, str or the length of password is less than 12.
        if (
            # Use the opposite of isinstance using identity, str or identity is missing from expected roles or identity appears in credentials or role differs from identity in expected roles or the opposite of isinstance using password, str or the length of password is less than 12 in the operation started above.
            not isinstance(identity, str)
            # Include this condition in the check above.
            or identity not in expected_roles
            # Include this condition in the check above.
            or identity in credentials
            # Include this condition in the check above.
            or role != expected_roles[identity]
            # Include this condition in the check above.
            or not isinstance(password, str)
            # Include this condition in the check above.
            or len(password) < 12
        ):
            # Stop this path by raising runtime error using “A demo credential file does not match the approved accounts.”.
            raise RuntimeError("A demo credential file does not match the approved accounts.")
        # Save a record with “role”, “password” as identity in credentials.
        credentials[identity] = {"role": role, "password": password}

    # Save the unique items in expected roles minus legacy approver identity when allow legacy approver, otherwise set as required.
    required = set(expected_roles) - ({LEGACY_APPROVER_IDENTITY} if allow_legacy_approver else set())
    # Continue here if the check for issubset using credentials on required fails.
    if not required.issubset(credentials):
        # Stop this path by raising runtime error using “A demo credential file is missing a required account.”.
        raise RuntimeError("A demo credential file is missing a required account.")
    # Return credentials to the caller.
    return credentials


# Prefer a valid local file, but require it to match the tracked shared set.
def _load_demo_credentials() -> dict[str, str]:
    """Prefer a valid local file, but require it to match the tracked shared set."""
    # Save read credential file using public credentials path as shared.
    shared = _read_credential_file(PUBLIC_CREDENTIALS_PATH, allow_legacy_approver=False)
    # Save shared as selected.
    selected = shared
    # Continue here if exists on local credentials path.
    if LOCAL_CREDENTIALS_PATH.exists():
        # Save read credential file using local credentials path as local.
        local = _read_credential_file(LOCAL_CREDENTIALS_PATH, allow_legacy_approver=True)
        # Repeat these steps for each account in demo accounts.
        for account in DEMO_ACCOUNTS:
            # Save “identity_subject” in account as identity.
            identity = account["identity_subject"]
            # Continue here if identity is missing from local or “role” in identity in local differs from “role” in identity in shared or “password” in identity in local differs from “password” in identity in shared.
            if (
                # Use identity is missing from local or “role” in identity in local differs from “role” in identity in shared or “password” in identity in local differs from “password” in identity in shared in the operation started above.
                identity not in local
                # Include this condition in the check above.
                or local[identity]["role"] != shared[identity]["role"]
                # Include this condition in the check above.
                or local[identity]["password"] != shared[identity]["password"]
            ):
                # Stop this path by raising runtime error using “The local demo credentials differ from the shared public demo creden…”.
                raise RuntimeError(
                    # Use “The local demo credentials differ from the shared public demo creden…” in the operation started above.
                    "The local demo credentials differ from the shared public demo credentials; "
                    "no account changes were made."
                )
        # Save local as selected.
        selected = local
    # Return identity paired with “password” in identity in selected for each identity in “identity_subject” in account for each account in demo accounts to the caller.
    return {
        # Use identity in the operation started above.
        identity: selected[identity]["password"]
        # Use identity in the operation started above.
        for identity in (account["identity_subject"] for account in DEMO_ACCOUNTS)
    }


# Internal helper for the validate target settings step.
def _validate_target_settings(
    # Accept target as str.
    target: str, settings: Mapping[str, str], *, compose: bool = False
# Use no value in the operation started above.
) -> None:
    """Internal helper for the validate target settings step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Continue here if target differs from target database.
    if target != TARGET_DATABASE:
        # Stop this path by raising runtime error using “Demo seeding requires an explicit --target p3_dev.”.
        raise RuntimeError("Demo seeding requires an explicit --target p3_dev.")
    # Continue here if “POSTGRES_DB” from settings if present differs from target database.
    if settings.get("POSTGRES_DB") != TARGET_DATABASE:
        # Stop this path by raising runtime error using “Configured database must be exactly p3_dev; no connection was made.”.
        raise RuntimeError("Configured database must be exactly p3_dev; no connection was made.")
    # Continue here if “DATABASE_HOST” from settings if present is missing from allowed database hosts.
    if settings.get("DATABASE_HOST") not in ALLOWED_DATABASE_HOSTS:
        # Stop this path by raising runtime error using “Demo seeding is limited to loopback PostgreSQL hosts.”.
        raise RuntimeError("Demo seeding is limited to loopback PostgreSQL hosts.")
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save “DATABASE_PORT” from settings, using empty text when it is missing as a whole number as port.
        port = int(settings.get("DATABASE_PORT", ""))
    # Use this recovery path if value error occurs.
    except ValueError as error:
        # Save compose target port when compose, otherwise target port as expected port.
        expected_port = COMPOSE_TARGET_PORT if compose else TARGET_PORT
        # Stop this path by raising runtime error using text combining “DATABASE_PORT must be the selected local demo PostgreSQL port” with expected port.
        raise RuntimeError(
            # Use text combining “DATABASE_PORT must be the selected local demo PostgreSQL port” with expected port in the operation started above.
            f"DATABASE_PORT must be the selected local demo PostgreSQL port {expected_port}."
        # Use error in the operation started above.
        ) from error
    # Save compose target port when compose, otherwise target port as expected port.
    expected_port = COMPOSE_TARGET_PORT if compose else TARGET_PORT
    # Continue here if port differs from expected port.
    if port != expected_port:
        # Stop this path by raising runtime error using text combining “Demo seeding is restricted to PostgreSQL port” with expected port.
        raise RuntimeError(
            # Use text combining “Demo seeding is restricted to PostgreSQL port” with expected port in the operation started above.
            f"Demo seeding is restricted to PostgreSQL port {expected_port} "
            "for the selected local setup."
        )
    # Continue here if the opposite of “POSTGRES_USER” from settings if present or the opposite of “POSTGRES_PASSWORD” from settings if present.
    if not settings.get("POSTGRES_USER") or not settings.get("POSTGRES_PASSWORD"):
        # Stop this path by raising runtime error using “Local PostgreSQL application-role credentials are required.”.
        raise RuntimeError("Local PostgreSQL application-role credentials are required.")


# Read only the five database fields needed by this local seed command.
def _load_env_file(path: Path) -> dict[str, str]:
    """Read only the five database fields needed by this local seed command."""
    # Continue here if the check for is file on path fails.
    if not path.is_file():
        # Stop this path by raising runtime error using “The specified local .env file does not exist.”.
        raise RuntimeError("The specified local .env file does not exist.")
    # Start a lookup table named values.
    values: dict[str, str] = {}
    # Repeat these steps for each line number and raw line in enumerate using the individual lines of read text using encoding set to “utf-8” on path, 1.
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        # Save raw line with surrounding spaces removed as line.
        line = raw_line.strip()
        # Continue here if the opposite of line or startswith using “#” on line.
        if not line or line.startswith("#"):
            # Skip the rest of these steps and go to the next item.
            continue
        # Save partition using “=” on line as key and separator and value.
        key, separator, value = line.partition("=")
        # Save key with surrounding spaces removed as key.
        key = key.strip()
        # Continue here if the check for separator fails.
        if not separator:
            # Stop this path by raising runtime error using text combining “Invalid local .env syntax on line” with line number.
            raise RuntimeError(f"Invalid local .env syntax on line {line_number}.")
        # Continue here if key is missing from database env keys.
        if key not in DATABASE_ENV_KEYS:
            # Skip the rest of these steps and go to the next item.
            continue
        # Continue here if key appears in values.
        if key in values:
            # Stop this path by raising runtime error using text combining “Duplicate database setting” with key.
            raise RuntimeError(f"Duplicate database setting {key} in local .env.")
        # Save value with surrounding spaces removed as value.
        value = value.strip()
        # Continue here if the length of value is at least 2 and item at position 0 in value (counting from zero) equals negative 1 in value and item at position 0 in value (counting from zero) appears in “'” and “"”.
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            # Save the part of value from 1 up to negative 1 as value.
            value = value[1:-1]
        # Save value as key in values.
        values[key] = value
    # Return values to the caller.
    return values


# Internal helper for the validate connection identity step.
def _validate_connection_identity(connection: Any, target: str) -> None:
    """Internal helper for the validate connection identity step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save one result row from the result of running a database read involving pg roles as row.
    row = connection.execute(
        # Read matching data from the pg_roles table. The WHERE conditions decide which rows qualify.
        """SELECT current_database() AS database_name, current_user AS role_name,
                  role.rolsuper AS is_superuser,
                  role.rolcreatedb AS can_create_database,
                  role.rolcreaterole AS can_create_roles
           FROM pg_roles AS role WHERE role.rolname = current_user"""
    ).fetchone()
    # Continue here if the opposite of row or “database_name” in row differs from target.
    if not row or row["database_name"] != target:
        # Stop this path by raising runtime error using “Connected database identity does not match explicit target p3_dev.”.
        raise RuntimeError("Connected database identity does not match explicit target p3_dev.")
    # Continue here if “is_superuser” in row or “can_create_database” in row or “can_create_roles” in row.
    if row["is_superuser"] or row["can_create_database"] or row["can_create_roles"]:
        # Stop this path by raising runtime error using “Demo seeding refuses privileged PostgreSQL roles.”.
        raise RuntimeError("Demo seeding refuses privileged PostgreSQL roles.")


# Internal helper for the existing demo users step.
def _existing_demo_users(connection: Any) -> dict[str, dict[str, Any]]:
    """Internal helper for the existing demo users step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save “identity_subject” in account for each account in demo accounts as identities.
    identities = [account["identity_subject"] for account in DEMO_ACCOUNTS]
    # Save all result rows from the result of running a database read involving users, user roles, roles with identities as rows.
    rows = connection.execute(
        # Read matching data from the users table. The WHERE conditions decide which rows qualify. The
        # driver receives the values for the placeholders separately from the query text.
        """SELECT u.user_id, u.identity_subject, u.display_name, u.email,
                  u.password_hash, u.is_active, u.is_synthetic,
                  COALESCE(
                      array_agg(r.role_key ORDER BY r.role_key)
                          FILTER (WHERE r.role_key IS NOT NULL),
                      ARRAY[]::text[]
                  ) AS roles
           FROM users AS u
           LEFT JOIN user_roles AS ur ON ur.user_id = u.user_id
           LEFT JOIN roles AS r ON r.role_id = ur.role_id AND r.is_active
           WHERE u.identity_subject = ANY(%s)
           GROUP BY u.user_id""",
        # Use identities in the operation started above.
        (identities,),
    ).fetchall()
    # Return “identity_subject” in row paired with row for each row in rows to the caller.
    return {row["identity_subject"]: row for row in rows}


# Internal helper for the validate existing account step.
def _validate_existing_account(
    # Accept row as str and any in mapping.
    row: Mapping[str, Any], account: Mapping[str, Any], password: str
# Use no value in the operation started above.
) -> None:
    """Internal helper for the validate existing account step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    # Save “role” in account as expected roles.
    expected_roles = [account["role"]]
    # Save “display_name” in account and all items from “previous_display_names” in account as allowed names.
    allowed_names = {account["display_name"], *account["previous_display_names"]}
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save verify using password, “password_hash” in row on password hasher as password matches.
        password_matches = password_hasher.verify(password, row["password_hash"])
    # Use this recovery path if exception occurs.
    except Exception:
        # Treat a verification error like a password mismatch so login cannot succeed if the password
        # library cannot verify the input.
        password_matches = False
    # Continue here if “display_name” in row is missing from allowed names or “email” in row differs from “email” in account or the opposite of “is_active” in row or the opposite of “is_synthetic” in row or “roles” in row differs from expected roles or “role” in account is missing from allowed role keys or the opposite of password matches.
    if (
        # Use “display_name” in row is missing from allowed names or “email” in row differs from “email” in account or the opposite of “is_active” in row or the opposite of “is_synthetic” in row or “roles” in row differs from expected roles or “role” in account is missing from allowed role keys or the opposite of password matches in the operation started above.
        row["display_name"] not in allowed_names
        # Include this condition in the check above.
        or row["email"] != account["email"]
        # Include this condition in the check above.
        or not row["is_active"]
        # Include this condition in the check above.
        or not row["is_synthetic"]
        # Include this condition in the check above.
        or row["roles"] != expected_roles
        # Include this condition in the check above.
        or account["role"] not in ALLOWED_ROLE_KEYS
        # Include this condition in the check above.
        or not password_matches
    ):
        # Stop this path by raising runtime error using text combining “Existing demo identity” with “identity_subject” in account.
        raise RuntimeError(
            # Use text combining “Existing demo identity” with “identity_subject” in account in the operation started above.
            f"Existing demo identity {account['identity_subject']!r} differs from the approved "
            "demo account definition; refusing to change its password, role, or active state."
        )


# Create missing approved demo accounts and leave matching rows untouched.
def prepare_demo_accounts(
    # Accept target as str.
    target: str,
    *,
    # Accept settings as str and str in mapping combined with no value.
    settings: Mapping[str, str] | None = None,
    # Accept connection factory.
    connection_factory=None,
    # Accept compose as bool.
    compose: bool = False,
# Use str and int in dict in the operation started above.
) -> dict[str, int]:
    """Create missing approved demo accounts and leave matching rows untouched."""
    # Save settings when settings is different from no value, otherwise environ from os as settings.
    settings = settings if settings is not None else os.environ
    # Validate target settings using target.
    _validate_target_settings(target, settings, compose=compose)
    # Save load demo credentials as credentials.
    credentials = _load_demo_credentials()
    # Save connection factory or connect local database as connection factory.
    connection_factory = connection_factory or connect_local_database

    # Open or temporarily use connection factory as connection for the indented steps, then clean up on exit.
    with connection_factory() as connection:
        # Validate connection identity using connection.
        _validate_connection_identity(connection, target)
        # Save “role” in account for each account in demo accounts as expected roles.
        expected_roles = [account["role"] for account in DEMO_ACCOUNTS]
        # Save all result rows from the result of running “SELECT role_key, role_id FROM roles WHERE is_active AND role_key = A…” with expected roles as role rows.
        role_rows = connection.execute(
            # Read matching data from the roles table. The WHERE conditions decide which rows qualify. The
            # driver receives the values for the placeholders separately from the query text.
            "SELECT role_key, role_id FROM roles WHERE is_active AND role_key = ANY(%s)",
            # Use expected roles in the operation started above.
            (expected_roles,),
        ).fetchall()
        # Save “role_key” in row paired with “role_id” in row for each row in role rows as role IDs.
        role_ids = {row["role_key"]: row["role_id"] for row in role_rows}
        # Continue here if the unique items in role IDs differs from the unique items in expected roles.
        if set(role_ids) != set(expected_roles):
            # Stop this path by raising runtime error using “The migrated local schema does not contain every required active dem…”.
            raise RuntimeError(
                # Use “The migrated local schema does not contain every required active dem…” in the operation started above.
                "The migrated local schema does not contain every required active demo role."
            )

        # Save existing demo users using connection as existing.
        existing = _existing_demo_users(connection)
        # Repeat these steps for each account in demo accounts.
        for account in DEMO_ACCOUNTS:
            # Save “identity_subject” in account from existing if present as row.
            row = existing.get(account["identity_subject"])
            # Continue here if row.
            if row:
                # Validate existing account.
                _validate_existing_account(
                    # Use row in the operation started above.
                    row, account, credentials[account["identity_subject"]]
                )

        # Save 0 as created.
        created = 0
        # Save 0 as renamed.
        renamed = 0
        # Repeat these steps for each account in demo accounts.
        for account in DEMO_ACCOUNTS:
            # Save “identity_subject” in account as identity.
            identity = account["identity_subject"]
            # Save identity from existing if present as row.
            row = existing.get(identity)
            # Continue here if row.
            if row:
                # Continue here if “display_name” in row differs from “display_name” in account.
                if row["display_name"] != account["display_name"]:
                    # Run “UPDATE users SET display_name = %s WHERE user_id = %s”.
                    connection.execute(
                        # Change the matching records in the users table. The WHERE conditions decide which
                        # rows qualify. The driver receives the values for the placeholders separately from
                        # the query text.
                        "UPDATE users SET display_name = %s WHERE user_id = %s",
                        # Use “display_name” in account and “user_id” in row in the operation started above.
                        (account["display_name"], row["user_id"]),
                    )
                    # Update renamed using its current value plus 1.
                    renamed += 1
                # Skip the rest of these steps and go to the next item.
                continue

            # Save a random unique ID as user ID.
            user_id = uuid4()
            # Run a database insert involving users.
            connection.execute(
                # Add a row to the users table. The driver receives the values for the placeholders
                # separately from the query text.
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
                    # Use “email” in account in the operation started above.
                    account["email"],
                    # Use hash using identity in credentials on password hasher in the operation started above.
                    password_hasher.hash(credentials[identity]),
                ),
            )
            # Run “INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)”.
            connection.execute(
                # Add a row to the user_roles table. The driver receives the values for the placeholders
                # separately from the query text.
                "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
                # Use user ID and “role” in account in role IDs in the operation started above.
                (user_id, role_ids[account["role"]]),
            )
            # Update created using its current value plus 1.
            created += 1
    # Return a record with “created”, “renamed”, “preserved” to the caller.
    return {"created": created, "renamed": renamed, "preserved": len(DEMO_ACCOUNTS) - created - renamed}


# Run this module as a command-line entry point using the local configuration and validation rules below.
def main(argv: list[str] | None = None) -> int:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    # Save argument parser using description set to doc on argparse as parser.
    parser = argparse.ArgumentParser(description=__doc__)
    # Run add argument.
    parser.add_argument(
        # Use “--target” in the operation started above.
        "--target",
        # Give this call yes for required.
        required=True,
        # Give this call target database for choices.
        choices=(TARGET_DATABASE,),
        # Give this call “Explicitly confirm the local demo database target.” for help.
        help="Explicitly confirm the local demo database target.",
    )
    # Run add argument.
    parser.add_argument(
        # Use “--env-file” in the operation started above.
        "--env-file",
        # Give this call path for type.
        type=Path,
        # Give this call “Optional local .env path; only database fields are loaded.” for help.
        help="Optional local .env path; only database fields are loaded.",
    )
    # Run add argument.
    parser.add_argument(
        # Use “--compose” in the operation started above.
        "--compose",
        # Give this call “store_true” for action.
        action="store_true",
        # Give this call “Select the isolated Compose database on loopback port 55432.” for help.
        help="Select the isolated Compose database on loopback port 55432.",
    )
    # Save parse args using argv on parser as args.
    args = parser.parse_args(argv)
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Save load env file using env file from args when env file from args, otherwise a lookup table made from environ from os as settings.
        settings = _load_env_file(args.env_file) if args.env_file else dict(os.environ)
        # Repeat these steps for each key in database env keys.
        for key in DATABASE_ENV_KEYS:
            # Continue here if key appears in settings.
            if key in settings:
                # Save key in settings as key in environ from os.
                os.environ[key] = settings[key]
        # Save prepare demo accounts using target from args as result.
        result = prepare_demo_accounts(
            # Give this call settings for settings.
            args.target, settings=settings, compose=args.compose
        )
    # Use this recovery path if a group of 4 items occurs.
    except (OSError, RuntimeError, ValueError, psycopg.Error) as error:
        # Run print using text combining “Demo account setup refused or failed:” with error.
        print(f"Demo account setup refused or failed: {error}", file=sys.stderr)
        # Return 1 to the caller.
        return 1

    # Run print.
    print(
        # Use text combining “Local synthetic demo accounts ready:” with “created” in result, “renamed” in result, “preserved” in result in the operation started above.
        "Local synthetic demo accounts ready: "
        f"{result['created']} created, {result['renamed']} display names updated, "
        f"{result['preserved']} already matched. Passwords were not printed."
    )
    # Return 0 to the caller.
    return 0


# Continue here if name equals “__main__”.
if __name__ == "__main__":
    # Stop this path by raising system exit using main.
    raise SystemExit(main())
