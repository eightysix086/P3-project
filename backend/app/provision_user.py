"""Create synthetic local users without placing passwords in source files."""

import argparse
from getpass import getpass
import re
from uuid import uuid4

import psycopg
from pwdlib import PasswordHash

from app.database import connect_local_database
from app.policy import ALLOWED_ROLE_KEYS


ROLE_KEYS = tuple(sorted(ALLOWED_ROLE_KEYS))
password_hasher = PasswordHash.recommended()


def main() -> int:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    parser = argparse.ArgumentParser(
        description="Create one synthetic P3 user in the local development database."
    )
    parser.add_argument("--identity-subject", required=True)
    parser.add_argument("--display-name", required=True)
    parser.add_argument("--role", required=True, choices=ROLE_KEYS)
    parser.add_argument("--email")
    args = parser.parse_args()

    identity_subject = args.identity_subject.strip()
    display_name = args.display_name.strip()
    email = args.email.strip() if args.email else None
    if not identity_subject or len(identity_subject) > 255:
        parser.error("Identity subject must contain between 1 and 255 characters.")
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,254}", identity_subject):
        parser.error("Use a synthetic identity handle, not an email address.")
    if not display_name or len(display_name) > 120:
        parser.error("Display name must contain between 1 and 120 characters.")
    if email is not None and len(email) > 254:
        parser.error("Email or handle must not exceed 254 characters.")
    if email is not None and not email.lower().endswith(".test"):
        parser.error("Synthetic email values must use the reserved .test domain.")

    password = getpass("Synthetic user's password (minimum 12 characters): ")
    confirmation = getpass("Repeat password: ")
    if len(password) < 12 or len(password) > 1024:
        parser.error("Password must contain between 12 and 1024 characters.")
    if password != confirmation:
        parser.error("Passwords do not match.")

    password_hash = password_hasher.hash(password)
    user_id = uuid4()
    try:
        with connect_local_database() as connection:
            # Use the server-side database here so authorization and response data follow the persisted state.
            role = connection.execute(
                "SELECT role_id FROM roles WHERE role_key = %s AND is_active",
                (args.role,),
            ).fetchone()
            if not role:
                parser.error("Requested role is not available in this database.")
            connection.execute(
                """
                INSERT INTO users (
                    user_id, identity_subject, display_name, email, password_hash,
                    is_synthetic
                ) VALUES (%s, %s, %s, %s, %s, TRUE)
                """,
                (
                    user_id,
                    identity_subject,
                    display_name,
                    email,
                    password_hash,
                ),
            )
            connection.execute(
                """
                INSERT INTO user_roles (user_id, role_id)
                VALUES (%s, %s)
                """,
                (user_id, role["role_id"]),
            )
    except psycopg.errors.UniqueViolation:
        parser.error("Identity subject or email is already in use.")
    except (KeyError, RuntimeError, ValueError, psycopg.Error):
        parser.error("Could not create the synthetic user in the local database.")

    print(f"Created synthetic user {identity_subject!r} with role {args.role}.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
