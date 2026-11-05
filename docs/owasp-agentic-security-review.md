# Final application and OWASP Agentic Security Review

**Review date:** 2026-11-05  
**Scope:** Current P3 implementation and automated tests, including Phase 3.5
mock-provider preparation. No live provider request was made.  
**Reference:** [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/)

This is an implementation-focused review, not a certification or penetration
test. OWASP describes the framework as a starting point for agentic-system
risk reduction. The table below records the degree of evidence in this
semester-project application, rather than claiming that a category is
eliminated.

## OWASP Agentic Top 10 coverage

| Risk | Current controls and evidence | Assessment and remaining gap |
|---|---|---|
| ASI01 Agent Goal Hijack | Fixed server instructions; retrieved content treated as data; backend owns identity and authorization; tool allow-list; mock direct/indirect injection tests in `tests/test_assistant.py`; synthetic browser interaction tests. | **Partial.** Application guardrails are tested with a mock provider. No live model robustness evaluation has been authorized or run, and mock results cannot establish resistance to goal hijacking. |
| ASI02 Tool Misuse and Exploitation | Typed Pydantic request/tool schemas, explicit tool dispatch, bounded tool/result/input/output counts, read-only retrieval tools plus one pending-access-request proposal tool, no arbitrary SQL/shell/file/code tool, CSRF and server authorization; malformed, unknown, write-tool, budget, replay, approval, and fault tests. | **Strong application-boundary coverage; not a guarantee against model behavior.** A provider-level red-team evaluation and production infrastructure tests remain outstanding. |
| ASI03 Identity and Privilege Abuse | Server-derived `CurrentUser`, DB-derived roles/permissions, SQL-level ticket/document scoping, approver permission recheck at execution, requester and target revalidation; employee/support/admin/approver permission tests, forged IDs, cross-owner and document tests. | **Strong application authorization coverage.** PostgreSQL uses one runtime/migration owner role for this local app; audit table writes are not protected from that owner. External identity provider behavior and production role separation are unverified. |
| ASI04 Agentic Supply Chain Vulnerabilities | Dependencies are declared; provider SDK retries are disabled and live API is opt-in. | **Partial / weak.** No automated dependency vulnerability scan, lockfile/SBOM, provenance verification, or release-time dependency review was verified. Add these before deployment outside the course environment. |
| ASI05 Unexpected Code Execution | No code interpreter, shell, filesystem, arbitrary SQL, or general-purpose execution tool is registered. Tool dispatcher is explicitly allow-listed; negative tool tests are present. | **Low exposure, partial evidence.** No independent static analysis or runtime sandbox assessment was performed. Application dependencies and deployment host remain part of the attack surface. |
| ASI06 Memory and Context Poisoning | Assistant is stateless between turns; only one current-turn request and authorized results enter context; retrieved ticket/document text is treated as untrusted; mock injection tests. | **Partial.** No persistent agent memory exists to poison. Current-turn indirect injection tests do not establish robustness across every content format or live model behavior. |
| ASI07 Insecure Inter-Agent Communication | The current design uses one synchronous assistant and no agent-to-agent protocol or delegation. | **Not applicable to current architecture.** Reassess if agents, external orchestrators, or delegated execution are introduced. |
| ASI08 Cascading Failures | Per-call timeout, no SDK retries, bounded Responses rounds/tool calls, provider/database failures fail closed, cumulative request-size budget, and shared PostgreSQL rate limiting; mock timeout and concurrency tests. | **Partial.** No load test, circuit breaker, queue isolation, provider outage exercise, or multi-instance deployment test was performed. A fixed-window limiter can allow up to ten requests near adjacent window boundaries. |
| ASI09 Human-Agent Trust Exploitation | Approval UI presents requester, action, document target, justification and expiry; exact action is digest-bound; requester cannot self-approve; approver authority, request/approval expiry, requester rights, document existence and replay are checked; browser flow test. | **Partial.** One temporary synthetic-document grant is covered. No usability study, social-engineering evaluation, broader action approval matrix, or independent audit of human decision quality was performed. |
| ASI10 Rogue Agents | No persistent autonomy, background agent, self-modifying agent, multi-agent delegation, or autonomous write tool; all provider tool calls return to backend validation. | **Low exposure / not directly exercised.** This architecture materially narrows the category, but no long-running autonomous-agent containment test exists because no such capability is implemented. |

## AAU/project requirement status

The project requirement and acceptance criterion source is
[`REQUIREMENTS-THREAT-MODEL.md`](REQUIREMENTS-THREAT-MODEL.md). The present
suite provides automated evidence for the following local prototype scope:

