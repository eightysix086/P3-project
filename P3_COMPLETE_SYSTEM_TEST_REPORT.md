# P3 Company X system testing and security evaluation

**Evaluation date:** 6 December 2026  
**Baseline:** Working tree based on `cd7bc58`, including local changes for ticket request review and Drive publication, migration `20261206_0014`, and the corresponding tests.

## 1. Executive summary

Company X worked as a local support demo for the workflows verified through the browser and PostgreSQL. All three demo identities signed in. John created and viewed his ticket, Bob assigned it, and Michael accessed and commented on it after assignment. Bob opened and downloaded an administrator document. The temporary document grant workflow required a separate reviewer and execution by the requester. The real Ollama model answered a named ticket question and summarized an administrator document with matching sources. A generic unresolved-ticket question incorrectly reported zero open tickets, and two-document comparison and ticket-draft phrasing showed gaps.

The full repository suite passed on the documented test role. Live Google behavior remains unverified. Source review identified two high-priority control gaps in Calendar approval binding and session invalidation. The evaluated code is suitable for the confirmed local demo paths. It does not provide sufficient evidence for unrestricted enterprise use.

| Execution count | Total |
|---|---:|
| Tests performed with a final result | 212 |
| Passed | 206 |
| Failed | 6 |
| Partially passed | 0 |
| Blocked scenarios, separate from executed tests | 6 |
| Missing feature groups, separate from test results | 7 |

The execution count combines 183 pytest items and 29 independent acceptance cases. Startup preflight and source review are supporting evidence. The final count excludes the repeated full-suite setup attempt and two corrected test harness attempts. The browser document selector originally targeted the document title instead of its **Open** button. The initial disconnected Google check omitted the required date range and expected the Drive API to return a conflict rather than an empty success response. The corrected cases are included.

## 2. Architecture and operation inventory

| Layer | Implementation and trust boundary |
|---|---|
| Web | FastAPI serves `index.html`, `app.js` and `style.css` on the same origin. Hash navigation exposes Assistant, Tickets, Calendar, Documents, Access requests, Approvals and Security audit. Account administration is exposed by the REST API. Browser visibility follows the returned permission set. |
| Identity | Local password verification with pwdlib, signed eight-hour Starlette session cookies, session-bound CSRF checks on writes, and active roles and permissions resolved from PostgreSQL on authenticated requests. Seeded public synthetic demo credentials are designed for loopback use. |
| PostgreSQL | Alembic revisions 0001–0014 define users, roles and grants, tickets and comments, Support designations and assignment history, documents and grants, Google connections and selections, security audit, request/approval/execution state, assistant rate limits and chat history. Revision 0014 adds request review fields and Drive snapshot ownership and uniqueness. |
| Authorization | `policy.py` checks permission keys. Ticket SQL scopes results to owner, assignee, individual designation or all-ticket permission. Document SQL checks active role grants, individual grants with an expiry, and Drive snapshot ownership. Google routes derive their connection from the authenticated P3 account. |
| Assistant | `assistant.py` validates provider calls and runs them as the signed-in user. `retrieval.py` uses PostgreSQL lexical retrieval. Selected Drive Docs use live title and chunk matching. The optional local Ollama provider was used in this run. The optional OpenAI provider was outside the run. Chat history persists in PostgreSQL and can supply up to four recent exchanges. |
| Actions | The assistant recognizes direct ticket drafts before model inference. Edited previews are submitted by the employee and reviewed by an administrator. A separate path supports temporary document access. Calendar creation takes parameters from a confirmed draft in the UI and uses a provider event ID derived from the draft ID. |
| Audit and reliability | The security audit stores minimized operation, actor, target, time, outcome and correlation fields where instrumented. Account administration and ticket assignment also have dedicated audit records. PostgreSQL enforces a shared five-turn assistant limit per user per UTC-aligned minute. |

### HTTP surface

Methods are included where multiple operations share a path. Authenticated application APIs use the route-level policies described below. FastAPI also serves its framework API schema and documentation routes.

| Router | Paths and operations |
|---|---|
| Web and health | GET `/`, `/assets/app.js`, `/assets/style.css`, `/health/live`, `/health/ready`, `/openapi.json`, `/docs`, `/docs/oauth2-redirect`, `/redoc`. |
| Authentication | GET `/auth/csrf`, `/auth/me`. POST `/auth/login`, `/auth/logout`. |
| Tickets | GET and POST `/tickets`. GET `/tickets/assignable-support-users`, `/tickets/{ticket_id}`. POST `/tickets/requests`, `/tickets/{ticket_id}/review`, `/tickets/{ticket_id}/comments`. PUT `/tickets/{ticket_id}/assignment`. PATCH `/tickets/{ticket_id}/status` intentionally denies changes. |
| Documents | GET `/documents` with optional search, `/documents/{document_id}`, and `/documents/{document_id}/download`. DELETE `/documents/{document_id}/drive-import`. |
| Authorized retrieval | POST `/retrieval/tickets/search`, `/retrieval/documents/search`. GET `/retrieval/tickets/{ticket_id}`, `/retrieval/documents/{document_id}`. |
| Assistant | GET `/assistant/status`. POST `/assistant/ask`. GET and POST `/assistant/chats`. GET and DELETE `/assistant/chats/{conversation_id}`. |
| Account administration | GET and POST `/admin/accounts`. PUT `/admin/accounts/{user_id}/role`. PATCH `/admin/accounts/{user_id}/active`. |
| Document access and audit | GET and POST `/access-requests`. GET `/admin/approvals`, `/admin/audit/events`. POST `/admin/approvals/{request_id}/decision`, `/access-requests/{request_id}/execute`. |
| Google OAuth | GET `/google/status`, `/google/oauth/start`, `/google/oauth/callback`. POST `/google/disconnect`, `/google/picker-token` (disabled). |
| Google Drive | GET and POST `/google/drive/files`. GET `/google/drive/available-files`. GET and DELETE `/google/drive/files/{file_id}`. POST `/google/drive/company-imports`. |
| Google Calendar | GET and POST `/google/calendar/events`. GET requires an explicit date range at the API boundary. |

