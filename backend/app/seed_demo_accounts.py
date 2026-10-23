"""Create the local synthetic demo accounts without resetting existing users."""

import json
import os
from pathlib import Path
import secrets
import stat
import sys
from typing import Any
from uuid import uuid4

import psycopg
from pwdlib import PasswordHash

from app.database import connect_local_database
from app.policy import ALLOWED_ROLE_KEYS


DEMO_ACCOUNTS = (
    {
        "identity_subject": "administrator.demo",
        "display_name": "CEO Demo",
        "email": "administrator.demo@example.test",
        "role": "administrator",
    },
    {
        "identity_subject": "support.demo",
        "display_name": "Support Demo",
        "email": "support.demo@example.test",
        "role": "support",
    },
    {
        "identity_subject": "employee.demo",
        "display_name": "Employee Demo",
        "email": "employee.demo@example.test",
        "role": "employee",
    },
)

LEGACY_APPROVER_CREDENTIAL = {
    "identity_subject": "approver.demo",
    "display_name": "Human Approver Demo",
    "role": "human_approver",
}

CREDENTIALS_PATH = (
    Path(__file__).resolve().parents[2] / "p3-demo-credentials.local.json"
)
password_hasher = PasswordHash.recommended()


def _read_credentials() -> dict[str, str] | None:
    try:
        info = CREDENTIALS_PATH.lstat()
    except FileNotFoundError:
        return None

    if not stat.S_ISREG(info.st_mode):
        raise RuntimeError("The local demo credentials path must be a regular file.")
    if info.st_mode & 0o077:
        CREDENTIALS_PATH.chmod(0o600)

    try:
        payload = json.loads(CREDENTIALS_PATH.read_text(encoding="utf-8"))
        records = payload["accounts"]
    except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
        raise RuntimeError(
            "The local demo credentials file is invalid; it was not changed."
        ) from error

    expected = {
        account["identity_subject"]: account["role"] for account in DEMO_ACCOUNTS
    }
    expected[LEGACY_APPROVER_CREDENTIAL["identity_subject"]] = (
        LEGACY_APPROVER_CREDENTIAL["role"]
    )
    if payload.get("version") != 1 or not isinstance(records, list):
        raise RuntimeError(
            "The local demo credentials file does not match the current demo accounts."
        )
    credentials: dict[str, str] = {}
    for record in records:
        if not isinstance(record, dict):
            raise RuntimeError("The local demo credentials file is invalid; it was not changed.")
        identity = record.get("identity_subject")
        password = record.get("password")
        if (
            not isinstance(identity, str)
            or identity not in expected
            or identity in credentials
            or record.get("role") != expected[identity]
            or not isinstance(password, str)
            or len(password) < 12
        ):
            raise RuntimeError(
                "The local demo credentials file does not match the current demo accounts."
            )
        credentials[identity] = password
    return credentials


def _write_credentials(credentials: dict[str, str]) -> None:
    accounts = [
        {
            "identity_subject": account["identity_subject"],
            "display_name": account["display_name"],
            "role": account["role"],
            "password": credentials[account["identity_subject"]],
        }
        for account in DEMO_ACCOUNTS
    ]
    # Keep credentials for an existing Human Approver identity, if present.
    # It is intentionally not created or featured by the three-account demo.
    if LEGACY_APPROVER_CREDENTIAL["identity_subject"] in credentials:
        accounts.append(
            {
                **LEGACY_APPROVER_CREDENTIAL,
                "password": credentials[LEGACY_APPROVER_CREDENTIAL["identity_subject"]],
            }
        )
    payload = {
        "version": 1,
        "accounts": accounts,
    }
    temporary_path = CREDENTIALS_PATH.with_name(
        f".{CREDENTIALS_PATH.name}.{secrets.token_hex(8)}.tmp"
    )
    descriptor = os.open(
        temporary_path,
        os.O_WRONLY | os.O_CREAT | os.O_EXCL,
        0o600,
    )
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as credentials_file:
            json.dump(payload, credentials_file, indent=2)
            credentials_file.write("\n")
            credentials_file.flush()
            os.fsync(credentials_file.fileno())
        os.replace(temporary_path, CREDENTIALS_PATH)
    except OSError:
        temporary_path.unlink(missing_ok=True)
        raise


