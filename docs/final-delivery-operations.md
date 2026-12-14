# Company X operation inventory · 13 December 2026

Read with [§20 of the evaluation](../P3_FINAL_EVALUATION.md#20-final-delivery-check--13-december-2026). **Browser** means the running portal with dedicated accounts in headed Chromium. **Live** means actual Google or Ollama responses. **Suite** means isolated PostgreSQL with synthetic users, including mocked providers where applicable. **Clean** means the separate fresh-install database. A test of denial verifies the denial only.

## Expected and observed behaviour

| Operation and actor | Expected | Result and evidence |
| --- | --- | --- |
| Public site, assets and health | Login and static assets load, readiness checks the database | Clean HTML, CSS and JS 200. Running readiness returned ok. Liveness checked separately. |
| Login, CSRF, identity and logout, all three | Correct role, bad identity denied, logout revokes current session | Browser passed, including anonymous 401 then invalid login and successful switch. Clean login without CSRF got 403. Suite checked inactive users, expiry and independent sessions. |
| Rate limits | Ninth password check per source/name in five minutes and sixth assistant turn per user in 60 seconds rejected | Suite passed both limits and concurrent assistant requests. A six-turn test also got 429 as configured. |
| Synthetic account administration, Bob | List, create, set role and active state within delegated scope | Suite passed admin mutations, attribution, self-change restrictions and non-admin denials. No live role changes. |
| Workspace navigation | Show relevant links only. Scroll and collapse long history | Browser passed all three roles. Suite also switched, deleted and reopened chats and checked narrow screens. |
| Assistant status, ask and history | Bound context and recheck saved evidence | Browser ready, same chat restored on reload. Suite denied another user's chat and redacted revoked sources. Assistant chat list defaults to 50. |
| Ordinary action proposals, all three | Store the exact plan and allow the requester alone to decide | Browser showed pending, refreshed, replaced, executed and declined cards. Suite denied other users and changed parameters. |
| Replacement in a chat | Preserve unchanged fields, supersede the correct original, resolve ambiguity | Browser verified date, time, title and short assent. Suite checked named choices, wrong chat owner and old ticket 409. |
| Approval lifecycle | Expired, repeated or concurrent decisions cannot repeat a write | Suite passed Calendar and Doc races, expiration, changed binding and revocation tests. Live counts in §20. |
| Traditional cases, John | Direct form or approved proposal creates an owned case | Suite direct create passed. Browser generated a relevant printer subject and description, created one case after approval and opened it. |
| Case list, details, assignment and comment | Bob assigns active Support. Michael sees assigned cases and John sees his own | Browser passed with a persisted comment. Suite covered independent designation, reassignment, administrator visibility and denial outside scope. |
| Legacy ticket requests, review and status | Reviewer decides legacy requests. General status edits stay disabled | Suite preserved submit/review and returned 409 for status transitions. This is separate from AI decisions. |
| Ticket and document retrieval tools | Scope search and individual reads before returning records | Suite verified owned, assigned and role-filtered results, unresolved status lookup, limits and negative reads. Human approver lacks retrieval permission. |
| Internal documents | Explicit internal destination saves approved text. Authorized users can list, search, read and download | Browser and SQL matched Bob's title, body and owner. Clean creation also matched. Clean download returned 200. Suite rejected an inaccessible download. |
| Named and recent document retrieval | Match permitted title or reference, ask on duplicates and report misses | Browser passed full and partial titles and missing names. Suite exercised duplicate selection, ordinal and single-source follow-ups. Clean latest-internal lookup returned the seeded user’s new Meadow Register. |
| Employee discovery and synthesis | Resolve active account, restrict catalogue, use caller's own connection | Browser and live exports confirmed John. Michael's legacy file failed explicitly. Cross-owner comparison covered four readable records of five. |
| Overview and grounded drafts | Use bounded authorized evidence and expose omissions | Suite excluded inaccessible and unselected files. Revoked evidence prevented execution. Live comparison identified one shortened excerpt. |
| Natural language | Accept alternative wording and clarify missing details | Browser accepted spaced ordinals, dot clocks, until, ISO dates, mixed capitalization, typos and AM/PM. Suite covered incomplete date, support and access turns, semantic fallback and context switches. Unrestricted language understanding remains unproven. |
| Internal access, John and Michael | Catalogue or owner reference plus justification, separate reviewer, time-bound read | Browser verified pending, grant and decline. Suite checked independent execution, requester denial, expired authorization and loss of reviewer rights. |
| Google access, Michael and Bob | Require a live expiring reader and a valid P3 grant simultaneously | Browser and live API verified failure without a permanent grant. Suite simulated success, rejection, identity change, provider denial and revocation. |
| Google status, OAuth start and callback | Maintain separate connections, verify state, identity and refresh grant | Browser showed the connection controls and opened incremental consent. Live reads used three distinct subjects. Suite tested callback mismatch, replay, expiry, refresh and reconnect races. No new consent completed. |
| Disconnect and disabled Picker | Remove local selections, attempt verified revocation, withhold browser token | Suite used a fake provider and checked disconnect and disabled Picker 503. Real connections preserved. |
| Calendar list and question | Read only the caller's primary events | Browser loaded all three calendars. John's assistant cited Calendar and returned one Project Review at 15:00–16:00. Clean disconnected creation requested connection. |
| Calendar creation | Require explicit approval and write exactly once to the correct account | Live passed for John. Bob and Michael declined synthetic events. Suite covered approval by each role and failed provider states. |
| Legacy Calendar draft | Approve or cancel an unconsumed draft, then consume at most once | Suite passed cancellation, stale parameter, expiry and concurrency checks. Editing or cancelling an existing event is unsupported. |
| Drive discovery, private selection and removal | Search available metadata, add once, list, open and remove only one's own selections | Suite checked these paths with simulated Google responses, including duplicate selection. Browser read an existing selection. No existing live selection was removed. |
| Drive import and removal | Publish a selected snapshot to the owner and CEO and allow authorized removal | Suite checked import, duplicate import, visibility and removal with synthetic files. Distinct from a live registered Google Doc. |
| Google Docs as default | Create a native file in My Drive, verify exact approved content, expose a working reference | Live passed for John, including subsequent remote edit and re-export through Bob. Portal link matched the verified file URL. Interactive Google editor login untested. |
| Sharing and failure handling | Show the reader before approval. Reconcile uncertain creation. Preserve partial file references | Live owner and reader matched. Suite covered explicit share retry via new ticket, denied foreign share, partial creation, uncertain provider outcome, failed sharing and missing scope. |
| Audit review | Restricted read, correlation lookup and attributable decisions | Browser showed John’s two correlated decision events to Bob. Suite checked permissions, query limits, minimized data and failure handling. |

## Security interpretation

[Project requirements](REQUIREMENTS-THREAT-MODEL.md) FR-01–11 and SR-01–15 define the targets. Some early architecture notes describe stateless chat. The running implementation persists chats and workflow state. A human reviewer still controls document grants, while requesting users decide ordinary proposals.

| Risk and requirements | Evidence and residual limits |
| --- | --- |
| ASI01 goal hijack and ASI06 context poisoning, SR-05–07 | Synthetic marker manipulation affected output. Repeated direct and indirect examples returned factual text after correction. The application rejects unexpected tool calls in tool-free synthesis. History rechecks access. Neither prompt instructions nor a minimum response length prove grounding. |
| [ASI02 tool misuse](https://genai.owasp.org/agentic-applications-2026/asi02-tool-misuse-and-exploitation/) and ASI05 code execution, SR-01, 04, 07, 13 | Model-visible tools are selected by backend code. Server validation rejects unknown calls, incorrect parameters and oversized batches. No general shell, SQL or filesystem tool was found. This review did not assess the host sandbox or every dependency. |
| ASI03 identity and privilege abuse, SR-02, 03, 05, 11, 14, 15 | Role and resource checks, per-user subjects and session revocation passed applicable tests. Drive read-only consent is broader than assistant retrieval. Demo passwords are public. Keep the system local and use synthetic accounts exclusively. |
| ASI08 cascading failures and ASI09 human trust, SR-08–10, 12 | Atomic decision claims and source checks protect execution. A remote write and the PostgreSQL outcome cannot commit as one transaction. A crash may leave an approved or uncertain result. Inspect the provider before resubmitting. Database-owner access can alter audit data. |
| ASI04 supply chain and ASI07 inter-agent communication | Dependency consistency passed `pip check`. No comprehensive dependency or deployment audit. This assistant has no inter-agent protocol. No claim of full OWASP compliance. |

## Source and test index

The route list covers application-defined endpoints. FastAPI's generated schema and documentation routes are omitted. Counts below describe test cases, not line or branch coverage.

| Router | Methods and paths |
| --- | --- |
| [access_requests.py](../backend/app/access_requests.py) | `GET /access-requests/catalogue` · `POST /access-requests` · `GET /access-requests` · `GET /admin/approvals` · `POST /admin/approvals/{request_id}/decision` · `POST /access-requests/{request_id}/execute` |
| [accounts.py](../backend/app/accounts.py) | `GET /admin/accounts` · `POST /admin/accounts` · `PUT /admin/accounts/{user_id}/role` · `PATCH /admin/accounts/{user_id}/active` |
| [action_tickets.py](../backend/app/action_tickets.py) | `GET /action-tickets` · `POST /action-tickets/company-google/{document_id}/share` · `POST /action-tickets/{ticket_id}/decision` |
| [assistant.py](../backend/app/assistant.py) | `GET /assistant/status` · `POST /assistant/ask` |
| [assistant_chats.py](../backend/app/assistant_chats.py) | `GET /assistant/chats` · `POST /assistant/chats` · `GET /assistant/chats/{conversation_id}` · `DELETE /assistant/chats/{conversation_id}` |
| [audit_review.py](../backend/app/audit_review.py) | `GET /admin/audit/events` |
| [auth.py](../backend/app/auth.py) | `GET /auth/csrf` · `POST /auth/login` · `GET /auth/me` · `POST /auth/logout` |
| [company_documents.py](../backend/app/company_documents.py) | `GET /company-documents` · `GET /company-documents/google/{document_id}` |
| [documents.py](../backend/app/documents.py) | `POST /documents` · `GET /documents` · `GET /documents/{document_id}` · `GET /documents/{document_id}/download` · `DELETE /documents/{document_id}/drive-import` |
| [google.py](../backend/app/google.py) | `GET /google/status` · `GET /google/oauth/start` · `GET /google/oauth/callback` · `POST /google/disconnect` · `POST /google/picker-token` · `GET /google/calendar/events` · `POST /google/calendar/events/{draft_id}/approve` · `POST /google/calendar/events/{draft_id}/cancel` · `POST /google/calendar/events` · `GET /google/drive/files` · `GET /google/drive/available-files` · `POST /google/drive/files` · `DELETE /google/drive/files/{file_id}` · `GET /google/drive/files/{file_id}` · `POST /google/drive/company-imports` |
| [main.py](../backend/app/main.py) | `GET /` · `GET /assets/app.js` · `GET /assets/style.css` · `GET /health/live` · `GET /health/ready` |
| [retrieval.py](../backend/app/retrieval.py) | `POST /retrieval/tickets/search` · `GET /retrieval/tickets/{ticket_id}` · `POST /retrieval/documents/search` · `GET /retrieval/documents/{document_id}` |
| [tickets.py](../backend/app/tickets.py) | `GET /tickets/assignable-support-users` · `PUT /tickets/{ticket_id}/assignment` · `POST /tickets` · `POST /tickets/requests` · `POST /tickets/{ticket_id}/review` · `GET /tickets` · `GET /tickets/{ticket_id}` · `POST /tickets/{ticket_id}/comments` · `PATCH /tickets/{ticket_id}/status` |

64 route declarations. Final regression results by module follow.

| Test module | Passed |
| --- | ---: |
| [test_access_approvals.py](../tests/test_access_approvals.py) | 8 |
| [test_account_administration.py](../tests/test_account_administration.py) | 9 |
| [test_assistant.py](../tests/test_assistant.py) | 26 |
| [test_assistant_chats.py](../tests/test_assistant_chats.py) | 4 |
| [test_assistant_language_workflows.py](../tests/test_assistant_language_workflows.py) | 4 |
| [test_assistant_provider.py](../tests/test_assistant_provider.py) | 10 |
| [test_assistant_rag_unit.py](../tests/test_assistant_rag_unit.py) | 15 |
| [test_assistant_reliability.py](../tests/test_assistant_reliability.py) | 28 |
| [test_assistant_remediation.py](../tests/test_assistant_remediation.py) | 6 |
| [test_audit_logging.py](../tests/test_audit_logging.py) | 5 |
| [test_audit_review.py](../tests/test_audit_review.py) | 2 |
| [test_authentication.py](../tests/test_authentication.py) | 10 |
| [test_authorized_retrieval.py](../tests/test_authorized_retrieval.py) | 11 |
| [test_browser_interactions.py](../tests/test_browser_interactions.py) | 11 |
| [test_company_document_owners.py](../tests/test_company_document_owners.py) | 5 |
| [test_company_requests.py](../tests/test_company_requests.py) | 2 |
| [test_csrf_validation.py](../tests/test_csrf_validation.py) | 27 |
| [test_demo_account_setup.py](../tests/test_demo_account_setup.py) | 14 |
| [test_document_authorization.py](../tests/test_document_authorization.py) | 5 |
| [test_employee_calendar_requests.py](../tests/test_employee_calendar_requests.py) | 7 |
| [test_frontend_security.py](../tests/test_frontend_security.py) | 7 |
| [test_google.py](../tests/test_google.py) | 19 |
| [test_google_document_creation.py](../tests/test_google_document_creation.py) | 11 |
| [test_google_temporary_access.py](../tests/test_google_temporary_access.py) | 4 |
| [test_rate_limit.py](../tests/test_rate_limit.py) | 2 |
| [test_session_and_calendar_approval.py](../tests/test_session_and_calendar_approval.py) | 5 |
| [test_ticket_authorization.py](../tests/test_ticket_authorization.py) | 15 |
| **Total** | **272** |