| Requirement | Evidence in current repository | Status / limit |
|---|---|---|
| FR-01 Authentication | `tests/test_authentication.py`, protected-route tests, browser sign-in. | Tested for local session implementation. |
| FR-02 Ticket creation and validation | Phase 1 ticket/CSRF validation tests. | Tested with synthetic database fixtures. |
| FR-03 Ticket scope and comments | `tests/test_ticket_authorization.py`. | Employee ownership, support scope, administrator read-only and denial covered. |
| FR-04 Disabled status changes | `test_status_route_uses_ticket_id_from_path_and_checks_csrf_before_disabled_response`; role matrix test. | Remains intentionally disabled. |
| FR-05 Assistant answers from authorized evidence | Assistant mock-provider tests and authorized retrieval tests. | Application flow covered with mocks. Live answer quality/source accuracy is unverified. |
| FR-06 Typed constrained tools | Assistant tool schema, malformed/unknown/write tool and limits tests. | Application boundary tested; no arbitrary tool execution is implemented. |
| FR-07 Access request | Approval API tests and Playwright requester flow. | One fixed temporary synthetic-document access request is implemented. |
| FR-08 Human review | Approval API and browser tests; expiry, digest, no-self-approval, replay/other-user, and lost-approver-authority tests. | Covered for one fixed action only. It is not a general approval engine. |
| FR-09 Audit | Audit write/failure tests and permission-gated review tests; browser review flow. | Application audit works; database owner can alter rows; retention is unresolved. |
| FR-10 Safe outcomes | Validation, authorization, provider/database failure, approval state, and audit failure tests. | Covered for exercised local routes; no exhaustive fault injection across every infrastructure dependency. |
| FR-11 Synthetic account administration | `tests/test_account_administration.py`. | Synthetic-only, self-change restrictions and attribution tested. |
| SR-01–SR-15 | Authentication, authorization, retrieval, tools, prompt injection mocks, approvals, audit, failure, synthetic-data, and frontend tests listed above. | The local application controls are tested to varying depth. Provider-level security, external IAM, infrastructure, deployment secrets, and production database roles are not verified. |

## Database audit integrity finding

In the isolated `p3_test` instance, the configured `p3_test_app` connection
is a non-superuser without `CREATEROLE`/`CREATEDB`, but it owns the database
and the `security_audit_events` table and has UPDATE and DELETE privileges on
that table. The application has no audit update/delete API and no helper for
those writes; these are application-level safeguards only. A compromised
runtime credential or database owner can still alter or remove audit rows.

The current role cannot create a separate owner role or safely revoke the
owner's inherent control. Stronger database protection requires a DBA-run
provisioning change: a separate non-login owner for audit data and a narrowly
scoped insert routine, with the web runtime denied direct update/delete and
table ownership. A simple second connection with a more privileged writer
would increase credential exposure and does not by itself ensure atomicity
between business operations and audit events. Design and test this separately
before any deployment requiring tamper resistance. Do not apply this change
through the test migration wrapper or to a development/production database.

## Shared assistant rate limit

The previous process-local counter was replaced with an atomic PostgreSQL
upsert against `assistant_rate_limit_windows` (migration
`20261105_0007_shared_assistant_rate_limit`). It allows five assistant turns
per authenticated user in each UTC-aligned 60-second fixed window and stores
at most one counter row per user. The concurrency test submits twelve
simultaneous limiter decisions and verifies exactly five are allowed. This is
shared by application processes using the same database and fails closed if
PostgreSQL is unavailable. It is an abuse control, not a provider-token or
spend cap. Fixed-window boundary bursts remain possible (up to ten in the
seconds around adjacent windows); a rolling window/token bucket would tighten
that behavior at additional database complexity.

## Approval integrity review

The execution transaction locks the request row, verifies the request is
approved and not expired, verifies the approval has not expired, checks the
requester is the caller, rechecks the approver's active account and current
review permission, recalculates the action digest, checks current requester
permissions and target existence, then atomically writes the grant, unique
execution, status transition, and audit event. Database uniqueness and row
locking prevent a second execution. Tests cover self-approval, unapproved and
other-user execution, replay, approval expiry, request expiry despite fresh
approval, and loss of approver authority after approval. This workflow is
limited to one fixed document-grant action; it is not a general policy engine.

## Browser interaction testing

`tests/test_browser_interactions.py` uses Playwright Python with locally
installed Chrome/Edge or `P3_CHROME_EXECUTABLE`. It starts the existing FastAPI
application on a loopback ephemeral port and uses only the synthetic fixtures
on `p3_test`. It verifies the request/review/execute/retrieval/audit UI flow,
role-gated navigation and unauthorized hash routing, live-assistant-offline
presentation, and that HTML/JavaScript document content is rendered as text.
When no local browser binary is available the browser tests are skipped; CI
must supply one and treat a skip as a readiness gap.

