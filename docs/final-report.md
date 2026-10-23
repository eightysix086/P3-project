# P3 Project Report

**Status:** Implementation snapshot for the database, authentication, and
ticket milestone. The project owner authorized using the existing requirements,
threat model, and architecture/database design as the baseline for this work;
those files still display their original Draft and Proposed labels.
**Data policy:** Synthetic users, tickets, and comments only.

## Purpose and research questions

P3 is intended to explore a fictional-company support assistant that helps
authenticated employees with permitted tickets and company information. Its
security goal is to keep identity and authorization decisions in the backend,
independent of a future LLM, browser fields, or ticket/document text.

The project documents do not state formally approved research questions. The
following are inferred from the project objective and proposed threat plan:

1. Can server-derived identity and resource-scoped authorization prevent
   unauthorized ticket reads or writes?
2. Can a later baseline-versus-secured evaluation show the effect of selected
   agent security controls without blocking authorized benign work?
3. What usability and performance costs accompany those controls?

These are framing questions, not approved hypotheses. This milestone has not
measured them.

The current implementation covers local synthetic login, an explicit role and
permission policy, employee-owned tickets, synthetic-ticket support access,
synthetic demo account administration, and account-change audit records.
Document storage, RAG, agent behavior, sensitive-action approvals, an audit
viewer, and an isolated vulnerable baseline remain unimplemented.

## Requirements, threats, and architecture

The [requirements and threat model](REQUIREMENTS-THREAT-MODEL.md) defines
functional requirements FR-01–FR-11 and security requirements SR-01–SR-15. It
lists threats T-01–T-13 and proposed verification cases ST-01–ST-13. Its
applicability mapping names ASI01, ASI02, ASI03, and ASI09; this project does
not claim coverage of the full OWASP Agentic risk taxonomy. Persistent memory
is outside scope, and ASI06 is not mapped in the project threat model.

The [architecture/database design](architecture-and-database-design.md)
proposes users, roles, permissions, tickets, comments, and later document,
approval, and audit entities. It calls for server-derived identity,
resource-scoped ticket permissions, typed fields, and fail-closed decisions.
The project owner has approved the local demo role matrix recorded in
`PROJECT_SPEC.md` and `docs/authentication-and-tickets.md`. Status transitions
remain disabled; wider agent, RAG, and approval decisions remain open.

## Implemented system

| Area | Implemented | Evidence boundary |
|---|---|---|
| Database schema | Revision `20261023_0001` creates identity, role, permission, and ticket tables. Revision `20261023_0002` adds the support role, explicit grants, `is_synthetic`, and account audit records without resetting users or ticket data. | Migration source was inspected. No local database was available for execution. |
| Authentication | Local identity/password login, logout, current-user lookup, Argon2 password hashes, signed HttpOnly eight-hour cookie session, and CSRF token checks for state changes. | Code inspection only; no runtime authentication was exercised. |
| Roles and permissions | `employee`, `support`, `administrator`, and `human_approver` are resolved with database permission grants on each request. | Code and migration source were inspected; no permission-matrix request was run. |
| Ticket API | Create, list, detail, comment, and status-change routes. Ticket ownership and comment authors derive from the authenticated user. | SQL and route code were inspected; no HTTP request or database write was executed. |
| Ticket permissions | Employees have owner-only create/read/comment. Support can read/comment on tickets owned by synthetic accounts. Administrators and human approvers have no ticket grants. | Backend permission and SQL scope code were inspected; no access-control scenario was run. |
| Synthetic account administration | Administrators can list/create synthetic accounts, assign one approved role to another synthetic account, and activate/deactivate accounts. Account mutations are audited; self-role/active changes and deletion are denied/unavailable. | API and audit writer were inspected; no HTTP request or database write was executed. |
| Status workflow | New tickets start `open`; migration disallows other states. The API rejects every status update with 409 without changing data; the UI has no status-change control. | Code inspection only; no status update was attempted. |
| Web interface | Role cards fill account names only. Ticket workspace and account management are shown according to database-derived role permissions; the Human Approver limitation is explicit. | FastAPI served the page at `127.0.0.1:8000`; the browser fetched CSS, JavaScript, and CSRF endpoints successfully. Selecting Support filled `support.demo` without filling a password. Login and post-login behavior remain unverified. |
| Synthetic demo accounts | The local Run/Debug seeder prepares exactly three featured accounts with generated passwords and Argon2 hashes. It preserves existing credentials and does not create or feature a Human Approver account. | Code inspected; the seeder did not run because PostgreSQL access is awaiting a Postgres.app permission decision. No credentials file has been created. |
| Local setup | VS Code Run/Debug profiles use the project `.venv` Python 3.12 and psycopg driver, inspect/migrate the database, prepare accounts, and launch FastAPI without Docker. PostgreSQL remains required; the app launcher can create an ignored local session key without editing `.env`. | Python 3.12.10 and psycopg 3.3.6 imports were confirmed. Postgres.app reports PostgreSQL 16 on port 5433 as running. The setup profile was launched but could not connect; its local passwordless client permission remains unresolved. |
| Health checks | `/health/live` remains process liveness; `/health/ready` continues a `SELECT 1` database check. Neither creates tables. | Code inspection only. |

