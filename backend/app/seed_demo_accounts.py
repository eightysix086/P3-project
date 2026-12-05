"""Create the three synthetic local demo accounts from public fixed credentials.

The command requires an explicit ``--target p3_dev`` and refuses remote hosts,
any other database, unexpected PostgreSQL ports, and privileged DB roles. The
``--compose`` option selects only the separately published loopback Docker
port. It never creates accounts in p3_test and never changes an existing password.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any, Mapping
from uuid import uuid4

import psycopg
from pwdlib import PasswordHash

from app.database import connect_local_database
from app.policy import ALLOWED_ROLE_KEYS


ROOT = Path(__file__).resolve().parents[2]
PUBLIC_CREDENTIALS_PATH = ROOT / "demo-accounts.public.json"
LOCAL_CREDENTIALS_PATH = ROOT / "p3-demo-credentials.local.json"
TARGET_DATABASE = "p3_dev"
TARGET_PORT = 5433
COMPOSE_TARGET_PORT = 55432
ALLOWED_DATABASE_HOSTS = {"127.0.0.1", "localhost", "::1"}
DATABASE_ENV_KEYS = {
    "POSTGRES_DB",
    "POSTGRES_USER",
    "POSTGRES_PASSWORD",
    "DATABASE_HOST",
    "DATABASE_PORT",
}

DEMO_ACCOUNTS = (
    {
        "identity_subject": "administrator.demo",
        "display_name": "Bob",
        "previous_display_names": ("CEO Demo", "Administrator Demo"),
        "email": "administrator.demo@example.test",
        "role": "administrator",
    },
    {
        "identity_subject": "employee.demo",
        "display_name": "John",
        "previous_display_names": ("Employee Demo",),
        "email": "employee.demo@example.test",
        "role": "employee",
    },
    {
        "identity_subject": "support.demo",
        "display_name": "Michael",
        "previous_display_names": ("Support Demo",),
        "email": "support.demo@example.test",
        "role": "support",
    },
)

LEGACY_APPROVER_IDENTITY = "approver.demo"
password_hasher = PasswordHash.recommended()


def _read_credential_file(path: Path, *, allow_legacy_approver: bool) -> dict[str, dict[str, str]]:
    """Internal helper for the read credential file step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError("A demo credential file is missing or invalid.") from error

    expected_roles = {
        account["identity_subject"]: account["role"] for account in DEMO_ACCOUNTS
    }
    if allow_legacy_approver:
        expected_roles[LEGACY_APPROVER_IDENTITY] = "human_approver"
    rows = payload.get("accounts") if isinstance(payload, dict) else None
    if not isinstance(payload, dict) or payload.get("version") != 1 or not isinstance(rows, list):
        raise RuntimeError("A demo credential file has an unsupported format.")

    credentials: dict[str, dict[str, str]] = {}
    for row in rows:
        if not isinstance(row, dict):
            raise RuntimeError("A demo credential file has an invalid account entry.")
        identity = row.get("identity_subject")
        password = row.get("password")
        role = row.get("role")
        if (
            not isinstance(identity, str)
            or identity not in expected_roles
            or identity in credentials
            or role != expected_roles[identity]
            or not isinstance(password, str)
            or len(password) < 12
        ):
            raise RuntimeError("A demo credential file does not match the approved accounts.")
        credentials[identity] = {"role": role, "password": password}

    required = set(expected_roles) - ({LEGACY_APPROVER_IDENTITY} if allow_legacy_approver else set())
    if not required.issubset(credentials):
        raise RuntimeError("A demo credential file is missing a required account.")
    return credentials