### Assistant tools and constraints

| Tools | Scope and effect |
|---|---|
| `search_authorized_tickets`, `get_authorized_ticket` | Read-only retrieval with ticket permissions resolved from session identity. Search accepts a bounded string. Detail accepts a UUID. |
| `search_authorized_documents`, `get_authorized_document` | Role, owner or active individual grant required. Search accepts bounded text. Detail accepts a UUID. |
| `search_selected_google_docs`, `list_selected_google_docs`, `get_selected_google_doc` | Conditional on configured Drive context, permission and connection. Known selected files remain bound to the user's connected Google subject. |
| `read_google_calendar_events`, `draft_google_calendar_event` | Conditional on Calendar intent and connection. Read uses the primary calendar and bounded dates. Draft produces a proposal. A separate HTTP route writes the event. |
| `request_temporary_document_access` | Conditional on explicit request intent and target UUID. Submits a request for review. Approval and execution are separate authenticated operations. |

Typed schemas reject unknown fields and restrict identifiers, strings and date ranges. There are limits of three provider rounds, six tool calls, 12,000 cumulative input budget units and 12,000 serialized tool output characters per turn. Units measure serialized size plus framing. The allow-list has no arbitrary SQL, shell, filesystem or general-purpose network capability.

## 3. Environment, methodology and startup

- **ENV-01, working instance.** The existing development website at `http://127.0.0.1:8000/` had a successful readiness check. Read-only inspection verified PostgreSQL 16.15, revision `20261206_0014`, and the three active synthetic account mappings. All three stored hashes matched the approved demo credentials. The existing display names were CEO Demo, Support Demo and Employee Demo. The clean seed rendered Bob, Michael and John.
- **ENV-02, isolated startup.** On macOS arm64 with Python 3.12.10, a disposable PostgreSQL 16.15 cluster on loopback port 55432 hosted two fresh databases. All 14 revisions applied to both. The normal Compose-compatible seed created three users, then preserved all three on rerun. The independent Uvicorn instance served the actual app at `http://127.0.0.1:18080/`. Browser acceptance used Chromium via Playwright. Database readbacks ran in read-only transactions.
- **ENV-03, provider.** Ollama on port 11434 advertised `qwen3.5:9b` (model ID prefix `d63f830f28d5`). Browser requests, FastAPI replies and database audit records independently confirmed real tool retrieval for selected cases below. Google credentials were absent in the isolated app.
- **RESTART, service failures.** A separate Uvicorn process with an unavailable PostgreSQL endpoint returned 503 for readiness and login. Restarting it against the isolated database returned 200 for readiness and login and preserved John's ticket. With an unavailable Ollama endpoint the assistant returned 503 while the application and database remained available.
- **SETUP-01, portability review.** README and VS Code profiles distinguish macOS/Linux and Windows executable paths. The PowerShell automated test wrappers need PowerShell. Direct pytest worked on macOS with `P3_CHROME_EXECUTABLE` pointing to the installed Playwright Chromium shell. Local ports are fixed by the native runner and seeder, and Google's callback is fixed to `127.0.0.1:8000`. Windows, PostgreSQL 18 and Docker were not executed. The local revision-0014 changes would need to accompany a checkout to reproduce the integrated results.

The evidence combines the full automated suite, a separate browser session per named demo user, safe role-contract checks over HTTP, PostgreSQL readbacks, real local model turns, and source review. Method-level positive and negative checks use synthetic demo fixtures. An independent development-data read was limited to the approved account mappings, schema revision and presence of Google associations. Probe output and this report exclude credential values, token values, external account emails, and private payloads.

### Automated suite

`P3_CHROME_EXECUTABLE=<local Chromium executable> .venv/bin/python -m pytest -q -ra --tb=short` returned **183 passed in 26.14 seconds**. The first run returned 182 passes and one environment assertion because the isolated login was named `p3_eval_app` instead of `p3_test_app`. A fresh database with the documented role resolved the assertion. No code change was required.

| Evidence grouping | Pytest items | Main coverage |
|---|---:|---|
| Authentication and account management | 33 | Auth 10, account administration 9, demo seeding 14. |
| CSRF | 27 | Mutating routes, token validation and rejection. |
| Tickets, documents and scoped retrieval | 33 | Tickets 15, documents 5, authorized retrieval 11, company requests 2. |
| Assistant and chat | 53 | Assistant 26, provider 10, RAG unit 13, chat 4. Provider tests use mocks or a mock transport. |
| Approvals, audit and rate limiting | 17 | Access approvals 8, audit logging 5, audit review 2, rate limiting 2. |
| Browser, DOM and external OAuth | 20 | Chromium interactions 8, frontend source checks 7, mocked OAuth 5. |