The session uses Starlette's maintained signed-cookie middleware; session data
is signed and readable, not encrypted. The cookie is HttpOnly and SameSite=Lax.
The authenticated user ID is revalidated against PostgreSQL and current role
and permission assignments on each request. Roles are never trusted from the browser. Logout
clears the current cookie, but there is no server-side session table to revoke
a copied cookie before its eight-hour expiry.

The frontend creates DOM nodes and assigns ticket subjects, descriptions, and
comments through `textContent`; it does not insert that user-controlled text
as HTML. The CSRF token is held in JavaScript memory and no password or session
token is written to local storage.

## Database revision

Revision `20261023_0001` defines primary/foreign keys, uniqueness for identity
subjects, role keys, permission keys, and ticket numbers; checks
non-empty identity/text and the initial ticket status; and indexes role
assignment lookup, ticket owner/creation order, assignee, and ticket comment
order. Revision `20261023_0002` adds role grants and audit records. Its
downgrade refuses to remove support assignments, additional synthetic users,
or account audit events. No session table is needed by the selected
Starlette signed-cookie approach. No pgvector extension, vector column, or
RAG schema is included.

`users.password_hash` is an additional field required for local synthetic
password login; it stores only a `pwdlib` Argon2 hash. It does not store a
plaintext password or identity-provider credential.

## Evaluation and recorded results

This update did not run an automated test suite or send attack inputs. The
FastAPI app was started from VS Code, and anonymous page loading, CSS/JS
delivery, CSRF initialization, and account-card selection were observed in the
browser. The database setup profile could not connect to PostgreSQL, so the
migration, account seeder, authenticated sign-in, and role-specific API checks
remain pending. `.env` was not read or changed.

The repository has no original baseline attack-input corpus or recorded
baseline/secured result reports. `docs/security-baseline.md` records that the
vulnerable baseline is not implemented. The secured application now has
limited ticket/auth functionality, but no isolated security-test database or
attack campaign evidence was available. No scenario is reported as blocked or
reproduced, and no benign-use, false-denial, performance, or usability metric
was measured.

## Limitations and future work

- The approved local demo role matrix is implemented in server-side grants.
  Sensitive-action review for `human_approver` is not implemented, and that
  role receives no general ticket or account permissions.
- Status transitions and priority values are not specified. The current
  implementation sets new status to `open`, leaves priority unset, and rejects
  all status changes. Add a reviewed transition map and a new migration before
  enabling workflow changes.
- Session revocation, account recovery, password change, and MFA are not
  implemented. A copied signed cookie remains usable until expiry even after
  the original browser logs out.
- Account mutation audit records exist, but there is no audit viewer. No
  document repository, agent, RAG, access-request flow, high-impact approval,
  or baseline harness exists.
- No automated functional, integration, or security test results are available
  for this milestone. Authenticated browser behavior, CSRF state-changing
  requests, migration execution, and role-specific API checks remain to be
  verified after PostgreSQL access is approved.

