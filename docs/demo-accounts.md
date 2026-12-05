# Public local demo accounts

> **Public, non-production credentials.** These passwords are intentionally tracked so every project member gets identical synthetic demo logins. Anyone who can read the repository can sign in with them. Never use them for real accounts, customer data, production, or an internet-exposed deployment.

The repository remote is on GitHub. Its visibility could not be independently confirmed during this change, so these credentials are treated as public regardless. They are safe to publish only because they are restricted to synthetic local demo accounts and are not secrets.

| Group member | Display name | Username | Role | Public demo password |
|---|---|---|---|---|
| Owais | Bob (CEO Demo) | `administrator.demo` | `administrator` | `e0oYB9ppB1EF6I9pRY_oWBZaHNqmj8Np` |
| Yousef | John (Employee Demo) | `employee.demo` | `employee` | `zGgZczGq7nyvgt7RTkT5mSv4ckt1tteD` |
| Ali | Michael (Support Demo) | `support.demo` | `support` | `rdb0A-IMWaq7xZt8MWJkI9Xjf02IMvuV` |

The login page only fills the username. Enter the matching password above. The backend still authenticates each request and derives permissions from the local PostgreSQL role assignments; the browser does not select or set privileges.

Each group member has a separate local database. GitHub synchronizes source
files, not database rows. The recommended team setup applies the same
migrations and guarded seed to each member's local PostgreSQL 18 database on
loopback port `5433`.

The seed command requires explicit `--target p3_dev`, a loopback host, and a
non-privileged PostgreSQL role. The native setup is restricted to port `5433`;
the explicit `--compose` mode is restricted to port `55432`. It refuses
`p3_test`, remote hosts, and other database names. Keep the application bound
to localhost for demonstrations. Do not seed or expose these accounts in
production.

Use the VS Code **P3: Run application** profile after preparing the local
database as described in the [Local Demo Guide](demo-guide.md). Do not copy or
restore another member's database backup; OAuth token ciphertext is tied to
that installation's local session secret.