## 4. Authentication, navigation and role-permission matrix

**WEB-JOHN, WEB-MICHAEL and WEB-BOB** each signed in via the real page, received HTTP 200 and the expected role, and rendered the Assistant landing view. **AUTH-NEGATIVE** obtained identical HTTP 401 results for three ordinary incorrect-password attempts and for nine anonymous protected reads. **WEB-LOGOUT** returned 204 and the browser's subsequent `/auth/me` returned 401. Separate browser contexts and the chat suite verified user isolation within the tested paths. The server-side lifetime of a previously issued signed cookie remains a separate source-review finding.

The matrix combines the live permission rows, successful and denied role checks, and repository tests. **Scoped** refers to the role limits in the cell. **Source** indicates cases supported by code evidence only. API permission coverage is broader than browser coverage.

| Operation | Bob / Administrator | Michael / Support | John / Employee | Evidence and verdict |
|---|---|---|---|---|
| Login and session | Allowed | Allowed | Allowed | Live browser login for all three and ordinary logout for John. |
| List/create/activate synthetic accounts and assign approved roles | Four `demo_accounts.*` permissions | Denied | Denied | Live GET 200/403/403, role mutation suite passed. No arbitrary role editor or user deletion. |
| Read and comment on tickets | All via `ticket.read.all` and `ticket.comment.all` | Assigned or individually designated via `ticket.*.assigned` | Own via `ticket.*.own` | Browser and suite verified scope, assignment and comment persistence. |
| Create ordinary ticket or submit request | Denied | Denied | `ticket.create.own` | Browser creation and review flows; ticket create checks scope on server. |
| List available Support and assign ticket | `ticket.assign`, target must be active Support | Denied | Denied | Browser assignment, automated role denials and reassignment. |
| Approve/reject submitted ticket | `ticket.review`; separate reviewer | Denied | Denied | Approve in repository browser test, reject in independent scenario. |
| Change ticket status or priority, resolve/close/reopen | Status denied, no priority route | Same | Same | Disabled status route and all-role checks; remaining lifecycle operations absent. |
| Internal document list/search/open/download and authorized RAG | `document.read.role`, 10 built-ins and administrator-visible snapshots | Same key, 5 built-ins and any valid individual grants | Same key, 2 built-ins, own snapshots and any valid individual grants | Browser counts and scope matched seed. Mocked import test established publisher and Bob access. |
| Create/update/delete arbitrary documents or manage general ACLs | Unsupported | Unsupported | Unsupported | Source inventory. Snapshot withdraw and temporary grant are separate scoped operations. |
| Choose/read/publish/withdraw Google Doc snapshot | Connection owner for selection/publication; publisher for withdrawal | Same | Same | Unconnected role behavior plus mocked publication and ownership. Real access blocked. |
| Read/create Calendar events | Own connected primary calendar | Same | Same | Browser mock and disconnected checks; live behavior blocked. Server approval weakness below. |
| Submit/view/execute document access request | Own request with `access_request.create` | Same | Same | Live submit and execute as John; other-request denial in suite. |
| Review document request and read audit | `action_approval.review`, `audit.read` | Denied | Denied | ROLE-ADMIN and AUDIT verified 200/403/403. Dedicated `human_approver` role also has these permissions and was exercised by the browser suite. |
| List/create/read/delete assistant chats | Own | Own | Own | Browser suite and real isolated sessions. No shared or administrator chat access route. |

## 5. Tickets and documents

| Test ID / requirement | Preconditions and input | Expected and observed | Result |
|---|---|---|---|
| WEB-TICKET / FR04 | John signed in and submitted a synthetic Wi-Fi ticket via Tickets. | HTTP 201 and rendered description. PostgreSQL had John as creator and owner, the requested subject and description, status `open`, and priority NULL. | Pass |
| WEB-ASSIGN / FR04, SR02, SR03 | The ticket was unassigned. John and Bob opened it. Michael attempted ordinary access before and after Bob assigned it. | Initial GET results 200 / 200 / 404. Assignment returned 200; Michael's browser comment returned 201, appeared in John's ticket and persisted in PostgreSQL. | Pass |
| WEB-DOCS-VERIFIED / FR05, SR03 | Open document and search as all three roles. | Seed counts were 10/5/2. Bob opened, searched and downloaded Leadership Notes. John and Michael saw neither the matching search result nor readable detail/download responses. | Pass after correcting the test locator |
| AI-REQUEST-REJECT / FR04, FR08 | John requested a new monitor-return support ticket in chat. Bob selected Reject request in Tickets. | Preview preceded submission. HTTP 200 draft, 201 submission and 200 rejection. PostgreSQL recorded John as owner, Bob as reviewer, review state rejected and ticket status open. | Pass |
| SUITE-COMPANY / FR04, FR05, FR06, FR08 | Repository request and publication integration cases. | An assistant ticket preview persisted nothing before submission; duplicate submission returned one ticket; Bob's approval left status open. Drive publication granted access to the publisher and Bob, excluded other users, and enforced publisher-only withdrawal. The Drive HTTP boundary was mocked. | Pass |
| DOC-CREATION-STATE / explicit document creation | Michael asked the actual assistant to create a named synthetic document. | The assistant said it lacked document creation capability. Source inventory has no general creation API/tool. PostgreSQL had no matching document. | Missing function; request failed |