def _load_demo_credentials() -> dict[str, str]:
    """Prefer a valid local file, but require it to match the tracked shared set."""
    shared = _read_credential_file(PUBLIC_CREDENTIALS_PATH, allow_legacy_approver=False)
    selected = shared
    if LOCAL_CREDENTIALS_PATH.exists():
        local = _read_credential_file(LOCAL_CREDENTIALS_PATH, allow_legacy_approver=True)
        for account in DEMO_ACCOUNTS:
            identity = account["identity_subject"]
            if (
                identity not in local
                or local[identity]["role"] != shared[identity]["role"]
                or local[identity]["password"] != shared[identity]["password"]
            ):
                raise RuntimeError(
                    "The local demo credentials differ from the shared public demo credentials; "
                    "no account changes were made."
                )
        selected = local
    return {
        identity: selected[identity]["password"]
        for identity in (account["identity_subject"] for account in DEMO_ACCOUNTS)
    }


def _validate_target_settings(
    target: str, settings: Mapping[str, str], *, compose: bool = False
) -> None:
    """Internal helper for the validate target settings step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    if target != TARGET_DATABASE:
        raise RuntimeError("Demo seeding requires an explicit --target p3_dev.")
    if settings.get("POSTGRES_DB") != TARGET_DATABASE:
        raise RuntimeError("Configured database must be exactly p3_dev; no connection was made.")
    if settings.get("DATABASE_HOST") not in ALLOWED_DATABASE_HOSTS:
        raise RuntimeError("Demo seeding is limited to loopback PostgreSQL hosts.")
    try:
        port = int(settings.get("DATABASE_PORT", ""))
    except ValueError as error:
        expected_port = COMPOSE_TARGET_PORT if compose else TARGET_PORT
        raise RuntimeError(
            f"DATABASE_PORT must be the selected local demo PostgreSQL port {expected_port}."
        ) from error
    expected_port = COMPOSE_TARGET_PORT if compose else TARGET_PORT
    if port != expected_port:
        raise RuntimeError(
            f"Demo seeding is restricted to PostgreSQL port {expected_port} "
            "for the selected local setup."
        )
    if not settings.get("POSTGRES_USER") or not settings.get("POSTGRES_PASSWORD"):
        raise RuntimeError("Local PostgreSQL application-role credentials are required.")


def _load_env_file(path: Path) -> dict[str, str]:
    """Read only the five database fields needed by this local seed command."""
    if not path.is_file():
        raise RuntimeError("The specified local .env file does not exist.")
    values: dict[str, str] = {}
    for line_number, raw_line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        key, separator, value = line.partition("=")
        key = key.strip()
        if not separator:
            raise RuntimeError(f"Invalid local .env syntax on line {line_number}.")
        if key not in DATABASE_ENV_KEYS:
            continue
        if key in values:
            raise RuntimeError(f"Duplicate database setting {key} in local .env.")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
            value = value[1:-1]
        values[key] = value
    return values


def _validate_connection_identity(connection: Any, target: str) -> None:
    # Use the server-side database here so authorization and response data follow the persisted state.
    """Internal helper for the validate connection identity step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    row = connection.execute(
        """SELECT current_database() AS database_name, current_user AS role_name,
                  role.rolsuper AS is_superuser,
                  role.rolcreatedb AS can_create_database,
                  role.rolcreaterole AS can_create_roles
           FROM pg_roles AS role WHERE role.rolname = current_user"""
    ).fetchone()
    if not row or row["database_name"] != target:
        raise RuntimeError("Connected database identity does not match explicit target p3_dev.")
    if row["is_superuser"] or row["can_create_database"] or row["can_create_roles"]:
        raise RuntimeError("Demo seeding refuses privileged PostgreSQL roles.")


