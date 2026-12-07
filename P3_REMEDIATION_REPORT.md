# P3 Company X remediation report

**Date** 6 December 2026  
**Baseline** [Original system evaluation](P3_COMPLETE_SYSTEM_TEST_REPORT.md)  
**Execution status** [Phase checklist](docs/remediation-progress.md)

The baseline report was preserved byte for byte. Its SHA-256 is `67f24e1887789ae580114963d5787d713c2218f73814e6761d162cf31af64d4d`. The updated schema ends at Alembic revision `20261206_0018`. All migrations and application writes were tested in disposable local databases. The running development database was left untouched.

## 1. High-severity controls

| Finding | Root cause | Implementation | Verification |
|---|---|---|---|
| H-01. Calendar approval was based on browser state | The event writer accepted event parameters supplied by the browser and derived a Google event ID from the client draft ID. It had no authoritative approval record. | Revision 0015 adds `calendar_event_approvals` and an explicit Calendar write permission. The server stores the exact parameters it displays, together with the P3 owner, Google subject, operation and expiry. The UI confirms the stored proposal, then requests execution by ID. The API accepts only the ID. PostgreSQL atomically claims one unexpired, approved, unused row and rechecks the active role permission. Only the server's stored parameters go to the calendar provider. | The defensive contract test checked approval required, separate account isolation, input shape, expiry, user-visible parameters, duplicate requests and concurrent execution. Two concurrent requests returned 200 and 409 and produced one mocked provider call. The existing Chromium Calendar flow passed with mocked Google. |
| H-02. Logout cleared only the browser cookie | The signed cookie held identity and could remain valid for its lifetime without a server-side session registry. | Revision 0015 adds `auth_sessions`. Sign-in creates a random session ID, and protected routes resolve the unexpired row before loading current roles. Logout removes that row. Session expiry is absolute at eight hours. A new login replaces the current browser session, and deactivation revokes all sessions owned by the account. | Defensive session regression confirmed the former session returned 401 after logout, a separate session for the same synthetic user remained valid, and database-side expiry returned 401. Basic sign-in, CSRF, account isolation and browser logout remained covered. |

Primary files are [Google routes](backend/app/google.py), [authentication](backend/app/auth.py), [account administration](backend/app/accounts.py), [assistant dispatch](backend/app/assistant.py), [web client](app.js), [revision 0015](backend/migrations/versions/20261206_0015_sessions_and_calendar_approvals.py), and [approval and session tests](tests/test_session_and_calendar_approval.py).

A Calendar claim is committed before the provider call. This makes duplicate clicks and concurrent execution single-use even across workers. If the provider call has an uncertain outcome, the approval stays consumed. Check the dedicated Google Calendar before drafting a replacement. A recovery dashboard and automatic reconciliation of ambiguous provider outcomes remain future work.

## 2. Assistant failures from the baseline

| Baseline case | Root cause | Change and verification target |
|---|---|---|
| AI-TICKET-B | A status question was passed to literal text search. No text matches became a model claim that zero open tickets existed. | Recognized broad unresolved-ticket questions use an audited status query with the same account scope as normal ticket retrieval. The application renders the bounded list from returned rows. |
| AI-TICKET-CONTEXT | The follow-up saw previous answer text without the full current source excerpt. | The current turn can re-read the most recent single cited ticket from server-owned history. Authorization is reapplied, and the fresh text is sent as evidence with tools disabled for that turn. |
| AI-DOC-B and AI-DOC-C | The provider made separate search and detail calls for each document. Both examples exhausted the bounded retrieval/synthesis path. | One scoped title query retrieves up to three authorized excerpts and runs one synthesis call. The same turn and input budgets remain in force. The comparison reports each returned source. |
| AI-DRAFT-B | The direct-intent parser recognized forms of “ticket” but missed “new IT support case”. | The parser accepts this support-case wording and returns the same editable preview used for explicit ticket requests. |
| AI-WRITE-DOC | P3 had no internal document creation path. | A direct human request produces a draft with the user-supplied title and literal content where supplied. A request without facts produces an empty editor the user completes. The affirmative save goes through a separate authenticated, CSRF-checked API. |

