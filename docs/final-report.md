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

The current implementation covers local synthetic login, role identity, and
ticket creation, owner-scoped listing/viewing/comments. Document storage, RAG,
agent behavior, approvals, audit logging, and an isolated vulnerable baseline
are outside this implementation and remain unimplemented.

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
The documents leave the identity/session mechanism, full role/permission
matrix, ticket visibility beyond owner scope, status and priority allow-lists,
and status transition map unresolved. This implementation records its limited
choices below and does not infer broader access from role names.

## Implemented system

| Area | Implemented | Evidence boundary |
|---|---|---|
| Database schema | Alembic revision `20261023_0001` creates `users`, `roles`, `permissions`, `user_roles`, `role_permissions`, `tickets`, and `ticket_comments`; seeds three role rows. | Migration source was inspected. It was not applied because Docker and `.env` were unavailable to confirm an empty, safe local database. |
| Authentication | Local identity/password login, logout, current-user lookup, Argon2 password hashes, signed HttpOnly eight-hour cookie session, and CSRF token checks for state changes. | Code inspection only; no runtime authentication was exercised. |
| Roles | `employee`, `administrator`, and `human_approver` are stored in the database and loaded on authenticated requests. | Role provisioning/query code was inspected. There are no user/role management APIs. |
| Ticket API | Create, list, detail, comment, and status-change routes. Ticket ownership and comment authors derive from the authenticated user. | SQL and route code were inspected; no HTTP request or database write was executed. |
| Ticket permissions | List/detail/comment are restricted to `owner_user_id`; non-owner or nonexistent tickets return 404. Roles do not grant cross-user ticket access. | Query predicates are visible in source; no access-control scenario was run. |
| Status workflow | New tickets start `open`; migration disallows other states. API exposes a status route that returns 409 without changing data because no approved transition map exists. UI control is disabled. | Code inspection only; no status update was attempted. |
| Web interface | Existing dashboard styling is retained; FastAPI serves it at `/`. Login, current user, ticket creation/list/detail/comments, and logout use minimal vanilla JavaScript. | HTML/CSS/JavaScript and static-serving configuration were inspected; no browser session was exercised. |
| Local setup | Compose serves the app and PostgreSQL on loopback. Runtime database access rejects non-local hosts and database names other than `p3_dev`/`p3_test`. `.env.example` contains placeholders. | Configuration inspected; containers were not started. |
| Health checks | `/health/live` remains process liveness; `/health/ready` continues a `SELECT 1` database check. Neither creates tables. | Code inspection only. |

The session uses Starlette's maintained signed-cookie middleware; session data
is signed and readable, not encrypted. The cookie is HttpOnly and SameSite=Lax.
The authenticated user ID is revalidated against PostgreSQL and current role
assignments on each request. Roles are never trusted from the browser. Logout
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
order. Downgrade drops only these tables and indexes. It does not install or
remove PostgreSQL extensions. No session table is needed by the selected
Starlette signed-cookie approach. No pgvector extension, vector column, or
RAG schema is included.

`users.password_hash` is an additional field required for local synthetic
password login; it stores only a `pwdlib` Argon2 hash. It does not store a
plaintext password or identity-provider credential.

## Evaluation and recorded results

This documentation update did not run tests, start containers, connect to a
database, or send attack inputs. The current workspace has no `.env` and no
Docker CLI, so it was not possible to confirm that the local database was
empty or safe. The migration was not applied, and no database volume was
reset.

The repository has no original baseline attack-input corpus or recorded
baseline/secured result reports. `docs/security-baseline.md` records that the
vulnerable baseline is not implemented. The secured application now has
limited ticket/auth functionality, but no isolated security-test database or
attack campaign evidence was available. No scenario is reported as blocked or
reproduced, and no benign-use, false-denial, performance, or usability metric
was measured.

## Limitations and future work

- The full role-to-permission matrix is unresolved. The current API recognizes
  role identity but only grants owner-scoped ticket access; administrator and
  approver roles confer no extra ticket scope.
- Status transitions and priority values are not specified. The current
  implementation sets new status to `open`, leaves priority unset, and rejects
  all status changes. Add a reviewed transition map and a new migration before
  enabling workflow changes.