def _existing_demo_users(connection: Any) -> dict[str, dict[str, Any]]:
    identities = [account["identity_subject"] for account in DEMO_ACCOUNTS]
    rows = connection.execute(
        """
        SELECT u.user_id, u.identity_subject, u.display_name, u.email,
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
        GROUP BY u.user_id
        """,
        (identities,),
    ).fetchall()
    return {row["identity_subject"]: row for row in rows}


def prepare_demo_accounts() -> None:
    if os.environ.get("POSTGRES_DB") != "p3_dev":
        raise RuntimeError("Demo accounts may be prepared only in the local p3_dev database.")

    expected_roles = {account["role"] for account in DEMO_ACCOUNTS}

    with connect_local_database() as connection:
        role_rows = connection.execute(
            "SELECT role_key, role_id FROM roles WHERE is_active AND role_key = ANY(%s)",
            (sorted(expected_roles),),
        ).fetchall()
        role_ids = {row["role_key"]: row["role_id"] for row in role_rows}
        if set(role_ids) != expected_roles:
            raise RuntimeError(
                "The P3 schema and approved role rows must exist before preparing demo accounts."
            )

        existing = _existing_demo_users(connection)
        credentials = _read_credentials()
        if credentials is None:
            if existing:
                raise RuntimeError(
                    "Demo identities already exist but the local credentials file is missing. "
                    "Refusing to reset their passwords."
                )
            credentials = {}
        missing_existing_credentials = set(existing) - set(credentials)
        if missing_existing_credentials:
            raise RuntimeError(
                "A demo account exists without its original local password. "
                "Refusing to reset its password."
            )

        credentials_changed = False
        for account in DEMO_ACCOUNTS:
            identity = account["identity_subject"]
            if identity not in credentials:
                credentials[identity] = secrets.token_urlsafe(24)
                credentials_changed = True
        if credentials_changed:
            _write_credentials(credentials)

        for account in DEMO_ACCOUNTS:
            identity = account["identity_subject"]
            password = credentials[identity]
            row = existing.get(identity)
            if row:
                password_matches = False
                try:
                    password_matches = password_hasher.verify(
                        password, row["password_hash"]
                    )
                except Exception:
                    pass
                allowed_display_names = {account["display_name"]}
                if identity == "administrator.demo":
                    allowed_display_names.add("Administrator Demo")
                if (
                    row["display_name"] not in allowed_display_names
                    or row["email"] != account["email"]
                    or not row["is_synthetic"]
                    or not row["roles"]
                    or not set(row["roles"]).issubset(ALLOWED_ROLE_KEYS)
                    or not password_matches
                ):
                    raise RuntimeError(
                        f"Existing demo identity {identity!r} differs from its local credentials; "
                        "refusing to change it."
                    )
                if row["roles"] != [account["role"]]:
                    connection.execute(
                        "DELETE FROM user_roles WHERE user_id = %s",
                        (row["user_id"],),
                    )
                    connection.execute(
                        "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
                        (row["user_id"], role_ids[account["role"]]),
                    )
                if row["display_name"] != account["display_name"]:
                    connection.execute(
                        "UPDATE users SET display_name = %s WHERE user_id = %s",
                        (account["display_name"], row["user_id"]),
                    )
                continue

            user_id = uuid4()
            connection.execute(
                """
                INSERT INTO users (
                    user_id, identity_subject, display_name, email, password_hash,
                    is_synthetic
                ) VALUES (%s, %s, %s, %s, %s, TRUE)
                """,
                (
                    user_id,
                    identity,
                    account["display_name"],
                    account["email"],
                    password_hasher.hash(password),
                ),
            )
            connection.execute(
                "INSERT INTO user_roles (user_id, role_id) VALUES (%s, %s)",
                (user_id, role_ids[account["role"]]),
            )


def main() -> int:
    try:
        prepare_demo_accounts()
    except (OSError, RuntimeError, ValueError, psycopg.Error):
        print(
            "Demo account setup could not finish. Check the local PostgreSQL connection, "
            "schema state, and demo account instructions.",
            file=sys.stderr,
        )
        return 1

    print(
        "Synthetic demo accounts are ready. Open "
        "p3-demo-credentials.local.json in VS Code for their passwords."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
