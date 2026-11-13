# Public local demo accounts

> **Public, non-production credentials.** These passwords are intentionally tracked so every project member gets identical synthetic demo logins. Anyone who can read the repository can sign in with them. Never use them for real accounts, customer data, production, or an internet-exposed deployment.

The repository remote is on GitHub. Its visibility could not be independently confirmed during this change, so these credentials are treated as public regardless. They are safe to publish only because they are restricted to synthetic local demo accounts and are not secrets.

| Group member | Display name | Username | Role | Public demo password |
|---|---|---|---|---|
| Owais | Bob (CEO Demo) | `administrator.demo` | `administrator` | `e0oYB9ppB1EF6I9pRY_oWBZaHNqmj8Np` |
| Yousef | John (Employee Demo) | `employee.demo` | `employee` | `zGgZczGq7nyvgt7RTkT5mSv4ckt1tteD` |
| Ali | Michael (Support Demo) | `support.demo` | `support` | `rdb0A-IMWaq7xZt8MWJkI9Xjf02IMvuV` |

The login page only fills the username. Enter the matching password above. The backend still authenticates each request and derives permissions from the local PostgreSQL role assignments; the browser does not select or set privileges.

Each group member has a separate local database. GitHub synchronizes source files, not database rows. Run the documented local migration and account-seed commands on each machine.

The seed command requires explicit `--target p3_dev`, a loopback connection on port 5433, and a non-privileged PostgreSQL role. It refuses `p3_test`, remote hosts, and other database names. Keep the application bound to localhost for demonstrations. Do not seed or expose these accounts in production.

When starting the app from a macOS/Linux terminal, export the `.env` values before launching Python:

```sh
cd ~/Documents/GitHub/P3-project
source .venv/bin/activate
set -a
source .env
set +a
cd backend
python -m app.vscode_runner
```

`set -a` is needed because plain `KEY=value` lines in `.env` are shell variables, not automatically inherited by the Python process. Open `http://127.0.0.1:8000/` to sign in.