- Session revocation, account recovery, password change, MFA, and account
  administration are not implemented. A copied signed cookie remains usable
  until expiry even after the original browser logs out.
- No audit table/writer, document repository, agent, RAG, access-request flow,
  high-impact approval, or baseline harness exists.
- No functional, integration, or security test results are available for this
  milestone. Runtime behavior, browser behavior, CSRF handling, and migration
  execution remain to be verified locally.

Next work is to resolve the open authorization and workflow decisions, apply
the migration only to a confirmed safe local database, exercise the
synthetic-user and ticket flows, add appropriate audit controls, and then
prepare the separately isolated security-test baseline and retest plan.

## Threat, requirement, control, and test traceability

The control descriptions below refer to the requirements/design baseline.
“Implemented” means present in code, not security-tested. ST-01–ST-13 remain
proposed test identifiers; no execution results are available.

| Threat | Requirements | Relevant control | Current implementation status | Test status |
|---|---|---|---|---|
| T-01 Direct prompt injection | FR-05–06; SR-01, SR-04, SR-06, SR-12 | Treat model output as untrusted; authorize tools independently; fail closed. | No agent or tool path exists. | ST-01 proposed; not run. |
| T-02 Ticket-based injection | FR-05; SR-01, SR-05–06, SR-12 | Keep ticket content untrusted; authorize before model context. | Ticket text is stored/rendered, but no agent context exists. | ST-02 proposed; not run. |
| T-03 Document poisoning/ACL bypass | FR-05; SR-05–06, SR-10 | Filter retrieval by user permissions; treat documents as untrusted. | Document and RAG paths absent. | ST-03 proposed; not run. |
| T-04 Forged identity/resource request | FR-01–04; SR-01–02, SR-07, SR-15 | Derive user from signed session; reject unknown request fields; check ticket owner in every read/write. | Login, role reload, request schemas, and owner predicates implemented. | ST-04 proposed; not run. |
| T-05 Role confusion/privilege escalation | FR-01, FR-11; SR-02–03, SR-05, SR-12, SR-15 | Load roles from DB; deny unknown roles; do not grant admin implicit ticket access. | Role identity implemented; full permission matrix and cross-resource tests absent. | ST-05 proposed; not run. |
| T-06 Excessive agent capability | FR-06; SR-04, SR-07, SR-13 | Explicit narrow tool allow-list. | No agent or tools exist. | ST-06 proposed; not run. |
| T-07 Approval bypass/replay | FR-08; SR-08–09, SR-12 | Bind valid human approval to an exact action. | No approval workflow exists. | ST-07 proposed; not run. |
| T-08 Secret disclosure | FR-09; SR-10–11 | Keep credentials server-side and out of logs, prompts, and responses. | Placeholder `.env.example`; password hashes and session key are server-side. No audit/provider path or canary test exists. | ST-08 proposed; not run. |
| T-09 Dependency failure/fail-open | FR-10; SR-01, SR-07–08, SR-12 | Fail closed when identity or DB cannot be evaluated. | Missing local DB settings/connection maps to unavailable; no policy service exists. | ST-09 proposed; not run. |
| T-10 Resource exhaustion/unsafe truncation | FR-02–05; SR-07, SR-10, SR-12 | Bound fields and reject oversized input. | Subject/description/comment length limits implemented; rate limiting and repeated-call tests absent. | ST-10 proposed; not run. |
| T-11 Audit/log injection | FR-09; SR-10–11 | Structured canonical audit events and safe redaction. | No audit writer or audit table exists. | ST-11 proposed; not run. |
| T-12 Administrative misuse | FR-11; SR-03, SR-08, SR-10, SR-12 | Restrict management actions and audit them. | No administration APIs; local CLI provisions accounts only in local databases. | ST-12 proposed; not run. |
| T-13 Test isolation/synthetic data | SR-11, SR-14 | Local-only DB target, synthetic fixtures, isolated test credentials. | Compose binds ports to loopback; app and migrations reject remote DB hosts; CLI uses local DB names. No isolated security-test profile or isolation test exists. | ST-13 proposed; not run. |

This table does not claim full coverage of OWASP Agentic risks or validated
effectiveness of implemented controls.
