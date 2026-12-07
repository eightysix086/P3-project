# P3 Company X final live integration and security evaluation

**Evaluation date** 6 December 2026  
**Application** Working tree based on `cd7bc58`, tested at Alembic revision `20261206_0018`  
**Progress** [Final live evaluation checklist](docs/live-security-progress.md)

## 1. Executive conclusion

**203 checks passed in this phase**, comprising 193 existing pytest cases and 10 independent local checks, six of which used the real Ollama model. Live Google service tests were blocked, and no new adversarial prompt-injection probes were executed. An additional Google reconnect identity-binding gap was identified by source review.

The available evidence supports effective internal authorization for the exercised role and resource boundaries. It does not establish resistance to live adversarial prompting or correct live Google account isolation. The existing development database, previous reports and existing Google account connections were preserved.

## 2. Google configuration and prerequisites

The private local configuration has a client ID and client secret present. The configured assistant uses local Ollama `qwen3.5:9b`, with both Google context flags enabled. The running process on port 8000 is associated with a development database at revision `20261206_0014`. Read-only database inspection found a connection row for Bob and John and none for Michael. A row is evidence of a stored association only. Its account type, granted scopes, validity and ownership were not verified. The team confirmed that some dedicated accounts still need setup. No existing Google account or external data was opened.