All six baseline failures passed when rerun with the original prompt text. The assistant now suppresses substantive source-free output even when chat history is present. Provenance is checked again for the ticket follow-up path. Model output remains probabilistic when authorized evidence is available. The final report records the assertions made against PostgreSQL, sources and the selected factual answers. See [assistant](backend/app/assistant.py), [retrieval](backend/app/retrieval.py), [chat history](backend/app/assistant_chats.py) and [assistant regression tests](tests/test_assistant_remediation.py).

## 3. Other baseline findings

| Finding | Status | Change or remaining dependency |
|---|---|---|
| M-01. Retrieval reliability | Remediated for the tested baseline cases | Scoped ticket status query, authorized follow-up, and bounded multi-document batching. The model still only sees excerpts. |
| M-02. Incomplete audit coverage | Improved | Anonymous sign-in failure/throttle and successful ticket creation, comment, review, document authoring, import, withdrawal, and Calendar approval have minimized events. Direct ticket/document reads, other Google actions and all denial paths still have uneven coverage. The storage owner can modify the audit tables. |
| M-03. No login throttling | Remediated for the local sign-in contract | Password checks are limited to eight attempts per source and sign-in name per five-minute window. The count is atomic and shared across API workers. Denials carry a correlation ID. Global, distributed and production ingress controls remain outside the demo. |
| M-04. Historical Google account provenance | Improved | External source references stored with new assistant answers carry an opaque binding to the originating P3 user and Google subject. The chat read path checks current binding, and outdated records without it are hidden. The binding is stripped from browser responses. Full per-turn data lineage and externally revoked access remain open. |
| M-05. Deployment credential and privilege boundaries | Open | The local database owner role and read-only Drive-wide scope remain. Tokens still derive encryption from the configured session secret. Separating deployment roles and versioning encryption keys needs a migration/operations plan for existing connections. |
| L-01. Phrasing and Calendar dates | Improved | The IT support case phrase is covered. Calendar reads resolve today, tomorrow and next week in the browser time zone. The direct no-guest draft parser accepts a duration and relative date in the baseline format. Broader natural-language dates still depend on the existing Calendar behavior. |
| L-02. Reproducibility | Improved | Updated setup and operator guidance. The macOS Chromium test run used the existing `P3_CHROME_EXECUTABLE` option. Windows and PostgreSQL 18 remain unverified. |

See [audit definitions](backend/app/audit.py), [revision 0016](backend/migrations/versions/20261206_0016_internal_document_authoring.py), [revision 0017](backend/migrations/versions/20261206_0017_signin_throttling.py), and [revision 0018](backend/migrations/versions/20261206_0018_resource_write_audit.py).

## 4. Product scope and rollout

Internal company document authoring is the newly completed missing feature group. The originating user owns the document. Administrators receive a role grant in the same transaction. Peers have neither read access nor a general grant route for these authored documents. Save retries with the same ID and exact content return the existing document. The application never routes this action to Google's read-only Drive integration. See [document routes](backend/app/documents.py) and [Google verification steps](docs/google-integrations.md#dedicated-account-acceptance-run).

The other six feature groups remain outside the established MVP or current integration scope. They are general internal document lifecycle and ACL management, Google Docs write operations, Calendar editing or cancellation, ticket lifecycle and priority management, ticket access requests separate from assignment, and browser-based administration or arbitrary permission editing. The repository explicitly keeps ticket status mutations disabled and restricts account administration to synthetic fixed roles. See [project requirements](docs/REQUIREMENTS-THREAT-MODEL.md).

Back up the intended development database before applying the pending migrations. After applying them and restarting the app, sign in again. Any Calendar draft shown before the migration must be drafted again so the server can store it. The live Google run requires the team to consent with verified dedicated accounts. No development data migration or GitHub push was performed during this work.

## 5. Evidence boundaries

The work includes application-level defensive contract tests and the existing preset mocked injection tests. Live Ollama verification used normal functional prompts and synthetic data. Adversarial model manipulation and vulnerability reproduction were outside this run, so no result is reported for live injection resistance. Live Google service verification and the Windows/PostgreSQL 18 environment remain blocked under the original evaluation's prerequisites.

See [final system test report](P3_FINAL_SYSTEM_TEST_REPORT.md) for before-and-after totals, requirement traceability, OWASP mapping and individual acceptance outcomes.
