# Company X implementation facts

13 December 2026 · Paths below are relative to `backend/app/` unless stated otherwise.

## A. Technology and local setup

Company X serves HTML, CSS and plain JavaScript without a frontend framework or build step. The tested host ran Python 3.12.10, FastAPI 0.143.0, Uvicorn 0.53.0, PostgreSQL 16.15 and Ollama. `backend/requirements.txt` specifies psycopg 3.3.6, SQLAlchemy 2.1.5, Alembic 1.20.0, pwdlib with Argon2, itsdangerous, cryptography and the OpenAI SDK. Pydantic validates requests. The local model adapter uses HTTPX. No external model was used.

After [local setup](docs/final-delivery-setup.md), activate the virtual environment and load the private configuration. In `backend`, run `python -m alembic upgrade head`, then `python -m app.seed_demo_accounts --target p3_dev --env-file ../.env` and `python -m app.vscode_runner`. The server listens on `127.0.0.1:8000`.

Configuration uses `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `DATABASE_HOST`, `DATABASE_PORT`, `SESSION_SECRET`, `SESSION_COOKIE_SECURE`, `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `ASSISTANT_LIVE_ENABLED`, `ASSISTANT_PROVIDER`, `ASSISTANT_GOOGLE_DOCS_ENABLED`, `ASSISTANT_GOOGLE_CALENDAR_ENABLED`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL` and `OLLAMA_TIMEOUT_SECONDS`.

## B. Website implementation

Root `index.html` contains the login form and workspace sections. A demo card fills only the account name. `app.js` obtains a CSRF token before password submission and uses the returned identity and permissions to display navigation. Hash links switch views. Chat displays saved conversations, prompts, source links and decision cards. Tickets lists assistant proposals. Support tickets shows cases, assignments and comments. Calendar displays connected events. Documents combines the company catalogue and private selections. Access requests shows submissions or the review queue. Security audit filters events by correlation ID. `style.css` adapts navigation and scrollable history to window size.

## C. Backend implementation

`main.py` creates the FastAPI application, registers routers, sets security and cache headers, assigns correlation IDs on selected paths and returns generic validation errors. The `CurrentUser` dependency in `auth.py:414` checks session validity, account state and database roles. Routes check CSRF on mutations. `policy.py` enforces permissions. Resource predicates further restrict individual tickets and documents. `database_session` translates database failures to HTTP 503. Audit writes use `audit.py`.

Action authorization in `action_tickets.py:63` includes this check.

```python
for permission in _PERMISSIONS[operation]:
    require_permission(user, permission)
```

## D. Database and roles

`database.py` opens short psycopg transactions and returns dictionary rows. Numbered Alembic revisions in `backend/migrations/versions/` use SQLAlchemy for migration connectivity. The installed head was `20261212_0027`. Runtime queries use SQL directly.

- `users → user_roles → roles → role_permissions → permissions`
- `users → tickets → ticket_comments`
- `documents ← document_role_grants / document_user_grants`
- `access_requests → action_approvals / action_executions`
- `assistant_conversations → assistant_messages` with references to `assistant_action_tickets`

Bob is Administrator, Michael Support and John Employee. A separate human-approver role also exists. Password hashes use Argon2id. Starlette signs the session cookie. Its ID must match an unexpired `auth_sessions` row. Sessions last eight hours. Logout deletes the current row and clears the cookie.

## E. Ticket and document features

`prepare_action_ticket` stores the requester, operation, validated parameters, sources, account binding and expiry. Proposals last up to 30 minutes. Calendar proposals also expire at their start. Replacement locks the original in its owner's chat and marks it superseded in the insertion transaction. Only the requester decides. Chat assent cannot execute a proposal.

The decision query in `action_tickets.py:308` reserves a single pending operation.

```sql
UPDATE assistant_action_tickets SET status = %s, decided_at = now()
WHERE ticket_id = %s AND owner_user_id = %s AND status = 'pending'
  AND expires_at > clock_timestamp()
RETURNING operation, parameters, google_subject, source_refs
```

`_execute` rechecks permissions. Support approval creates a separate case. Employees see owned cases, Support sees assigned or designated cases and administrators assign them. General status transitions are disabled. `documents.py:38` checks roles, ownership and live grants. Bob's independent approval can activate eight hours of internal read access through `access_requests.py:658`.

## F. Google features

`google.py:73–89` requests `openid`, `email`, `https://www.googleapis.com/auth/calendar.events.owned` and `https://www.googleapis.com/auth/drive.readonly`. Creation adds `https://www.googleapis.com/auth/drive.file`. The authorization-code callback consumes session state, checks equality, user and age (600 seconds), and binds the provider subject. AES-GCM encrypts tokens in `google_connections` with a secret-derived key and user UUID as associated data. Refresh verifies the identity before replacing the grant.

`google_documents.py:318` creates a native file in My Drive, writes text through Docs and verifies the result. An approved employee proposal can grant Bob reader access. Registered reads use the caller's own connection in `company_documents.py:194–197`.

```python
token, binding = _google_reader(user, row)
file_id = row["drive_file_id"]
_check_google_metadata(file_id, token)
body = google._export_doc_text(file_id, token)
```

Live tests confirmed John's creation, Bob's read and one approved primary-calendar event. Positive expiring Drive grants worked only with mocks. Google refused expiration here. Michael lacked creation consent. Existing-event editing and cancellation are unsupported.

## G. AI and RAG implementation

`assistant_provider.py` posts to Ollama's local `/api/chat` with thinking and streaming disabled. Qwen3.5:9b reported 9.7B parameters, NVFP4, 7.6 GB and 4,096 loaded context tokens. Output is capped at 600 tokens per call. The configured timeout is 120 seconds.

`assistant.py:2909` combines deterministic parsing, structured intent classification and bounded tool selection. `_parse_arguments`, `_validate_call_batch` and `_execute_tool` validate and dispatch allowed operations. The tool loop allows three rounds, six calls, 12,000 output characters and 12,000 cumulative serialized input units including framing. These units differ from model tokens.

`assistant_chats.py` rechecks cited sources and loads up to eight messages or 6,000 characters. Workflow state persists separately. `retrieval.py` filters PostgreSQL text matches by authorization. `assistant_company_documents.py` resolves owners and titles, fetches authorized excerpts and returns citations and coverage. Comparisons share bounded evidence across owners. This retrieval uses no embeddings, vector search, pgvector or vector database.