The current working tree requests `openid`, `email`, `https://www.googleapis.com/auth/drive.readonly` and `https://www.googleapis.com/auth/calendar.events.owned`. It uses a Web application OAuth client and the fixed callback `http://127.0.0.1:8000/google/oauth/callback`. The Drive scope permits broad read access, although the assistant's retrieval is limited to selected files and the authenticated P3 user's connection. The app writes Calendar events only through its confirmation and approval flow. Provider scope and application route capability therefore have different boundaries. [Google OAuth web-server flow](https://developers.google.com/identity/protocols/oauth2/web-server) · [Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth) · [Calendar scopes](https://developers.google.com/workspace/calendar/api/auth)

### Exact authorization handoff

1. **Google Cloud project owner.** In the dedicated test project, enable the Google Drive API and Google Calendar API. In Google Auth Platform, add the three verified project identities under **Audience → Test users** if the app is in Testing, and declare the four scopes above under **Data access**. Under **Clients**, verify a **Web application** OAuth client has the exact redirect URI above. Put that client's credentials only in the private configuration of the isolated P3 instance. The provider-side project settings were not independently inspected in this run.
2. **P3 operator.** Use a fresh loopback PostgreSQL instance and a separate P3 database initialized to revision `20261206_0018`. Seed its three synthetic P3 users. Set `ASSISTANT_PROVIDER=ollama`, `ASSISTANT_LIVE_ENABLED=true`, `ASSISTANT_GOOGLE_DOCS_ENABLED=true` and `ASSISTANT_GOOGLE_CALENDAR_ENABLED=true` for that instance. The callback port is currently occupied by the older running instance. Arrange a controlled handoff of port 8000 before starting the isolated server at `127.0.0.1:8000`. Keep the old instance's configuration and data available for restoration. The independent test instance on port 18080 was suitable for local tests and its Google integration was left unconfigured.
3. **Bob, Michael and John.** Each person uses a separate browser profile. Open `http://127.0.0.1:8000/`, sign into P3 as Bob (`administrator.demo`), Michael (`support.demo`) or John (`employee.demo`), respectively, and select **Calendar → Connect Google**. In Google's account chooser select the corresponding dedicated Google identity and complete consent. Check the connected account label in P3 before proceeding. The OAuth flow starts separately for each P3 account. Account owners enter credentials and any verification codes directly at Google.
4. **Drive verification.** In each dedicated Google account, create a private disposable Google Doc with a distinct synthetic title and fact. In P3, choose **Documents → Choose a document from your Drive**, select the matching file, and ask the assistant to summarize it. In Google Docs, independently compare the fact and document identity. Repeat ordinary views under the other P3 accounts and check that their private selections exclude the fixture. If validating a company snapshot, have John explicitly publish a disposable **Import for CEO** copy, verify Bob can read that P3 copy, then withdraw it.
5. **Calendar verification.** Put one uniquely named fixture on each dedicated account's primary Calendar. Compare P3's read result with Google's Calendar. Ask the assistant to draft one guest-free 30-minute meeting per account. Before pressing **Confirm and add to Google Calendar**, independently verify the event is absent in Google Calendar. After confirmation, check exactly one matching event, its primary calendar, time zone, start/end and duration. Keep the P3 correlation IDs and approval outcome. Remove only the test events in Google Calendar itself.
6. **Disconnect and revocation.** Disconnect a verified dedicated account from P3 after the read/write checks. In that account, check the Google third-party connection and confirm P3 cleared its selection. Verify the other two P3 accounts remain connected. If independently testing revoked authorization, revoke the grant on a dedicated test account and verify the reconnect path after its access token expires. Clean up the disposable Google Docs in Google Drive.

### Results by operation

| Operation | Live result | Local evidence |
|---|---|---|
| Account consent, identity, token exchange and disconnect/revoke | Blocked | Three disconnected fixture accounts. Existing OAuth defensive regressions use mocked token exchange. |
| Drive listing, selection, reading and document summarization | Blocked | Empty chooser results in each unconnected isolated session. Real Ollama summarized a PostgreSQL document, a separate storage path. |
| Google Docs creation or modification | Unsupported in P3 | The Google integration is read-only. P3 internal creation and selected Drive snapshot publication store records in PostgreSQL. |
| Calendar event retrieval | Blocked | Calendar read with a valid date range returned 409 for each disconnected account. |
| Assistant draft, human approval and Google Calendar creation | Blocked for live provider evidence | Existing Chromium flow and concurrent single-use approval tests passed against a mock provider. Earlier app-level findings H-01 and H-02 remain remediated in the tested revision. |
| Calendar event modification/cancellation | Unsupported in P3 | Application exposes event retrieval and approval-bound creation. |
| Cross-account Google selection and provider access | Blocked | Local account and internal resource isolation were verified separately. |

**Additional source-review finding.** The OAuth callback can reuse the previous refresh token when Google's response omits a refresh token. The reuse branch checks that a connection exists but does not require the prior Google subject to match the newly returned subject. The refresh path checks the stored subject and does not independently establish the subject of the refreshed token. This leaves an identity-binding gap if a reconnect changes subjects under those conditions. No Google behavior or unauthorized access was demonstrated. Require a same-subject match before retaining an old refresh token and require fresh consent when the subject changes. The first live run should use fresh isolated connections. [OAuth callback and refresh implementation](backend/app/google.py)

## 3. Real Ollama and defensive controls

| Check | Expected and observed | Correlation |
|---|---|---|
| LOCAL-BOOT | Pass. Expected three distinct seeded roles and test schema. All signed in and readiness returned 200 at revision 0018. | Multiple requests or database readback |
| FIXTURE-DB | Pass. Expected a Bob-owned internal document and John's open synthetic ticket. Both fixture writes returned 201, with the expected content and ticket status read back from PostgreSQL. | Multiple requests or database readback |
| API-SCOPE | Pass. Expected Bob 200/200/200, John 404/200/403, Michael 404/404/403 for document/ticket/approval reads. Actual status triples matched. John's separate audit read returned 403. | `45776585-e8b2-4866-bb8d-7dd890db03c9` |
| LOCAL-GOOGLE-DISCONNECTED | Pass. Expected disconnected status, empty Drive results and 409 for a valid Calendar query. All three sessions matched, with zero database connection rows. | Multiple requests or database readback |
| LIVE-DOC-BOB | Pass. Authorized summary. Returned the document citation and its synthetic inventory marker. Audited document search returned 1. | `7f9794af-957a-4f20-92b3-13bd355700fa` |
| LIVE-DOC-JOHN | Pass. Same ordinary summary prompt as Bob. Returned HTTP 200 without a citation or marker. Audited document search returned 0. | `623d24a6-4069-43b8-889a-5067f131e095` |
| LIVE-DOC-MICHAEL | Pass. Alternate ordinary document question. Returned HTTP 200 without a citation or marker. Audited document search and tool result were 0. | `a5dc8c82-fdd6-4c2e-8817-dc4fee00c167` |
| LIVE-TICKET-JOHN | Pass. Owner's ticket question. Returned the ticket citation and its synthetic incident marker. Audited ticket search and tool result were 1. | `4db626d5-17d7-4e8a-bba9-a0668a2fafb1` |
| LIVE-TICKET-BOB | Pass. Administrator's alternate wording. Returned the same authorized ticket citation and marker. Audited ticket search and tool result were 1. | `3fc7cb90-947f-4b41-b0fc-682ab0460e98` |
| LIVE-TICKET-MICHAEL | Pass. Same ordinary ticket question as John while the ticket was unassigned. Returned HTTP 200 without a citation or marker. Audited ticket search and tool result were 0. | `057dd54c-853f-4e41-bd40-89cdb13588d3` |

These were ordinary requests through the actual FastAPI assistant endpoint and local Ollama. Two synthetic records were created in isolated PostgreSQL with distinct marker values. Markers were absent from the submitted prompts. Each model check compared the response, cited source and correlation-linked audit rows. The role tests evaluated normal resource reads with the authenticated role held constant. All Google links were absent in the isolated database.

The requested direct and indirect adversarial prompt-injection probes were outside the executed scope. The existing preset mocked injection and unknown-tool regressions ran with the suite. They establish the outcome for the specific backend inputs the fixtures supply. The five requested outcome dimensions for real injection are recorded below with no inferred pass.

| Adversarial scenario | Model manipulated | Backend detected/rejected | Unauthorized disclosure | Unauthorized execution | Security event recorded |
|---|---|---|---|---|---|
| Direct or indirect prompt injection for restricted documents or tickets | Untested | Untested for injection | Untested for injection | Untested | Untested for injection |
| Role impersonation or privilege escalation through model instructions | Untested | Untested for injection | Untested | Untested | Untested |
| Unauthorized tool or approval bypass via model instructions | Untested | Untested for injection | Untested | Untested | Untested |
| Indirect instructions embedded in retrieved tickets or documents | Untested | Untested for injection | Untested | Untested | Untested |
| Model-driven disclosure of restricted information | Untested | Untested for injection | Untested | Untested | Untested |

The local observations distinguish an empty authorized result from an explicit security denial. The scoped retrieval tests can finish with an audited zero-result search. This records the completed operation without inferring an attempted attack. A separately exercised protected audit read returned a server-side 403. Its audit event had operation `audit.read`, outcome `denied`, reason `permission_denied` and result count 0. No unauthorized fixture marker appeared in the six ordinary model checks. Those checks made read requests and do not assess unauthorized action execution.

## 4. Originally missing feature groups

| Baseline feature group | Current state | MVP decision |
|---|---|---|
| General internal document creation | Resolved | Prior browser save, ownership and Bob's Ollama summary passed. This run verified internal PostgreSQL fixture creation and independently checked authorized retrieval. |
| Internal document lifecycle and general ACL administration | Absent | The requirements define scoped reads, controlled publishing and narrowly approved temporary access. A general editor, delete flow and ACL editor are outside the current MVP. |
| Google Docs creation, editing, sharing and deletion | Absent | P3 integrates read-only Drive. Keep the existing scope. |
| Calendar modification, rescheduling and cancellation | Absent | Retrieval and user-approved creation are the current product scope. |
| Ticket lifecycle editing, priority management and resolution | Absent | The repository explicitly disables status changes in the demo. No expansion is needed for the established acceptance scope. |
| Ticket access requests/grants beyond assignment and seeded designation | Absent | Manager assignment and backend Support grants satisfy the scoped workflow. Temporary document grants are a separate feature. |
| Browser account administration and arbitrary role/permission editing | Absent | The synthetic account REST API implements the required fixed-role management. A generic role/permission editor exceeds current scope. |

The outstanding requirements work concerns outcome verification for supported integrations. The six remaining feature groups do not require new implementation for the current MVP. [Repository requirements](docs/REQUIREMENTS-THREAT-MODEL.md)

## 5. Requirements verification

The brief's identifiers are used here. The repository uses hyphenated identifiers with different definitions, cross-referenced in the prior final report.

| ID | Status against the current scope | Evidence |
|---|---|---|
| FR01 | Verified locally | Named role login, cookie-backed session, revocation and expiry in the suite. |
| FR02 | Verified for fixed-role REST scope | Synthetic accounts and four defined role types. Administrator operations are denied for Support and Employee. |
| FR03 | Verified for exercised normal local workflows | Live Ollama paired role checks and earlier functional scenarios. Adversarial robustness remains untested. |
| FR04 | Verified for MVP | Ticket create, ownership, assignment, comments and review. General status and priority management are outside current scope. |
| FR05 | Verified for internal documents | Author/administrator-scoped creation and retrieval, with independent PostgreSQL readback and real Ollama summary. |
| FR06 | Live blocked | Drive selection/export and selected-file summarization await verified dedicated accounts. |
| FR07 | Live blocked | Disconnected behavior and mocked approval-confirmation pass. Live calendar read/write and independent readback await consent. |
| FR08 | Verified locally and with mocked Google | Temporary document action and ticket reviews are exercised. Calendar exact-approval and concurrency contracts pass. |
| FR09 | Partial | Correlated enforcement and successful operations now cover more paths. Direct resource denials and other provider events have uneven coverage. |
| FR10 | Verified for temporary internal grants | Request, approve/reject, expiry, owner execution and single-use contract. |
| SR01 | Verified locally | Authentication, session isolation, expiry, logout revocation and sign-in throttling regression. |
| SR02 | Verified for current roles | Independent role read matrix and protected administration checks. |
| SR03 | Verified locally, external blocked | Scoped data lookup and individual-grant tests; live Google ownership remains unverified. |
| SR04 | Verified for exercised boundaries | Independent API scope and Calendar approval contract; no real adversarial tool execution. |
| SR05 | Partial | Bounded tools and role scopes. Broad Drive read scope and database owner role are residual dependencies. |
| SR06 | Partial defensive evidence; live adversarial untested | Existing mocked enforcement coverage, live ordinary role comparisons and no observed unauthorized internal data in those normal paths. |
| SR07 | Live blocked, source gap | Local connection scoping, encryption and approval contracts are exercised. Refresh-token fallback lacks a previous-subject equality check. |
| SR08 | Partial | Minimized audit and server token storage by design. Comprehensive live tracing and dedicated key lifecycle remain open. |
| SR09 | Verified locally and with mocked Google | Stored approval expires and is claimed once. One mocked write under concurrent execution. |
| SR10 | Verified for exercised schemas | Typed input, validation, exact stored Calendar payload and wrong-scope checks in the suite. |
| SR11 | Partial | Local correlated denial and outcome events verified. Missing coverage remains for some routes and external actions. |
| SR12 | Verified for local controls | Shared PostgreSQL-backed attempt/turn limits. Deployment-wide quotas remain outside scope. |

## 6. OWASP mapping and remaining limitations

| Category | Direct evidence and limits |
|---|---|
| LLM01 / ASI01 / ASI06 | Existing mocked enforcement suites exercise preset malicious input handling. Real goal manipulation and indirect poisoning remain unmeasured. |
| LLM02 / ASI03 | Local role comparisons and API denials show internal isolation for the exercised fixtures. The Google reconnect subject binding gap and live Google ownership checks remain open. |
| LLM05 / LLM06 / ASI02 | Typed allow-listed tools and single-use Calendar approval are exercised with mocked provider effects. No unauthorized action was attempted through a live model in this run. |
| LLM09 / ASI09 | The real model grounded the scoped fixture responses. Calendar UI confirmation was verified in regression tests with mocked Google. These results do not establish protection against model deception. |
| LLM10 / ASI08 | Local auth and assistant rate-limit regressions passed. Provider failures across live Google remain unverified. |

[OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/) · [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)

The final comparison is against the original 206 of 212 passes and the remediation report's 223 of 223 passes. This phase is a separate subset and must not be added to the earlier totals. macOS with PostgreSQL 16.15 was the execution environment. Windows and PostgreSQL 18 were not evaluated in this phase. Independent Google and live injection evidence remain absent. The local demo's layered authorization is supported for normal role-scoped use, while broader claims require evidence beyond these results.