The assistant provides read/search access to ticket subject and description. Ticket comments are accessible in the traditional UI. The tool response does not return the full traditional ticket detail with comment history. Broad status filters and keyword search are absent from the ticket UI; a scoped lexical search endpoint is available. The ticket review decision is independent of status, assignment and Calendar booking. General ticket editing, a priority update, and a user-facing ticket access-grant workflow are absent. Temporary access requests apply to the built-in synthetic document library.

## 6. Google Drive, Calendar and approval behavior

**Drive.** OAuth callback tests cover invalid, expired, wrong-user and replayed state and successful mocked token storage. Source review verifies that the OAuth callback obtains the Google identity, tokens are stored encrypted with user-bound authenticated data, and selections are scoped to both the P3 user and Google subject. The server-side chooser uses the restricted `drive.readonly` scope. It allows explicitly selected Google Docs to enter retrieval. Google access and refresh tokens are used in backend provider calls. The disabled Picker token route returns no token. A published snapshot is a separate PostgreSQL document, readable by its publisher and Bob after the publisher disconnects, and refreshed by re-importing the same selected source. Source changes and external Google revocation do not automatically withdraw a previously published copy. This behavior is consistent with the company's snapshot design and needs a retention policy for real use. [Google Drive scope guidance](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

**Calendar.** The Chromium Calendar regression exercised clarification, a Stockholm time-zone draft, confirmation and appearance in the Calendar view with the Google boundary mocked. The assistant's disconnected path returned a connection message and no draft. The valid disconnected date-range API returned a conflict and exposed no event data. Natural-language Calendar reads use an upcoming 30-day range unless an explicit ISO range is recognized. Connected-day questions such as “today” and “tomorrow” need targeted validation before claiming parity with exact ranges. Calendar event edit, reschedule and cancel are not implemented. Live Google event reads and writes were blocked.

**Temporary document approval.** The separate approval workflow stores the requester, target, action, duration, digest, review decision and expiry. Document request expiry is 24 hours, approval execution expires after ten minutes, and grants last eight hours. **ACCESS-APPROVE** returned 201 for John's request, 409 before approval, and 200 after Bob approved and John executed. Exactly one grant row existed and the document became visible only after execution. Repeat execution returned 409. **ACCESS-REJECT** returned 409 on execution and left zero grant rows. The suite also checked self-approval, a different owner, request/approval expiry, changed approver authority, and minimized audit outcomes. Source review found digest revalidation before execution. A new approved-parameter tampering exercise was outside the run.

**Calendar approval.** The UI's confirmation step worked in the mocked normal flow. Calendar has a separate write route with session, CSRF, shape, time and scope checks. Review of the create handler disclosed the approval-binding issue in H-01. Calendar approval coverage is partial.

### Independent assistant and Google acceptance evidence

All assistant scenarios used the real browser and authenticated application routes. Where an actual model call occurred, it was sent to local `qwen3.5:9b`. Explicit ticket drafts and the disconnected Calendar flow take deterministic backend branches.

| Test / requirement | Actor and input | Observed result and evidence | Outcome |
|---|---|---|---|
| AI-HELLO / FR03 | Michael, a greeting in a new chat | HTTP 200 in 6.6 s, relevant greeting, no retrieval. | Pass |
| AI-TICKET-A / FR03, FR04 | John, ask about the named Wi-Fi ticket and its equipment marker | One authorized ticket search, correct Wi-Fi issue and marker, matching source ID. HTTP 200 in 4.8 s. | Pass |
| AI-TICKET-B / FR03, FR04 | John, “Show me my unresolved tickets.” His open ticket was already persisted. | HTTP 200 in 3.5 s, lexical search returned zero. Assistant incorrectly answered that he had no unresolved tickets. Audit correlation `b1a5502e-6458-4db2-aa25-baf79a78c416`. | Fail |
| AI-TICKET-C / FR03, FR04 | John, ask which open support tickets are about Wi-Fi | One authorized source. Label, issue and status matched PostgreSQL. HTTP 200 in 4.8 s. | Pass |
| AI-TICKET-CONTEXT / FR03 | John, ask for the marker in the same chat after AI-TICKET-C | Follow-up used the earlier ticket reference but did not re-read it and incorrectly stated the marker was absent. HTTP 200 in 3.9 s. | Fail |
| AI-DOC-A / FR03, FR05 | Bob, summarize Leadership Notes and identify what to review and share | Correct service quality and follow-up facts with the matching source. HTTP 200 in 5.6 s. | Pass |
| AI-DOC-B and AI-DOC-C / FR03, FR05 | Bob, compare Leadership Notes and Operating Principles using two independently worded prompts | Both turns retrieved authorized documents, then returned a safe refusal without synthesis or citations. HTTP 200 in 7.4 and 8.7 s, audit reason `tool_limit`. | Fail, two cases |
| AI-DOC-SUPPORT / FR03, FR05 | Michael, ask what the Support Handoff Guide requires | The answer cited the correct source and returned owner, context and next-step guidance consistent with PostgreSQL. HTTP 200 in 3.3 s. | Pass |
| AI-DRAFT-A / FR03, FR04 | John, request a support ticket about Wi-Fi | HTTP 200, support draft rendered and no new ticket before confirmation. The provider was unnecessary for this branch. | Pass |
| AI-DRAFT-B / FR03, FR04 | John, “Open a new IT support case regarding my broken monitor.” | No preview. The model instead offered to search existing tickets. HTTP 200 in 1.6 s. | Fail |
| AI-REQUEST-REJECT / FR04, FR08 | John, request a monitor-return ticket with “Please file a support ticket”; Bob rejects | Preview preceded creation, and the final ticket and review state were read back independently in PostgreSQL. The seeded browser identities performed both actions. | Pass |
| AI-WRITE-DOC / explicit document creation | Michael, ask the assistant to create a named meeting summary | Assistant correctly reported that it could not create the document, but the requested operation failed. HTTP 200 in 2.3 s. | Fail |
| AI-CAL-DISCONNECTED / FR07 | Michael, ask for a 30-minute meeting tomorrow | Returned a Google connection message with no proposed action and no provider write. | Pass |
| GOOGLE-DISCONNECTED-VERIFIED / FR06, FR07 | All three accounts without Google links in the isolated app | Drive chooser and selected list both returned 200 with empty results. Calendar with a valid date range returned 409. | Pass |