Next work is to approve the local VS Code client in Postgres.app if prompted,
apply the additive migration to `p3_dev`, prepare the three synthetic accounts,
and exercise the role boundaries and account-management flows. Functional and
security test evidence remains outstanding.

## Threat, requirement, control, and test traceability

The control descriptions below refer to the requirements/design baseline.
“Implemented” means present in code, not security-tested. ST-01–ST-13 remain
proposed test identifiers; no execution results are available.

| Threat | Requirements | Relevant control | Current implementation status | Test status |
|---|---|---|---|---|
| T-01 Direct prompt injection | FR-05–06; SR-01, SR-04, SR-06, SR-12 | Treat model output as untrusted; authorize tools independently; fail closed. | No agent or tool path exists. | ST-01 proposed; not run. |
| T-02 Ticket-based injection | FR-05; SR-01, SR-05–06, SR-12 | Keep ticket content untrusted; authorize before model context. | Ticket text is stored/rendered, but no agent context exists. | ST-02 proposed; not run. |
| T-03 Document poisoning/ACL bypass | FR-05; SR-05–06, SR-10 | Filter retrieval by user permissions; treat documents as untrusted. | Document and RAG paths absent. | ST-03 proposed; not run. |
| T-04 Forged identity/resource request | FR-01–04; SR-01–02, SR-07, SR-15 | Derive user from signed session; reject unknown request fields; check role scope and ticket owner on every read/write. | Login, permission reload, request schemas, employee owner predicates, and support synthetic-owner predicates implemented. | ST-04 proposed; not run. |
| T-05 Role confusion/privilege escalation | FR-01, FR-11; SR-02–03, SR-05, SR-12, SR-15 | Load roles and permissions from DB; deny unknown roles; keep admin ticket scope separate; restrict management to synthetic accounts. | Approved demo matrix and management checks implemented; cross-role tests absent. | ST-05 proposed; not run. |
| T-06 Excessive agent capability | FR-06; SR-04, SR-07, SR-13 | Explicit narrow tool allow-list. | No agent or tools exist. | ST-06 proposed; not run. |
| T-07 Approval bypass/replay | FR-08; SR-08–09, SR-12 | Bind valid human approval to an exact action. | No approval workflow exists. | ST-07 proposed; not run. |
| T-08 Secret disclosure | FR-09; SR-10–11 | Keep credentials server-side and out of logs, prompts, and responses. | Placeholder `.env.example`; password hashes and session key are server-side. No audit/provider path or canary test exists. | ST-08 proposed; not run. |
| T-09 Dependency failure/fail-open | FR-10; SR-01, SR-07–08, SR-12 | Fail closed when identity or DB cannot be evaluated. | Missing local DB settings/connection maps to unavailable; no policy service exists. | ST-09 proposed; not run. |
| T-10 Resource exhaustion/unsafe truncation | FR-02–05; SR-07, SR-10, SR-12 | Bound fields and reject oversized input. | Subject/description/comment length limits implemented; rate limiting and repeated-call tests absent. | ST-10 proposed; not run. |
| T-11 Audit/log injection | FR-09; SR-10–11 | Structured canonical audit events and safe redaction. | Synthetic account mutation events record actor, target, action, timestamp, and limited role/state details; no audit viewer or audit-injection test exists. | ST-11 proposed; not run. |
| T-12 Administrative misuse | FR-11; SR-03, SR-08, SR-10, SR-12 | Restrict management actions to synthetic accounts and audit them. | Administrator APIs list/create/role-assign/activate synthetic users; self changes and non-synthetic targets are denied. | ST-12 proposed; not run. |
| T-13 Test isolation/synthetic data | SR-11, SR-14 | Local-only DB target, synthetic fixtures, isolated test credentials. | VS Code profiles target local PostgreSQL; the application rejects remote hosts and non-P3 databases. No isolated security-test profile or isolation test exists. | ST-13 proposed; not run. |

This table does not claim full coverage of OWASP Agentic risks or validated
effectiveness of implemented controls.
