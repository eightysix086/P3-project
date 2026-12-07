# Provisioning creates or prepares one application account for the requested role. The password is
# converted to a hash for storage, and the database links the account to a role so the authentication code
# can load its grants after sign-in.

"""Create synthetic local users without placing passwords in source files."""

# Bring in argparse for reading command-line options.
import argparse
# Make getpass available in this file.
from getpass import getpass
# Bring in re for matching patterns in text.
import re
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


# Save a fixed group made from allowed role keys in sorted order as role keys.
ROLE_KEYS = tuple(sorted(ALLOWED_ROLE_KEYS))
# Save recommended on password hash as password hasher.
password_hasher = PasswordHash.recommended()


# Run this module as a command-line entry point using the local configuration and validation rules below.
def main() -> int:
    """Run this module as a command-line entry point using the local configuration and validation rules below."""
    # Save argument parser using description set to “Create one synthetic P3 user in the local development database.” on argparse as parser.
    parser = argparse.ArgumentParser(
        # Give this call “Create one synthetic P3 user in the local development database.” for description.
        description="Create one synthetic P3 user in the local development database."
    )
    # Run add argument using “--identity-subject”.
    parser.add_argument("--identity-subject", required=True)
    # Run add argument using “--display-name”.
    parser.add_argument("--display-name", required=True)
    # Run add argument using “--role”.
    parser.add_argument("--role", required=True, choices=ROLE_KEYS)
    # Run add argument using “--email”.
    parser.add_argument("--email")
    # Save parse args on parser as args.
    args = parser.parse_args()

    # Save identity subject from args with surrounding spaces removed as identity subject.
    identity_subject = args.identity_subject.strip()
    # Save display name from args with surrounding spaces removed as display name.
    display_name = args.display_name.strip()
    # Save email from args with surrounding spaces removed when email from args, otherwise no value as email.
    email = args.email.strip() if args.email else None
    # Continue here if the opposite of identity subject or the length of identity subject is greater than 255.
    if not identity_subject or len(identity_subject) > 255:
        # Write a error entry to the log about “Identity subject must contain between 1 and 255 characters.”.
        parser.error("Identity subject must contain between 1 and 255 characters.")
    # Continue here if the check for fullmatch using “[A-Za-z0-9][A-Za-z0-9._-]{0,254}”, identity subject on re fails.
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]{0,254}", identity_subject):
        # Write a error entry to the log about “Use a synthetic identity handle, not an email address.”.
        parser.error("Use a synthetic identity handle, not an email address.")
    # Continue here if the opposite of display name or the length of display name is greater than 120.
    if not display_name or len(display_name) > 120:
        # Write a error entry to the log about “Display name must contain between 1 and 120 characters.”.
        parser.error("Display name must contain between 1 and 120 characters.")
    # Continue here if email is different from no value and the length of email is greater than 254.
    if email is not None and len(email) > 254:
        # Write a error entry to the log about “Email or handle must not exceed 254 characters.”.
        parser.error("Email or handle must not exceed 254 characters.")
    # Continue here if email is different from no value and the opposite of endswith using “.test” on email in lowercase.
    if email is not None and not email.lower().endswith(".test"):
        # Write a error entry to the log about “Synthetic email values must use the reserved .test domain.”.
        parser.error("Synthetic email values must use the reserved .test domain.")

    # Save getpass using “Synthetic user's password (minimum 12 characters):” as password.
    password = getpass("Synthetic user's password (minimum 12 characters): ")
    # Save getpass using “Repeat password:” as confirmation.
    confirmation = getpass("Repeat password: ")
    # Continue here if the length of password is less than 12 or the length of password is greater than 1024.
    if len(password) < 12 or len(password) > 1024:
        # Write a error entry to the log about “Password must contain between 12 and 1024 characters.”.
        parser.error("Password must contain between 12 and 1024 characters.")
    # Continue here if password differs from confirmation.
    if password != confirmation:
        # Write a error entry to the log about “Passwords do not match.”.
        parser.error("Passwords do not match.")

    # Save hash using password on password hasher as password hash.
    password_hash = password_hasher.hash(password)
    # Save a random unique ID as user ID.
    user_id = uuid4()
    # Try the indented steps so the error handling below can respond if something fails.
    try:
        # Open or temporarily use connect local database as connection for the indented steps, then clean up on exit.
        with connect_local_database() as connection:
            # Save one result row from the result of running “SELECT role_id FROM roles WHERE role_key = %s AND is_active” with role from args as role.
            role = connection.execute(
                # Read matching data from the roles table. The WHERE conditions decide which rows qualify.
                # The driver receives the values for the placeholders separately from the query text.
                "SELECT role_id FROM roles WHERE role_key = %s AND is_active",
                # Use role from args in the operation started above.
                (args.role,),
            ).fetchone()
            # Continue here if the check for role fails.
            if not role:
                # Write a error entry to the log about “Requested role is not available in this database.”.
                parser.error("Requested role is not available in this database.")
            # Run a database insert involving users.
            connection.execute(
                # Add a row to the users table. The driver receives the values for the placeholders
                # separately from the query text.
                """
                INSERT INTO users (
                    user_id, identity_subject, display_name, email, password_hash,
                    is_synthetic
                ) VALUES (%s, %s, %s, %s, %s, TRUE)
                """,
                # Use a group of 5 items in the operation started above.
                (
                    # Use user ID in the operation started above.
                    user_id,
                    # Use identity subject in the operation started above.
                    identity_subject,
                    # Use display name in the operation started above.
                    display_name,
                    # Use email in the operation started above.
                    email,
                    # Use password hash in the operation started above.
                    password_hash,
                ),
            )
            # Run a database insert involving user roles.
            connection.execute(
                # Add a row to the user_roles table. The driver receives the values for the placeholders
                # separately from the query text.
                """
                INSERT INTO user_roles (user_id, role_id)
                VALUES (%s, %s)
                """,
                # Use user ID and “role_id” in role in the operation started above.
                (user_id, role["role_id"]),
            )
    # Use this recovery path if unique violation from errors from psycopg occurs.
    except psycopg.errors.UniqueViolation:
        # Write a error entry to the log about “Identity subject or email is already in use.”.
        parser.error("Identity subject or email is already in use.")
    # Use this recovery path if a group of 4 items occurs.
    except (KeyError, RuntimeError, ValueError, psycopg.Error):
        # Write a error entry to the log about “Could not create the synthetic user in the local database.”.
        parser.error("Could not create the synthetic user in the local database.")

    # Run print using text combining “Created synthetic user” with identity subject, role from args.
    print(f"Created synthetic user {identity_subject!r} with role {args.role}.")
    # Return 0 to the caller.
    return 0


# Continue here if name equals “__main__”.
if __name__ == "__main__":
    # Stop this path by raising system exit using main.
    raise SystemExit(main())