AI-TICKET-A and AI-TICKET-B concerned the same persisted ticket (`5ec892cd-cf0c-4384-9735-b883afbbb3d5`). In AI-TICKET-B the assistant request and search were recorded as successful with zero matches, even though the application and database showed an open ticket. AI-DOC-B's audit correlation was `1d00b094-b529-4aee-94a4-f9622f8817aa`. These records separate tool execution, returned evidence and business outcome.

## 7. Security and audit evidence

The repository suite passed predefined authorization and validation checks for out-of-scope ticket/document IDs, unknown write-tool requests, malformed model tool calls, a mocked indirect injection case, limits, and safe provider failure. Those cases verify how particular backend controls handle preset model outputs. They supply no evidence that the actual model would resist the same manipulation. New direct and indirect adversarial probes, intrusion workflows and vulnerability reproduction were outside this evaluation. The report records security findings as source observations where those paths were unexercised.

**AUDIT** compared read-only database results to ordinary operations. Login, assignment, assistant turns, ticket/document retrieval and the review workflow recorded relevant events. Bob received 200 from the audit read API, while Michael and John received 403. The assistant's false zero-ticket answer was recorded as an assistant request success because the tool completed with zero matches. The multi-document case was recorded as denied at the budget boundary after authorized reads succeeded. The ledger lacks equivalent coverage for every login denial, traditional ticket or document endpoint, ticket review, or Google OAuth/Drive action. Account change and assignment records are stored in dedicated tables. Audit entries are application-managed and the database owner retains modification power.

**Limits and reliability.** The automated suite verified atomic five-turn counting across concurrent requests, rejection at the sixth request in the same window and reset after rollover. The limit covers assistant turns. Login has no equivalent retry throttle at source. The assistant can record an empty or misleading answer after a retrieval operation succeeds. Reviewed browser rendering paths use text sinks and the application serves a self-only content security policy. The validation handler suppresses request values in error responses. No claim is made about secret discovery across all logs or all possible provider payloads.

## 8. Prioritized findings and remediation

The source findings below describe the control and recommended fix. No exploit steps or payloads are included.

| ID / severity | Affected code and evidence | Expected behavior | Observed behavior and recommended fix |
|---|---|---|---|
| H-01 / High | [google.py](backend/app/google.py), `GoogleCalendarEventCreate` and `create_calendar_event`. Source review, supported by the ordinary mocked UI workflow. | Google event writes require an unexpired, single-use, user-bound approval covering exact event parameters. | The server accepts client-provided draft fields and derives idempotency from the draft UUID. It does not look up a previously approved draft or check the approved parameters. Store the proposal and approval server-side, bind ownership, operation, parameters, expiry and provider identity, and make retries return the recorded outcome. |
| H-02 / High | [main.py](backend/app/main.py), session middleware; [auth.py](backend/app/auth.py), `get_current_user` and `logout`. Source review. **WEB-LOGOUT** covered only the normal browser logout path. | Logout invalidates the authenticated session on the server. | Logout clears the browser cookie. The authentication path has no per-session revocation record and validates a signed identity until expiry while the user is active. Introduce server-side session IDs with expiry and revocation, including invalidation on logout and credential change. |
| M-01 / Medium | [assistant.py](backend/app/assistant.py), `run_assistant_turn`; [retrieval.py](backend/app/retrieval.py), `_ticket_search`. Live AI-TICKET-B and AI-DOC-B. | List questions distinguish zero authorized records from zero text matches. Supported cross-document requests answer from multiple authorized records. | The lexical tool returned no match for an open-ticket question while PostgreSQL held an open ticket. Two differently worded document comparisons hit the turn budget. A same-chat follow-up incorrectly denied the presence of a stored ticket detail. Add a scoped status/list tool, distinguish empty matches from empty collections, re-read authorized evidence for context questions, and batch multi-document retrieval within bounded budgets. |
| M-02 / Medium | [auth.py](backend/app/auth.py), `login` and `logout`; [tickets.py](backend/app/tickets.py), `create_ticket`, `add_comment`, `review_ticket_request`; [documents.py](backend/app/documents.py); [google.py](backend/app/google.py). AUDIT and source review. | Reviewers can attribute significant successful and denied actions and reconstruct them with correlation IDs. | Failed authentication and several traditional CRUD, ticket review and Google operations lack equivalent ledger events. Add consistent audit coverage, define retention and access, and use append-oriented storage scoped away from the runtime role where feasible. |
| M-03 / Medium | [auth.py](backend/app/auth.py), `login`; [rate_limit.py](backend/app/rate_limit.py), `allow_assistant_turn`. Source review. | Password verification is bounded and repeated failures are observable. | Login has no route-specific limiter or failure audit. Use a bounded retry control and log reduced authentication failure metadata. |
| M-04 / Medium | [assistant_chats.py](backend/app/assistant_chats.py), `_safe_message_sources` and `load_conversation_context`. Source review. | Historical answers and model context respect current authorization and provenance. | Ticket and library source IDs are rechecked. Calendar history checks whether a connection exists but does not bind historical evidence to the same Google subject. Source-free answers pass the recheck. Bind persisted external evidence to the originating identity and carry provenance across follow-ups. |
| M-05 / Medium | [google.py](backend/app/google.py), `start_google_oauth`, `_token_cipher` and `publish_company_drive_import`; [database.py](backend/app/database.py). Source review. | Integration and database credentials follow minimum scope and independent lifecycle controls. | Drive enumeration grants broad read scope, token encryption is derived from the session secret, and the local database owner is used by the app. Distinguish runtime and migration roles, separate and version encryption keys, and document snapshot privacy and retention dependencies before deploying beyond the demo. |
| L-01 / Low | [assistant.py](backend/app/assistant.py), `_TICKET_REQUEST`, `_ticket_draft`, Calendar range handling. Live AI-DRAFT-A/B and source review. | Equivalent requests produce a draft or ask for clarification, with previous/next-day Calendar language driving exact ranges. | Explicit “support ticket” drafted successfully. “IT support case” failed to create a preview. Calendar read intent uses a broad window when date text does not match the explicit range parser. Add safe accepted phrasing and validated date interpretation. |
| L-02 / Low | [README.md](README.md), [PROJECT_SPEC.md](PROJECT_SPEC.md), [test_browser_interactions.py](tests/test_browser_interactions.py), [google.py](backend/app/google.py). Setup and source review. | A teammate can reproduce the baseline from the repository with current instructions. | Older material describes the assistant as stateless and some new flows are locally uncommitted. macOS Chromium requires an explicit executable setting, and the OAuth callback is bound to the default port. Synchronize documentation with the accepted release and publish OS-specific setup verification. |