def _existing_demo_users(connection: Any) -> dict[str, dict[str, Any]]:
    """Internal helper for the existing demo users step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    identities = [account["identity_subject"] for account in DEMO_ACCOUNTS]
    # Use the server-side database here so authorization and response data follow the persisted state.
    rows = connection.execute(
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
        (identities,),
    ).fetchall()
    return {row["identity_subject"]: row for row in rows}


def _validate_existing_account(
    row: Mapping[str, Any], account: Mapping[str, Any], password: str
) -> None:
    """Internal helper for the validate existing account step. It centralizes the transformation or guard used by the public workflow so callers share the same validation, authorization, and data-flow behavior."""
    expected_roles = [account["role"]]
    allowed_names = {account["display_name"], *account["previous_display_names"]}
    try:
        password_matches = password_hasher.verify(password, row["password_hash"])
    except Exception:
        password_matches = False
    if (
        row["display_name"] not in allowed_names
        or row["email"] != account["email"]
        or not row["is_active"]
        or not row["is_synthetic"]
        or row["roles"] != expected_roles
        or account["role"] not in ALLOWED_ROLE_KEYS
        or not password_matches
    ):
        raise RuntimeError(
            f"Existing demo identity {account['identity_subject']!r} differs from the approved "
            "demo account definition; refusing to change its password, role, or active state."
        )


def prepare_demo_accounts(
    target: str,
    *,
    settings: Mapping[str, str] | None = None,
    connection_factory=None,
    compose: bool = False,
) -> dict[str, int]:
    """Create missing approved demo accounts and leave matching rows untouched."""
    settings = settings if settings is not None else os.environ
    _validate_target_settings(target, settings, compose=compose)
    credentials = _load_demo_credentials()
    connection_factory = connection_factory or connect_local_database

    with connection_factory() as connection:
        _validate_connection_identity(connection, target)
        expected_roles = [account["role"] for account in DEMO_ACCOUNTS]
        # Use the server-side database here so authorization and response data follow the persisted state.
        role_rows = connection.execute(
            "SELECT role_key, role_id FROM roles WHERE is_active AND role_key = ANY(%s)",
            (expected_roles,),
        ).fetchall()
        role_ids = {row["role_key"]: row["role_id"] for row in role_rows}
        if set(role_ids) != set(expected_roles):
            raise RuntimeError(
                "The migrated local schema does not contain every required active demo role."
            )

        existing = _existing_demo_users(connection)
        # Validate every existing account before making any changes.
        for account in DEMO_ACCOUNTS:
            row = existing.get(account["identity_subject"])
            if row:
                _validate_existing_account(
                    row, account, credentials[account["identity_subject"]]
                )

        created = 0
        renamed = 0
        for account in DEMO_ACCOUNTS:
            identity = account["identity_subject"]
            row = existing.get(identity)
            if row:
                if row["display_name"] != account["display_name"]:
                    connection.execute(
                        "UPDATE users SET display_name = %s WHERE user_id = %s",
                        (account["display_name"], row["user_id"]),
                    )
                    renamed += 1
                continue

            user_id = uuid4()
            connection.execute(
                """INSERT INTO users (
                       user_id, identity_subject, display_name, email, password_hash,
                       is_active, is_synthetic
                   ) VALUES (%s, %s, %s, %s, %s, TRUE, TRUE)""",
                (
                    user_id,
                    identity,
                    account["display_name"],
                    account["email"],
                    password_hasher.hash(credentials[identity]),
                ),
            )
            connection.execute(
                "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
                (user_id, role_ids[account["role"]]),
            )
            created += 1
    return {"created": created, "renamed": renamed, "preserved": len(DEMO_ACCOUNTS) - created - renamed}


def main(argv: list[str] | None = None) -> int:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--target",
        required=True,
        choices=(TARGET_DATABASE,),
        help="Explicitly confirm the local demo database target.",
    )
    parser.add_argument(
        "--env-file",
        type=Path,
        help="Optional local .env path; only database fields are loaded.",
    )
    parser.add_argument(
        "--compose",
        action="store_true",
        help="Select the isolated Compose database on loopback port 55432.",
    )
    args = parser.parse_args(argv)
    try:
        settings = _load_env_file(args.env_file) if args.env_file else dict(os.environ)
        for key in DATABASE_ENV_KEYS:
            if key in settings:
                os.environ[key] = settings[key]
        result = prepare_demo_accounts(
            args.target, settings=settings, compose=args.compose
        )
    except (OSError, RuntimeError, ValueError, psycopg.Error) as error:
        print(f"Demo account setup refused or failed: {error}", file=sys.stderr)
        return 1

    print(
        "Local synthetic demo accounts ready: "
        f"{result['created']} created, {result['renamed']} display names updated, "
        f"{result['preserved']} already matched. Passwords were not printed."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
