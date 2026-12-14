# Reproduce Company X locally

Run from the root of a synchronized checkout. Include the untracked Calendar parser, migration 0027 and reliability tests. Git alone does not copy an uncommitted file, local PostgreSQL data or Google authorizations.

## Native setup

The README recommends PostgreSQL 18. This Mac used Postgres.app 16.15 on loopback port 5433 and Python 3.12.10. Use a separate local PostgreSQL instance or role with no administrative privileges. Keep the application on loopback and use dedicated synthetic accounts. The shared demo passwords in the repository are public. Anyone able to sign into one of these accounts locally could exercise its connected Google permissions.

1. Install Python 3.12, PostgreSQL and Ollama. On macOS or Linux, run these commands in a new checkout.

   ```sh
   python3.12 -m venv .venv
   . .venv/bin/activate
   python -m pip install -r backend/requirements-dev.txt
   python -m pip check
   cp -n .env.example .env
   chmod 600 .env
   ```

2. Edit the private `.env`. Keep one plain `KEY=value` per line. Use shell-safe values for the shell commands below, such as randomly generated hex for passwords and the session secret. Only source a file you control. Avoid spaces around the equals sign. Set `POSTGRES_DB=p3_dev`, `DATABASE_HOST=127.0.0.1`, `DATABASE_PORT=5433`, a dedicated `POSTGRES_USER` and its actual `POSTGRES_PASSWORD`. Generate a unique `SESSION_SECRET` of at least 32 characters on a fresh install. Keep `SESSION_COOKIE_SECURE=false` for local HTTP. On an existing installation preserve its working secret, including any ignored `p3-session-secret.local` fallback. Changing it invalidates cookies and can make stored Google credentials unreadable.
3. Start PostgreSQL on 5433. For a fresh Postgres.app instance with local administrator access, run the following. On other installations create a non-superuser login owning the empty `p3_dev` via the local PostgreSQL administrator. Skip provisioning where this already exists.

   ```sh
   (set -a; . ./.env; set +a; cd backend && python -m app.setup_local_postgres)
   ```

4. Start Ollama via its app or `ollama serve` in another terminal. Run `ollama list` and, if absent, `ollama pull qwen3.5:9b`. Set `ASSISTANT_PROVIDER=ollama`, `OLLAMA_MODEL=qwen3.5:9b`, `OLLAMA_BASE_URL=http://127.0.0.1:11434/v1`, `OLLAMA_TIMEOUT_SECONDS=120` and `ASSISTANT_LIVE_ENABLED=true`. No OpenAI key is required.
5. For Google, enable Calendar, Drive and Docs APIs in the existing project. Configure its Web OAuth client with the exact callback `http://127.0.0.1:8000/google/oauth/callback`. Put `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET` only in the private configuration. Enable `ASSISTANT_GOOGLE_DOCS_ENABLED` and `ASSISTANT_GOOGLE_CALENDAR_ENABLED` with `true`. See [Google setup](google-integrations.md). Connect Bob first, then each employee to a distinct demo identity. Use **Grant Google Doc creation access** for incremental consent. Finish within ten minutes in the originating browser session.
6. Back up any existing development database before migrating it. Inspect the revision if tables already exist. Never stamp or reset an unknown schema. From the repository root with the virtual environment active, run

   ```sh
   set -a; . ./.env; set +a
   cd backend
   python -m alembic current
   python -m alembic upgrade head
   python -m app.seed_demo_accounts --target p3_dev --env-file ../.env
   python -m app.vscode_runner
   ```

   On later starts reload the environment and run the last command from `backend`. Check [readiness](http://127.0.0.1:8000/health/ready) and [the portal](http://127.0.0.1:8000/). On Windows use the [README](../README.md) native profiles, including **P3: Run application**. The optional Compose setup uses port 55432 and the seed's `--compose` flag.

## Isolated regression

Use a separate loopback test instance with database `p3_test` owned by the non-superuser `p3_test_app`. Copy `tests/env.test.example` to ignored `tests/.env.test` and set exactly its five database values without quotes. In a separate shell with no live credentials exported, run from the root

```sh
. .venv/bin/activate
python -m playwright install chromium
(
  set -a; . ./tests/.env.test; set +a
  test "$POSTGRES_DB" = p3_test && test "$POSTGRES_USER" = p3_test_app || exit 1
  cd backend && python -m alembic upgrade head
) && export P3_HEADED=1 && \
export P3_CHROME_EXECUTABLE="$(python -c 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()')" && \
python -m pytest -q
```

The test runner disables live model calls. Check the summary for skipped browser cases. For Windows see [test instructions](../tests/README.md).

## Verification boundary

The local development process was restarted and served the website. A separate PostgreSQL 16.15 cluster migrated from empty databases to head. A clean export without ignored files created three accounts via the 55432 seed option. Repeating the seed preserved all three. TestClient served the HTML and both assets and authenticated all three with CSRF. This exercised the port-specific seed flag without running Docker. Python packages came from the existing environment. Windows, PostgreSQL 18, a fresh dependency download and a second physical computer remain unverified.