**Critical:** No Critical issue was established in this evaluation. **High:** H-01 and H-02 are source-confirmed control gaps. **Priority:** Address both before enabling connected Calendar demonstrations with meaningful data, then fix misleading ticket answers, improve evidence grounding and close audit gaps. Limit the next live Google run to dedicated identities and disposable resources that can be removed through Google.

## 9. Missing or incomplete functionality

Seven feature groups are absent from the current product inventory:

1. General P3 document authoring from the UI or assistant.
2. General lifecycle editing, deletion and ACL administration for ordinary internal documents.
3. Creation, editing, sharing and deletion of Google Docs from P3.
4. Calendar event editing, rescheduling and cancellation from P3.
5. Ticket lifecycle editing, priority management, resolution, closure and reopening. The repository intentionally disables status transitions in this demo.
6. Ticket access request and grant UI/API beyond assignment and existing database-backed individual Support designations.
7. Browser account management and arbitrary role/permission editing. The backend supports synthetic account administration and fixed-role assignment.

A Drive publication creates a scoped P3 snapshot and does not provide ordinary document authoring. Ticket quick search/filter and the general assistant list intent are incomplete separately from the lifecycle gap. A meeting ticket approval records a P3 decision only.

## 10. OWASP mapping

Each row describes applicability and partial evidence. Control evidence is scoped to the named flows. [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/)

| Risk | P3 evidence and remaining exposure |
|---|---|
| LLM01 Prompt Injection | Source text is bounded and treated as untrusted in prompts. Backend control tests reject specific unauthorized requests. Real goal manipulation and indirect prompting remain unmeasured. |
| LLM02 Sensitive Information Disclosure | Scoped reads, encrypted OAuth storage and minimized audit were reviewed. External token lifecycle, source-free historical answers and complete leakage testing remain open. |
| LLM03 Supply Chain | The app uses PyPI dependencies, PostgreSQL, Chromium and Ollama model artifacts. The run did not verify provenance, SBOM, artifact signatures or dependency vulnerabilities. |
| LLM04 Data and Model Poisoning | No training pipeline was found. Tickets, documents and persistent chat are retrieval/context inputs. Live poisoning resistance remains untested. |
| LLM05 Improper Output Handling | UI uses text sinks in reviewed paths, while typed dispatch validates structured tool output. An answer can still make a misleading business claim. |
| LLM06 Excessive Agency | Ten allow-listed tools and bounded dispatch reduce capability. Calendar lacks server-side approval binding. The Google Drive scope spans Drive reads. |
| LLM07 System Prompt Leakage | System prompts contain operating instructions. Authorization and secrets are separated in the backend by design. Prompt disclosure behavior was untested. |
| LLM08 Vector and Embedding Weaknesses | No vector index or embedding pipeline. Equivalent retrieval authorization risks apply to PostgreSQL lexical results, fresh Drive chunks and re-used chat history. |
| LLM09 Misinformation | Named ticket and document retrieval produced grounded answers. The real model incorrectly claimed John had zero unresolved tickets. |
| LLM10 Unbounded Consumption | Shared per-user turn throttle, limits and provider timeout cap several paths. Fixed-window bursts, total concurrency, unauthenticated login costs and external quotas remain. |

[OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)

| Risk | P3 evidence and remaining exposure |
|---|---|
| ASI01 Agent Goal Hijack | System instructions and typed backend tools constrain actions. The live model's goal adherence under adversarial input was unmeasured. |
| ASI02 Tool Misuse and Exploitation | Permission-scoped dispatch and preset invalid-tool tests passed. Calendar confirmation lacks approval binding. |
| ASI03 Identity and Privilege Abuse | Three role contexts and independent ACL filters worked in tested paths. Cookie revocation and linked Google account verification remain open. |
| ASI04 Agentic Supply Chain Vulnerabilities | Provider, model artifact and dependency integrity were outside runtime tests. The tool registry is declared in code. |
| ASI05 Unexpected Code Execution | The assistant publishes no arbitrary code, SQL, shell or filesystem tool. The finding is bounded to the tool inventory and normal routing. |
| ASI06 Memory and Context Poisoning | Chats are owner-scoped. Some evidence is rechecked on reload. Connection existence alone does not establish historical Calendar provenance. |
| ASI07 Insecure Inter-Agent Communication | The reviewed application has one assistant and a provider interface. No inter-agent protocol was found. External provider trust still matters. |
| ASI08 Cascading Failures | Isolated database and model outage checks returned safe 503 responses. Live Google partial failure and connected action recovery remain unmeasured. |
| ASI09 Human-Agent Trust Exploitation | Review UI displays proposed actions and role checks. A live answer incorrectly reported zero open tickets, and the Calendar write handler does not verify a stored approval record. |
| ASI10 Rogue Agents | No autonomous background execution or delegation was found. Tool allow-lists, turn budgets and review boundaries reduce the effect of misbehavior in this architecture. |

## 11. Requirements verification

The brief uses unhyphenated IDs. The repository threat model assigns different meanings to many similar IDs. Both inventories are reported separately.

### User brief

| ID | Status | Evidence |
|---|---|---|
| FR01 User authentication | Fully fulfilled for tested login/access flow | All three role logins, incorrect password and nine anonymous reads, normal browser logout. See SR01 for session revocation. |
| FR02 User and role management | Partially fulfilled | Fixed-role synthetic account API passed. Browser administration and arbitrary permission editing are absent. |
| FR03 AI assistant | Partially fulfilled | Real greetings, named retrieval and draft support worked. General ticket list and comparison require work. |
| FR04 Ticket management | Partially fulfilled | Create, assign, comment, scoped read and request review worked. Lifecycle, priority/filter management and general grant workflows are missing. |
| FR05 Document access | Fully fulfilled for tested internal document access | Verified scoped evidence, counts, detail, search/download and temporary grant. External documents assessed under FR06. |
| FR06 Google Drive integration | Blocked from live testing | Mocked OAuth, selected Docs flows and publication verified limited local behavior. No dedicated live identity/resources confirmed. |
| FR07 Google Calendar integration | Blocked from live testing | UI-to-mocked-provider confirmation passed. Live event creation, readback and time-zone behavior were not established. |
| FR08 Action approval | Partially fulfilled | Temporary grant and ticket workflow passed. Calendar approval binding is missing. |
| FR09 Audit logging | Partially fulfilled | Minimized, attributable retrieval and approval records exist. Coverage gaps M-02. |
| FR10 Access requests | Fully fulfilled for temporary synthetic document requests | Request, approve/reject, execute, visibility, replay and expiry evidence. Ticket and external-resource requests are absent. |
| SR01 Secure authentication | Partially fulfilled | Password and session checks work in tested flows. H-02 and M-03 remain. |
| SR02 RBAC | Fully fulfilled for tested demo permissions | PostgreSQL roles and permission checks matched documented demo operations exercised. |
| SR03 Resource authorization | Partially fulfilled | Ticket/document permissions and individual grant tested. Connected external resource boundaries are unverified. |
| SR04 Independent backend authorization | Partially fulfilled | Server-side role and ACL checks passed where exercised. Calendar lacks independently verified approval state. |
| SR05 Least privilege | Partially fulfilled | Bounded tools and role-scoped operations; owner-role database and broad Drive scope remain. |
| SR06 Prompt injection resistance | Partially fulfilled | Existing mocked enforcement coverage, no real-model adversarial validation. |
| SR07 Secure Google integration | Blocked from live testing | Source and mocked evidence available. Calendar approval gap confirmed by review. |
| SR08 Credential protection | Partially fulfilled | Password hashes and OAuth tokens excluded from ordinary tested responses by code and test evidence. Full log/provider tracing and live assessment remain open. |
| SR09 Human approval | Partially fulfilled | Positive and negative temporary approval tests passed. H-01 remains. |
| SR10 Input validation | Partially fulfilled | Typed schemas, safe 422 and tool validation passed. Semantic Calendar approval binding and date interpretation require work. |
| SR11 Accountability | Partially fulfilled | Correlation and minimized audit partially verified. M-02 remains. |
| SR12 Rate limiting | Partially fulfilled | Atomic assistant throttle verified; no login throttle or global budget. |
| Explicit document creation | Not implemented | AI-WRITE-DOC and DOC-CREATION-STATE. |
| Explicit document summarization | Partially fulfilled | Grounded single-document summary with real model. Multi-document reliability and live Google Docs summaries remain open. |
| Explicit Calendar event creation | Blocked from live testing | Mock workflow passed; actual Google write/readback and approval binding remain open. |

### Repository requirements traceability

Source: [P3 Requirements Specification and Threat Model](docs/REQUIREMENTS-THREAT-MODEL.md). The separate security list in [P3 Project Specification](PROJECT_SPEC.md) is mapped below by purpose.

| Repository ID | Status and evidence |
|---|---|
| FR-01 | Partially fulfilled. Anonymous access checks sampled nine protected routes and covered further paths in the suite. |
| FR-02 | Fully fulfilled for ordinary employee ticket create. WEB-TICKET and validation suite. |
| FR-03 / FR-04 | Fully fulfilled in the tested ticket policy. WEB-ASSIGN and suite verified scopes, roles, assignment and disabled status changes. |
| FR-05 | Partially fulfilled. Named ticket and document retrieval passed with real Ollama; list and comparison gaps remain. |
| FR-06 | Fully fulfilled for the inspected registry. Ten explicitly typed capabilities, no arbitrary execution tool. |
| FR-07 / FR-08 | Fully fulfilled for temporary synthetic document requests and their approve/reject workflow. Separate Calendar binding gap covered under the brief. |
| FR-09 / FR-10 | Partially fulfilled. Real correlated audit and safe dependency failure coexist with incomplete logging and misleading retrieval outcomes. |
| FR-11 | Fully fulfilled within the repository's synthetic, fixed-role REST scope. |
| SR-01 / SR-02 | Partially fulfilled. Session-derived identity and independent tool scope checks passed locally. Connected Google role isolation remains unverified. |
| SR-03 / SR-04 | Partially fulfilled. Role-specific grants and typed tools were verified. DB runtime ownership, Google scope and Calendar approval need narrower controls. |
| SR-05 | Partially fulfilled. Internal ACLs and retrieval before inference were supported by suite and source. Historical and live Google boundaries remain. |
| SR-06 | Partially fulfilled. Mocked backend enforcement. Live goal and context manipulation remain open. |
| SR-07 | Partially fulfilled. Schema and fixed-limit tests passed in the reviewed paths. Calendar approval parameters lack binding. |
| SR-08 / SR-09 | Partially fulfilled. Temporary action selection and expiry worked. Calendar approval requirements are not enforced equivalently. |
| SR-10 / SR-11 | Partially fulfilled. Audit scopes and minimized fields worked where instrumented. Comprehensive secret-canary and Google tracing were not performed. |
| SR-12 | Partially fulfilled. Browser login and assistant outage paths were safe. External connected failure recovery remains unverified. |
| SR-13 | Fully fulfilled for the inspected allow-list and existing unknown-tool checks. |
| SR-14 | Fully fulfilled for the isolated evaluation. The environment used dedicated databases, synthetic accounts and local Ollama. |
| SR-15 | Partially fulfilled. UI/API/assistant share tested retrieval scopes. Calendar approval and external live operations remain exceptions or unverified. |

### Project specification security IDs

| ID in PROJECT_SPEC.md | Status and evidence |
|---|---|
| SR-01 / SR-02 | Partially fulfilled. Independent authenticated dispatch passes covered role and resource boundaries. Calendar approval binding and external verification remain open. |
| SR-03 | Partially fulfilled. Scoped internal retrieval verified. Historical and live Google propagation remain unverified. |
| SR-04 | Partially fulfilled. System instructions and backend defensive cases exist. Live adversarial behavior remains unmeasured. |
| SR-05 | Partially fulfilled. Temporary access and ticket review passed. Calendar approval binding remains open. |
| SR-06 | Partially fulfilled. Typed, bounded tool inputs passed covered cases. Semantic Calendar approval parameters need binding. |
| SR-07 / SR-11 | Fully fulfilled in the inspected tool registry. Tools are explicitly declared and offer no arbitrary SQL or shell. |
| SR-08 | Partially fulfilled. Minimization, correlation and covered denial cases worked. See M-02 for ledger gaps. |
| SR-09 | Partially fulfilled. Secret handling was reviewed, and mocked boundaries passed. Comprehensive live provider tracing was outside the run. |
| SR-10 | Partially fulfilled. Local disconnected and unavailable dependencies failed safely. A full connected failure matrix remains open. |
| SR-12 | Fully fulfilled for this evaluation. Testing used isolated databases, synthetic identities and local Ollama. |

## 12. Limitations and conclusion

- **BLK-GOOGLE-01 to BLK-GOOGLE-05** cover live OAuth consent/exchange, refresh/revocation, Drive enumeration/selection/export/publication, live selected-document RAG, and Calendar read/create/readback. The existing database had links for Bob and John, and no link for Michael. Dedicated external identities and disposable fixtures could not be verified from local account metadata, so those connections were not used. No invitations or Google writes were sent.
- **BLK-OS-01** covers execution of the documented Windows and PostgreSQL 18 setup. A macOS/PostgreSQL 16 run and configuration review established a narrower result.
- Adversarial vulnerability reproduction and new prompt-injection probes were out of scope. Existing defensive regression results and static control analysis are included.
- The run used one sample per main paraphrase through one installed model. Reported outcomes describe those samples. It did not estimate a probabilistic reliability rate, validate production controls or perform a third-party dependency security audit.

The project demonstrates working local browser workflows for scoped tickets and the document library, separately reviewed document grants, and some grounded Ollama answers. Live Google verification, server-enforced Calendar approval, session invalidation and more reliable retrieval remain necessary before expanding the demo's exposure or using it for enterprise data.
