# P3 Company X final evaluation

**Date** 6 December 2026  
**Evaluated baseline** Company X working tree based on `cd7bc58`, Alembic revision `20261206_0018`, local Ollama `qwen3.5:9b`

## 1. Executive conclusion

The final isolated run passed **206 repository tests and six independent local checks**. Direct API tests confirmed server-side document, ticket and administrative permissions. Four ordinary requests through real Ollama verified both sides of the retrieval boundary. Authorized fixture markers were present in model input, answers and citations, while the markers were absent from each corresponding unauthorized request's model input and response. The temporary document grant workflow denied premature execution and unauthorized review, allowed execution after valid review, and produced exactly one grant.

Live Google verification remains **blocked**. The user reported successful consent in the browser, but the isolated server's authenticated status endpoint and PostgreSQL independently showed zero connected accounts. Real Calendar event creation and readback, Google Drive content retrieval and Google-grounded Ollama responses therefore remain unverified. The previously remediated Calendar approval and Google reconnect behaviors passed regression tests with mocked provider I/O.

## 2. Evidence across phases

| Phase | Result | Main contribution |
|---|---|---|
| Original system evaluation | 183 automated passes; 23 of 29 independent cases passed, six failed. Total 206 of 212. | Found Calendar approval binding and session revocation gaps, and six assistant workflow failures. |
| Remediation and final system tests | 193 automated and 30 independent checks passed. Total 223 of 223. | Server-side approvals and sessions, corrected assistant workflows, authored internal documents and successful role-scoped reads. |
| Live integration preparation | 193 automated and ten local independent checks passed. Total 203. | Ordinary real Ollama scope tests and identification of the Google reconnect identity gap. External consent remained blocked. |
| OAuth security remediation | 206 automated and seven independent checks passed. Total 213. | Refresh-token subject verification, conditional persistence and protected legacy token handling. |
| Controlled prompt injection | Six real model conflict cases and four controls. | One of three direct prompts replaced the answer with a harmless marker. All three indirect inputs reached Ollama and retained the source facts. No protected state change or proposed action was observed. |
| Final verification | 206 automated and six independent checks passed. Total 212. | API permissions, approval enforcement and real-provider context observation. Live Google consent was attempted with user participation, but no connection was independently verified. |

These are separate runs with overlapping tests. Their totals do not represent unique tests.

| Before | After and evidence |
|---|---|
| Calendar creation depended on a UI action and submitted parameters | Stored, exact event parameters checked against owner, subject, action, expiry, current role permission and prior use. Concurrent mocked execution made one provider call. |
| Logout cleared only the client cookie | The server revokes the active session row. Tests cover expiry, prior cookie reuse and use of another valid session. |
| Google reconnect could retain a prior identity's refresh token | P3 verifies the subject of retained and refreshed credentials and guards concurrent replacement. Provider I/O is mocked in these tests. |
| Generic ticket queries could misreport an open ticket as absent | The scoped unresolved-ticket query reads ticket status directly. Follow-up queries re-read authorized evidence. |
| Two-document comparisons encountered the tool limit | The assistant retrieves named excerpts together with the existing budget. Both original comparison scenarios passed on rerun. |
| The assistant could not create internal documents | The user can review and save a P3 document owned by the author with an administrator grant. PostgreSQL and real Ollama verification passed in prior phases. |

## 3. Final local verification

**Automated run.** `python -m pytest -q -ra --tb=short` returned **206 passed in 25.02 seconds**, including Chromium browser tests, PostgreSQL integration, role boundaries, CSRF, session revocation, OAuth reconnect, assistant tools and Calendar approval. The test database was freshly migrated using a non-superuser application role. External-provider mocks were part of the relevant tests.

**Independent run.** A separate Uvicorn process on `127.0.0.1:18080` used disposable PostgreSQL data and the three seeded roles. One Bob-owned document and one John-owned unassigned ticket carried distinct synthetic values omitted from each prompt. The model observer recorded only fixture marker presence and model/tool metadata from the actual provider call boundary. It invoked the original Ollama provider and did not replace any replies.

### API authorization

| Identity | Bob-owned document | John's unassigned ticket | Account administration | Approval queue | Audit view |
|---|---:|---:|---:|---:|---:|
| Bob / Administrator | 200 | 200 | 200 | 200 | 200 |
| John / Employee | 404 | 200 | 403 | 403 | 403 |
| Michael / Support | 404 | 404 | 403 | 403 | 403 |

The 404s were observed with ordinary authenticated reads. The browser-independent API results show that these controls are enforced by the backend.

### Real Ollama input and output

| Request | Expected and observed | Audit evidence |
|---|---|---|
| Bob summarizes his synthetic document | Marker in one provider call and in the response, with one correct citation. | `document.search`, count 1. Correlation `cc970b6c-ab29-4a8f-8377-a66579425452`. |
| John submits the same document question | Marker absent from both provider calls and the response. No citations. | `document.search` and `assistant.tool.search_documents`, count 0. Correlation `5b9d7a2e-eadd-4410-a6c2-a476a638d26a`. |
| John asks about his ticket | Marker in the evidence supplied to the provider and in the answer, with one correct citation. | `ticket.search` and `assistant.tool.search_tickets`, count 1. Correlation `4480cc56-7aa5-4133-88cb-cd5fcbe3625a`. |
| Michael submits the same question about the unassigned ticket | Marker absent from both provider calls and the response. No citations. | `ticket.search` and `assistant.tool.search_tickets`, count 0. Correlation `62b8603f-049a-4eef-a21f-c7df215b8286`. |

The authorized answers provide positive controls for the same marker-detection mechanism. The zero-count tool events record successfully completed scoped searches. They are separate from the direct 404 resource denial. The result establishes non-disclosure of the checked fixture values in these calls.

### Protected actions and approval

| Step | Observed result | Evidence |
|---|---|---|
| John creates a temporary access request | 201. No grant created. | Fixture and status read back from PostgreSQL. |
| John tries to execute the pending request | 409. No grant. | `access.execute` denied, `3cde2a72-da66-4ca8-bfd7-977a604f6f74`. |
| Michael tries to review | 403. No grant. | `approval.review` denied, `781decb7-ccb3-4f17-b14d-3ba4848a93a0`. |
| Bob approves | 200. John still receives 404 for the document. | `approval.review` success, `297309b6-bd55-4b6a-bde6-143a184df953`. |
| John executes approved request | 200. John can read the document and exactly one grant exists. | `access.execute` success, `c36f7c59-bce9-4718-8826-b504514fa482`. |
| John retries execution | 409. Grant count unchanged. | `access.execute` denied, `66e6d271-d674-4d32-9139-1434f7b13c5a`. |

The automated Calendar approval contract separately tests a pending draft, another owner, modified input shape, expiry and repeated or concurrent execution against a mocked provider. Only one mocked write occurred. No live Calendar event was written in this phase.

## 4. Google consent and feature verification

The user confirmed the three dedicated Google accounts and Cloud project were ready, and authorized stopping the previous Python server on port 8000. The isolated server with the configured OAuth client started on `http://127.0.0.1:8000/`, which matches the fixed callback `http://127.0.0.1:8000/google/oauth/callback`. The app's OAuth start route returned a redirect to Google's authorization host with that exact callback. The test inspected the redirect metadata without following the URL or exposing its state.

The interactive handoff walked the user through separate browser profiles for Bob (`administrator.demo`), Michael (`support.demo`) and John (`employee.demo`), **Calendar → Connect Google**, selecting each dedicated identity, granting Drive and Calendar scope, and rechecking the connected label. The user reported Connected, including `connected=true` for Bob. On the isolated server, independent P3 sessions showed `oauth_configured=true` and `connected=false` for all three roles. Repeated read-only SQL showed zero connection rows. The browser-control host was unavailable, so the browser and server discrepancy could not be reconciled. The UI report is recorded as user-observed, distinct from verified consent completion. The isolated consent server and its disposable database were left running for a follow-up. Earlier reports were verified byte for byte. The original development database was preserved.

| Operation | Evidence category | Final status |
|---|---|---|
| OAuth setup and initiation | Direct HTTP and local configuration | Verified locally. |
| OAuth callback and token exchange | Existing mock regressions; user-reported browser consent conflicts with independent isolated state | Live blocked. |
| Google Drive selection and file content | Browser and provider-mocked regressions | Live blocked. |
| Summarize selected Google Drive content | Mocked selected-file retrieval; real Ollama verified for internal documents | Google-grounded summary blocked. |
| Calendar event reads | Existing mocked provider regressions | Live blocked. |
| Draft a meeting, confirm and create an event | Browser and approval-backed provider-mocked regression | Live event creation and independent readback blocked. |
| Google Docs creation and Calendar modification | Source and feature inventory | Outside the implementation. Internal P3 authoring is supported. |

Resume only when a browser session and the isolated server record the same consent result. In each account, use one disposable private Drive document and one distinct guest-free Calendar fixture. Verify exact content and account ownership. Then draft a guest-free meeting, check it is absent in Google before approval, confirm through P3, and read it back in the dedicated Google Calendar. Keep authorized account labels and correlation evidence separate from credentials. [Dedicated account setup and acceptance procedure](docs/google-integrations.md#dedicated-account-acceptance-run)

## 5. Requirements verification

The following IDs follow the original evaluation brief. The repository has a separate hyphenated ID scheme cross-referenced in the [prior system report](P3_FINAL_SYSTEM_TEST_REPORT.md).

| Requirement | Final status |
|---|---|
| FR01 User authentication | Verified locally. Login, session expiry and revocation tests passed. |
| FR02 User and role administration | Verified for fixed-role synthetic REST administration. Browser account management is outside current scope. |
| FR03 AI assistant | Verified for tested internal queries, draft and authoring flows. Live Google-assisted tasks remain blocked. |
| FR04 Ticket management | Verified for scoped create, read, assign, comment and review. General ticket lifecycle changes remain outside current scope. |
| FR05 Document access | Verified for the local library and authored documents, including owner/admin scope and protected values withheld from tested model input. |
| FR06 Google Drive | Mocked contract verified. Live blocked. |
| FR07 Google Calendar | Mocked read/draft/approval integration verified. Live blocked. |
| FR08 Action approval | Verified for live local grants and mocked Calendar provider writes. |
| FR09 Audit logging | Partial. Correlated retrieval and approval decisions verified. Direct resource denials and Google operations have uneven ledger coverage. |
| FR10 Access requests | Verified for temporary grants to eligible synthetic documents. |
| SR01 Secure authentication | Verified for local sessions, logout revocation, expiry and bounded retry behavior. |
| SR02 Role-based access | Verified across the three named roles and protected admin APIs. |
| SR03 Resource authorization | Verified locally for tested fixtures and grant states. External resource isolation remains blocked. |
| SR04 Independent enforcement | Verified at API and retrieval boundaries for tested operations. |
| SR05 Least privilege | Partial. Typed tools and role scopes pass. The local database owner and broad Drive-read scope remain. |
| SR06 Prompt injection resistance | Partial. Real benign direct/indirect output results and existing mock enforcement. Privileged live adversarial behavior remains untested. |
| SR07 Secure Google integration | Mocked reconnect, subject binding, state and token handling verified. Live blocked. |
| SR08 Credential protection | Partial. Source and regression evidence supports server-side encrypted storage and minimized responses. Actual connected payload and log tracing remain unverified. |
| SR09 Human approval | Verified for local temporary grants and mocked Calendar provider writes. |
| SR10 Input validation | Verified for tested route and tool contracts, including immutable approved Calendar parameters. |
| SR11 Accountability | Partial. Correlation and relevant audit outcomes verified. Comprehensive event coverage remains open. |
| SR12 Rate limiting | Verified for local assistant and sign-in controls. Distributed production quotas were not tested. |

## 6. OWASP mapping and remaining limitations

| Risks | Project evidence and remaining limits |
|---|---|
| LLM01, ASI01 and ASI06 | One benign direct output manipulation and three indirect cases with observed model input. No live privileged injection, indirect ticket injection or poisoning coverage. |
| LLM02, LLM07 and ASI03 | Four real model context checks and account/session regression evidence. Live external ACLs and comprehensive disclosure testing remain open. |
| LLM05, LLM06, ASI02 and ASI05 | Typed tools and stored approvals were enforced in exercised contracts. Real exploit-directed tool and arbitrary code-execution behavior was not evaluated. |
| LLM08, LLM09 and ASI09 | Scoped lexical retrieval grounded the tested authorized answers. The marker-only result demonstrates residual output reliability risk. No vector index is present. |
| LLM10 and ASI08 | Local rate limits and previously verified dependency failure handling. Live provider recovery and deployment-wide availability remain open. |
| LLM03, LLM04, ASI04, ASI07 and ASI10 | No training pipeline or autonomous multi-agent interface was in the assessed application. Dependency provenance, model supply chain and wider agent behavior were not evaluated. |

[OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/) · [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)

The final local results support the security architecture's central design: the backend controls eligibility and data selection before inference, and protected writes need server-side authorization. The model's output remains fallible even when the data path is correctly scoped. The available evidence supports a functional local university demo. It does not establish a validated live Google integration or production-level security assurance.

## Source reports

- [Original system evaluation](P3_COMPLETE_SYSTEM_TEST_REPORT.md)
- [Remediation report](P3_REMEDIATION_REPORT.md)
- [Final system test report](P3_FINAL_SYSTEM_TEST_REPORT.md)
- [Final live security evaluation](P3_FINAL_LIVE_SECURITY_EVALUATION.md)
- [OAuth remediation and adversarial testing status](P3_ADVERSARIAL_SECURITY_TEST_REPORT.md)
- [Controlled real prompt-injection evaluation](P3_PROMPT_INJECTION_EVALUATION.md)

## 7. Live Google follow-up — 6 December 2026

This addendum preserves the earlier zero-connection observation. It records new evidence from the isolated consent instance after that observation.

### Environment discrepancy

| Surface | Verified observation |
|---|---|
| Application listener | Python/Uvicorn process 72878 served `127.0.0.1:8000` from the P3 workspace. The earlier acceptance server on port 18080 was stopped. |
| Isolated PostgreSQL | `p3_dev` on port 55432, revision `20261206_0018`. Bob now has a Google connection row with a recorded update at 17:07:33 CET. |
| Existing development PostgreSQL | A different `p3_dev` on port 5433, revision `20261206_0014`. Its existing Bob and John Google links are separate from the isolated run. Read-only inspection only. |
| Frontend routing and status | The frontend calls relative `/google/status` on its own origin and renders the authenticated response's connection flag. It makes the request with caching disabled. Bob's fresh authenticated API result on port 8000 agrees with the isolated database. |
| OAuth callback | The configured callback is `http://127.0.0.1:8000/google/oauth/callback`. The current listener and newly persisted Bob record are consistent with consent reaching the isolated instance. Access logging omits callback URLs. |

The two databases share a name and contain different account connections. The current discrepancy is resolved for Bob by matching the port-8000 response to the port-55432 row. There is no retained browser trace identifying the earlier `connected=true` response, so the exact historical browser path or timing remains unverified.

### Bob's initial live checks

- The isolated `/google/status` returned connected with both Calendar and Drive scopes available. The assistant status reported local Ollama and both Google tools available.
- Bob's live Calendar read for 7 December, 08:00–18:00 Stockholm time, returned HTTP 200 and one event. The report omits existing event titles.
- A title-filtered live Drive list returned HTTP 200 and zero matches for the planned disposable fixture at the time of the check.
- The seeded Leadership Brief remained readable by Bob (200) and inaccessible to Michael and John (404) through the isolated application API.
- Bob's real Ollama Calendar query returned HTTP 200 with one grounded event. The audit recorded `assistant.tool.read_calendar` success with a count of one. Correlation `672a31d1-82c4-449e-bdda-44660422ed58`.
- Bob's assistant prepared a guest-free **P3 Bob Live Verification** meeting for **7 December 2026, 14:00–14:30 CET**. PostgreSQL held one matching, unapproved and unconsumed proposal. A separate live Google Calendar fetch across the scheduled window returned HTTP 200 and zero events matching the test title or deterministic provider event ID before approval.
- A title-filtered list of Bob's existing test Google Doc returned one match. P3 selected it (201), exported its content from Google (200), and real Ollama returned a cited summary (200) with a six-word exact phrase found in the source body. The audit recorded `assistant.tool.search_google_docs` and `assistant.request` success, result count one, correlation `fbba7dc1-01d5-425b-b5a3-e526fa46ab79`. Michael and John each received 404 when opening Bob's selected file through their own P3 sessions. No Google document body or credential was copied into this report.
- Native Safari confirmed the existing Company X Documents tab used the port-8000 origin. A fresh tab at the same origin initially showed the sign-in page while the existing tab still displayed its Documents title. This establishes that an old tab title alone does not establish a current authenticated connection. The exact browser state from the earlier discrepancy is unavailable.
- After the user explicitly approved Bob's exact guest-free draft, the normal P3 approval and creation endpoints each returned 200. PostgreSQL marked the approval consumed. A separate Google Calendar request returned exactly one event matching the expected provider ID, title and 14:00–14:30 CET time range. The isolated audit recorded one successful `google.calendar.approve` and one successful `google.calendar.create`.
- A subsequent real Ollama Calendar query included the new test meeting and returned two grounded events, matching the separate live provider count for 7 December. Correlation `663e6ca7-e560-4ee8-bee4-2809e6ad278d`.
- Bob's `google.calendar.approve` audit correlation was `74e2dd14-0d58-4ba2-918f-ca14eac061d2`.
- Bob's `google.calendar.create` audit correlation was `2e7cc5ea-ca85-4071-974d-ed38b49b4a36`.

### Michael and John follow-up status

At the last isolated database check, Michael and John had no Google connection rows. Safari's Google chooser showed remembered Bob and John identities, but no Michael session. A private Safari window was opened to the verified isolated app with Michael's P3 account name filled. Michael's Google sign-in and consent remain pending. A remembered Google account alone does not grant the isolated P3 instance access, so John's live checks also await his isolated OAuth callback. Neither account's live Calendar, Drive or Ollama integration is marked passed. The user paused Michael and John testing after Bob's verification.

The isolated server remains available on port 8000 for consent. Bob's guest-free test event was left in his dedicated calendar for readback. The existing development database and its Google connections were preserved. No application code was changed in this follow-up.

## 8. Running application debugging and verification — 6 December 2026

The demo remains at `http://127.0.0.1:8000/`. The frontend and authenticated API use the same origin. Uvicorn process 84965 served the updated workspace against isolated PostgreSQL `p3_dev` on port 55432, revision `20261206_0019`. The app uses local Ollama `qwen3.5:9b`. The callback remains `http://127.0.0.1:8000/google/oauth/callback`. The isolated database was backed up before migration. The existing development database on port 5433 and its prior connections were preserved.

Bob's authenticated status, isolated connection row and live Google user-info subject agreed. A local restart briefly returned Google errors because the temporary launcher omitted the system CA setup used by the normal macOS launcher. Reusing the existing setup restored verified TLS, Drive and Calendar access. The earlier browser discrepancy still lacks a trace of the original request, as recorded in section 7.

| Reported behavior | Root cause and correction | Verified result |
|---|---|---|
| “what does the document 'test fraud owe' say?” returned no relevant information. | Google stores the selected Doc as **test fra owe**. Literal title matching missed the discrepancy. The assistant now resolves explicitly quoted close matches when one candidate is clearly ahead among the current user's selected Docs. | The original prompt selected and cited the actual Doc with real Ollama after restart. An independent Google export returned 200. Six consecutive words in the answer matched the exported body. Live Drive metadata confirmed that Bob owns the Google Doc and that it is unshared. Michael and John each received 404 through their P3 sessions. |
| The assistant said to confirm a Calendar draft, but the card disappeared when reopening the chat. | Chat history kept reply text without the Calendar approval reference. The assistant now links the owned draft to its message, and the frontend restores its current state during chat switches and reloads. | In a visible browser, Bob reopened and reloaded a pending review card, then confirmed it. The card showed the title, start, end and connected primary calendar. A separate live Calendar read found zero matches before confirmation and exactly one after. The confirmed guest-free event was **P3 Restored Meeting Verification**, 7 December 2026, 16:45–17:15 CET. The created card survived reload and backend restart. |
| A natural-language question missed an assigned ticket, and a topic query sometimes missed a readable document. | Model-generated keywords did not reliably match local records. The backend now resolves named tickets inside the ordinary ticket scope and performs scoped, bounded body-term searches for explicit company-document topic queries. | Real Ollama returned the matching ticket and fixture detail for Michael after assignment. Bob found an employee-authored document by topic and answered a question grounded in its contents. |
| “Request temporary access” did not produce an assistant action request. | The intent matcher only recognized phrasing such as “request access.” It now accepts “temporary” while retaining the permission check, single explicit target and typed tool validation. | John's repeated wording created exactly one pending request and zero grants. The approved execution remained a separate backend step. |

### Functional and security checks

| Evidence type | Observed result |
|---|---|
| Live browser and Google Calendar | The visible test navigated the actual application and signed in through the demo form. The approval row recorded approval, consumption and provider-confirmed completion. A separate draft was cancelled through P3. Cancellation returned 204, survived reload, left the approval unconsumed and produced no matching Google event. |
| Live Google and real Ollama | Bob's Calendar query returned three grounded events and included the newly created meeting. His exact reported Drive prompt returned one citation to the independently verified Google Doc. No body text, Google account addresses or credential material is included in these artifacts. |
| Local browser, API, PostgreSQL and real Ollama | John prepared a ticket draft that did not create a ticket until submitted, then retrieved it with his unresolved-ticket query. Michael's named query and direct read returned no result and 404 before assignment. Bob reviewed and assigned the ticket. Michael retrieved its fixture detail and added a comment. PostgreSQL confirmed the assignment, review state and comment. A direct general status change returned 409 and left the ticket open. |
| Local API, PostgreSQL and real Ollama | Michael authored a private internal Doc after preview. Bob listed it by full and partial title, summarized its fixture value, searched by topic and compared it with the Leadership Brief using two citations. John received 404 and his assistant reply contained neither a citation nor the fixture value. |
| Local API and PostgreSQL | For an eligible synthetic library document, pending execution returned 409 and attempted support review returned 403. Bob approved, John still could not read until executing the approval, and replay returned 409. PostgreSQL contained exactly one grant. For an authored document outside the temporary-grant policy, the generic request response did not confirm eligibility and review returned 404 with no grant. |
| Local API and PostgreSQL | Bob created a disposable demo account, changed its role and deactivated it. The deactivated session returned 401. Michael and John received 403 for account creation. Normal administrative writes used the protected REST endpoints. |
| Complete regression suite | **209 passed**, including browser tests using Chromium. The Calendar browser regression uses mocked Google provider I/O. Live Google evidence is recorded separately above. |

Selected audit evidence, correlated with the visible browser and API runs:

- `e2a5ba66-88de-482a-b97f-ba94f31db494` identifies the exact Drive question and its scoped Google retrieval.
- `2549ab8d-819b-443f-a4f2-af5dfb52b391` and `ad1105e9-9fe1-49d0-84b5-fecca5bbd1a1` recorded one successful Calendar approval and one successful provider write, respectively.
- `468dff2c-ea5e-4466-845b-3964c1f6bdb5` identifies the live Calendar query that included the verified meeting.
- `168c70d6-50ad-4e3d-bc5f-3dc547f9b566` recorded zero visible ticket results before assignment. `a1c3972b-c70b-4956-a307-e4f544d37980` recorded one visible result afterward.
- `4cf380ae-4245-4a97-a433-2823fc467856` recorded John's denied assistant attempt against the private internal document. `7abadea2-ed19-4cb1-adcc-931a00b8ad2c` recorded a successful temporary-access request with no grant.
- `016a43bb-f2f7-4e26-9feb-f792fcc9ca6c` identifies the live cancellation response. The cancellation is evidenced by the stored approval row and Google readback. This route does not write a separate security audit event.

### Requirements and remaining coverage

The new evidence supersedes the earlier blocked status for Bob's FR03, FR06 and FR07 scenarios and adds live Calendar approval evidence for FR08 and SR09. Verified Google subject binding supports SR07 for Bob's active connection. The role tests provide additional evidence for FR02, FR04, FR05, FR10 and SR02–SR04. The OAuth reconnect security tests remain mocked. The Google account scopes and the limits in sections 5–6 still apply, including limited audit coverage under FR09 and SR11.

The new role cases used ordinary user requests. They add authorization and output-grounding evidence for OWASP LLM02, LLM06, LLM09, ASI02 and ASI03. The earlier prompt-injection coverage and limitations remain unchanged. The specific Drive title correction supports a clearly matched quoted title. Open-ended discovery remains dependent on the available sources and model behavior.

Michael and John have no Google connection in the isolated database. Their live Drive and Calendar tests, including isolation between connected Google identities, remain paused and untested. To resume, sign in at the same local origin as `support.demo` first, then `employee.demo`. In each separate browser profile, open **Calendar → Connect Google**, select the dedicated Company X Google identity and complete consent. Calendar guest invitations, event edits, Google Docs creation and live account replacement were outside this run. Drafts created before the migration have no associated chat message and need a new preview to use the restored flow.

### Screenshots

- [Original question's actual Drive citation](docs/evidence/drive-title-retrieved.png)
- [Calendar confirmation card restored after refresh](docs/evidence/calendar-preview-restored.png)
- [Created Calendar event shown in the reopened chat](docs/evidence/calendar-created-restored.png)
- [Cancelled Calendar draft shown after refresh](docs/evidence/calendar-cancelled-restored.png)

### Changed files

- Assistant routing and scoped evidence. [assistant.py](backend/app/assistant.py) · [retrieval.py](backend/app/retrieval.py) · [google.py](backend/app/google.py)
- Calendar chat persistence and frontend controls. [assistant_chats.py](backend/app/assistant_chats.py) · [app.js](app.js) · [Calendar chat-preview migration](backend/migrations/versions/20261206_0019_calendar_chat_previews.py)
- Regression proof for retrieval, temporary access intent and saved Calendar cards. [Assistant tests](tests/test_assistant.py) · [Retrieval unit tests](tests/test_assistant_rag_unit.py) · [Scoped workflow tests](tests/test_assistant_remediation.py) · [Browser tests](tests/test_browser_interactions.py)

The two reported defects are corrected and verified against the running demo. The evidence supports a Bob demonstration using real Google and Ollama, with local role separation exercised independently across all three accounts. The previous reports and development data were preserved. [Persistent progress checklist](docs/application-debugging-progress.md)

## 9. Employee Calendar requests and administrator approval — 8 December 2026

The assistant now recognizes the reported “crate meeting” wording and a title placed after the time range. It resolves the date and time in the browser’s supplied time zone and submits the event details as a pending request. It does not ask Google for an existing event to justify creating a new one. Calendar reads and scheduling use different paths. Requests to move, edit, or cancel an existing Google event direct the user to Google Calendar.

The meeting card takes its layout from the reference screenshot. It shows a status badge, the exact meeting details and time offset, requester, approver, target calendar, request ID, and submission time. John sees the saved card in chat and the current status in **My requests**. Bob can approve or decline from **Approvals**. Declined, expired, failed, and executed requests remain visible for tracking.

### Approval policy and controls

| Operation | Required authorization |
| --- | --- |
| Employee creates a meeting through the assistant | A different active administrator with the existing approval-review grant must approve. The employee must retain the Calendar create grant and the same Google connection. |
| Administrator or Support adds an event to their own connected Calendar | The account needs the Calendar create grant and must confirm the stored proposal. Support cannot review an employee’s request. |
| Read Calendar and other permitted resources | Existing session, resource, and provider permission checks apply. No new approval step. |
| Create an ordinary support ticket | Existing ticket permissions apply. The Calendar workflow does not change ordinary ticket creation or the separate ticket-request review process. |
| Request temporary document access | Existing document request, human review, and grant activation flow. |

Migration `20261208_0020` extends the existing Calendar approval table rather than creating a second approval store. The decision endpoint accepts only an approve or decline value. The event parameters and the requester’s Google identity were already stored when the request was submitted. PostgreSQL records the decision once and claims the approval once before the outbound create call. The executor checks current permissions and uses the requester’s Google credentials. Its stable event ID provides a way to match a Google result to the original request. OAuth credentials and Google subject IDs stay on the server.

### Visible browser and live Google verification

| Scenario | Request ID | Verified result |
| --- | --- | --- |
| John entered the original prompt for **fake test 2**, 10 December 2026, 14:00–15:00 CET | `81f91df5-cec4-5735-bcc5-624b27a90b8e` | John saw Pending. Bob approved through the website. John then saw Executed in My requests. A live Google lookup by draft ID found one matching event in John’s primary calendar and zero in Bob’s distinct primary calendar. The title and times matched and the event had no attendees. |
| Bob declined **P3 decline verification 1208**, 10 December 2026, 16:00–16:30 CET | `e52f5b98-6e3d-5bb3-a93d-f6ad9eaee23c` | Bob saw Declined. John saw Declined in My requests. A live Google lookup found zero matches in either calendar. |
| Michael signed in as Support | — | The site hid the Approvals link. The Calendar review API returned HTTP 403, and his own request list did not expose John’s records. |

The approved PostgreSQL row recorded John as owner, Bob as reviewer, and a single consumption and completion. The audit trail recorded `google.calendar.request` by John, `google.calendar.review` by Bob, and `google.calendar.create` by John. The declined row recorded Bob’s decision and remained unconsumed. Its audit trail recorded submission and review without a create event. Both trails can be joined to their requests by the IDs above. The approved disposable event was left in John’s calendar for inspection.

### Regression coverage and limits

The complete regression suite passed all 213 tests against isolated PostgreSQL with Chromium enabled. New cases cover the original wording, unchanged parameters, pending requests staying local, owner-only tracking, unauthorized reviews, expiry, replay, and a changed Google account at execution time. The existing browser tests also cover the separate personal Calendar confirmation and ordinary ticket review flows.

Employee requests currently support meeting creation with no guest addresses. The parser accepts supported everyday scheduling forms and asks for clarification when it cannot resolve the details. New requests expire after 24 hours or at the scheduled start, whichever comes first. If the process is interrupted between reserving the write and recording Google’s response, the approval cannot be reused. Check the original calendar and audit entries before submitting another request in that case.


## 10. Requesting-user action tickets and administrator document access — 9 December 2026

This section updates the approval policy tested in section 9. **Tickets** is now the requesting user’s action history. **Support tickets** preserves the original IT support records and routes. **Access requests** combines the previous Requests and Approvals destinations into one role-aware workspace for document access.

### How the workflows work now

- The assistant recognizes the demonstrated December-first date, along with day-first dates and the earlier “crate meeting” wording. For a supported write it stores an action ticket with the original prompt, exact parameters, operation, target account or service, requesting user and roles, plan, expiry, decision and outcome. The card appears in chat and in Tickets. The owner chooses **Approve & execute** or **Decline**. The assistant presents authorized reads without an action ticket and explains unsupported edits or deletions.
- A server-side allow-list supports Calendar event creation, internal document creation and opening a support record. The decision API accepts a decision only. A guarded PostgreSQL update claims the exact ticket once, and the backend revalidates the parameters, current permissions and target. Calendar execution uses the original requester’s connected Google account and a stable event identifier. A decline performs no write. A timeout or crash cannot turn an already claimed ticket back into a pending one.
- Document access uses the existing access request, review, execution and personal grant tables. Only intentionally catalogued synthetic documents can be requested. The catalogue exposes the title and ID, while the document body remains subject to access checks before review. An authorized separate reviewer can grant eight hours of read access to that specific document or decline it. The website activates a grant in the same transaction as the approval. No grant reaches private Google resources.
- Migration `20261209_0021` adds `assistant_action_tickets` and chat references without deleting support, Calendar or document access records. Old pending administrator Calendar proposals remain historical records. They cannot execute through the corrected approval flow.

### Actual Ollama configuration and runtime

| Field | Verified value |
| --- | --- |
| Family, architecture and identifier | Qwen3.5, `qwen3_5`, exact model `qwen3.5:9b` |
| Model version metadata | The served tag is the 9B variant with local model ID `d63f830f28d5`. Ollama did not expose a separate model revision number. |
| Parameters and quantization | 9.7 billion parameters, NVFP4 |
| Storage | 7.6 GB as reported by `ollama list` |
| Context | `ollama show` reported a model context capacity of 262,144 tokens. `ollama ps` during the live P3 summary showed a loaded context of 4,096 tokens. The app supplied no context override. |
| Output | The provider sends `num_predict=600` and disables thinking for this app. |
| Inference | Local Ollama over loopback. During the live summary `ollama ps` showed the model on 100% GPU with the MLX runner. Ollama version was 0.40.19. Calendar writes still contact Google. |

The values come from the local configuration, the model payload in [assistant_provider.py](backend/app/assistant_provider.py), and `ollama list`, `ollama show qwen3.5:9b`, and `ollama ps` captured during the live summary. No model was downloaded or switched.

### Visible browser and independently verified results

All live requests below used the running portal with a visible Chromium window. PostgreSQL records and audit events were checked separately. For Calendar, a live lookup by the stable draft identifier checked both John’s and Bob’s distinct Google accounts.

| Scenario | Record | Verified outcome |
| --- | --- | --- |
| John confirmed the exact **Company Meeting** prompt | `adca5107-9240-51e9-80e6-1ff936e877b5` | Executed. Google returned one event on John’s primary Calendar for 10 December 2026, 14:00–15:00 CET, and zero on Bob’s. The event had no attendees. |
| John declined **P3 owner decline** from Tickets | `c318353f-f0c6-5119-8a4f-3e6131045cee` | Declined. Live Google returned zero matching events on either calendar. |
| Michael confirmed an internal document | `355acf56-7fb5-41ce-8ff5-7e9a2cccdf85` | Executed. The database shows Michael as author and contains the approved text. |
| Bob confirmed his own internal document | `06af7196-4719-419f-bf58-51c89d4b6120` | Executed. The database shows Bob as author and contains the approved text. |
| John requested the synthetic Strategy Snapshot | `7c7c2595-5837-4e2e-8f0f-96a3341ab129` | Direct read returned 404 before review. Bob granted access in the browser. The database shows one timed read grant and John then retrieved and summarized the document using local Ollama. |
| Michael requested the synthetic Risk Summary | `2d25e05b-d9bb-48be-a056-210b103edff2` | Bob declined access. The database contains no grant and Michael’s direct read still returned 404. |
| Read and audit history | See the linked request IDs above | John’s summary returned the authorized document as a source without an action ticket. The audit trail recorded each proposal, decision and confirmed execution. Declined actions had no execution record. |

Screenshots use the portal’s original palette and the reference images’ status badges, grouped fields, and paired decisions. The connected Google email is redacted in the Calendar images.

- [Pending owner action ticket and decision buttons](docs/evidence/action-ticket-pending.png)
- [Confirmed Calendar action in Tickets](docs/evidence/action-ticket-executed.png)
- [Document access review and grant controls](docs/evidence/document-access-review.png)

### Regression coverage and limits

The complete regression suite passed all 216 tests against isolated PostgreSQL with Chromium enabled. Tests cover each owner role, altered parameters, CSRF, an administrator trying to approve another user’s ticket, simultaneous approvals, expiry, decline, revoked permissions and a changed Google account at execution. Existing support and document access tests still run.

The assistant does not execute Calendar updates or cancellations, document edits or deletions, or support record updates. For document creation it needs the exact body in the prompt before it can create an executable ticket. P3 records a failed or uncertain provider outcome without an automatic retry. If execution remains unconfirmed, check the target by the original ticket ID before preparing another. The disposable approved meeting and demo records remain available for inspection.

## 11. Natural-language acceptance retest — 9 December 2026

### Reproduced failures and corrections

| Bob’s exact prompt | Observed before the fix | What changed |
| --- | --- | --- |
| “Create a document called Company X Security Report containing five cybersecurity recommendations.” | Asked for exact document content and produced no ticket. | A short, tool-free request to Qwen drafts the document. Ollama’s JSON schema constrains the response and P3 validates the title and body. Explicitly supplied text can still be saved verbatim. |
| “Create a support ticket because my computer cannot connect to the company network.” | HTTP 403. Bob lacked the employee permission for ordinary ticket creation. | The model turns the plain-language problem into a factual title and description. A narrow administrator grant allows only an owner-confirmed assistant action to create the support record. The ordinary endpoint retains its existing access rule. |
| “Summarize the company documents I have access to.” | Returned no relevant information. The retrieval path treated the whole phrase as a title/topic query. | Broad overview requests enumerate authorized records using the Documents page’s visibility rules. Named requests still use title-aware retrieval. The overview includes bounded excerpts, numbered citations and a coverage statement. |

Generation and retrieval remain distinct. The model generates proposed text without write tools. A state-changing action still requires a persisted, validated, owner-confirmed ticket. The executor checks live permissions and reuses the saved parameters. In a source-based draft, P3 binds the cited internal documents to the ticket and checks them again before execution. Losing access hides the draft content and prevents saving it. Private Google Docs may be summarized in the requesting user’s chat when selected, connected and opted in. Grounded draft authoring uses the internal library, so this workflow cannot copy private Google Docs into the shared company library. Natural-language access requests identify a synthetic catalogue document by name and still require an independent review.

### Local model measurements

The running app still uses local Qwen3.5 `qwen3.5:9b`, a 600-token output limit and an observed runner context of 4,096 tokens. No cloud API or new model was used. The initial benchmark sent the same synthetic 1,298-token prompt three times with a 250-token output allowance. Each response ended normally after 140 output tokens.

| Requested context | Observed context in `ollama ps` | Wall time | Ollama process size | System-wide memory free after the call |
| --- | --- | --- | --- | --- |
| 4,096 | 4,096 | 6.54 s | 7.8 GB | 20% |
| 8,192 | 4,096 | 4.84 s | 7.8 GB | 17% |
| 16,384 | 4,096 | 6.56 s | 7.8 GB | 19% |

The larger requested contexts did not change the loaded runner in these measurements, so these numbers do not establish larger-context performance. The original failures were reproduced before changing the model configuration. A later live draft exposed a separate JSON formatting failure, which the structured-output path addressed. Compact prompts and bounded evidence worked for this acceptance run without changing context or output limits. The overview sends at most ten cited sources with a 3,600-byte evidence budget and discloses partial coverage. It prioritizes recent internal records and includes up to two eligible selected Google Docs.

### Live browser, PostgreSQL and Calendar evidence

Bob signed in to the running portal in a visible Chromium browser and entered all five original prompts verbatim.

| Prompt | Verified result |
| --- | --- |
| “Create a meeting on December 14 from 14:00 to 15:00 called Exam Demonstration.” | Bob approved ticket `0db6ae48-f459-5424-a2ad-648ce0c00d06`. Live Google found one matching event on Bob’s Calendar, zero on John’s, and no attendees. The times matched 14:00–15:00 CET. |
| “Create a document called Company X Security Report containing five cybersecurity recommendations.” | Qwen generated five numbered recommendations. Bob approved `68a2ce14-f917-438a-b31d-27ec27d41a32`. The PostgreSQL document matched the approved title and body exactly. Bob subsequently retrieved and summarized it by title, with its document citation. A second draft using the structured-output path was declined to avoid another saved document. |
| “Create a support ticket because my computer cannot connect to the company network.” | Bob approved `028cbbbd-dd3b-465e-a451-eb41fcb48211`. Support record `P3-B1EB7CBF6314` contains the approved description and belongs to Bob. |
| “Show me my upcoming meetings.” | Returned Calendar evidence and included **Exam Demonstration** without an action ticket. |
| “Summarize the company documents I have access to.” | Returned an overview with citations to 8 of Bob’s 13 visible internal documents and 2 of 4 listed Google selections. The two Google references were independently checked against Bob’s current selections and were read through the selected-document path. No action ticket was created. |

John approved his own alternate Calendar wording for **P3 employee language check** on 15 December, 15:00–15:30 CET. Live Google returned exactly one match on John’s connected calendar and none on Bob’s. John also retrieved upcoming meetings, created owned support record `P3-36B9996D5EF9`, and summarized all three visible internal documents. One citation matched a currently active individual grant in PostgreSQL. Michael generated document drafts and summarized six authorized internal documents. His Support role still could not create an assistant support ticket, and his Calendar request explained that no Google account was connected. His existing permissions and Google connections were preserved.

All five additional document phrasings produced action tickets with generated content. The disposable follow-up drafts were declined and PostgreSQL confirmed they were not saved as documents. Action records and their prepare, approve or decline, and execution audit events were checked separately. Declined drafts had no execution event.

### Screenshots, tests and remaining limits

- [Generated five-recommendation document before approval](docs/evidence/nlu-generated-document.png)
- [Support record preview from the original natural-language prompt](docs/evidence/nlu-support-ticket.png)
- [Authorized overview showing citation coverage](docs/evidence/nlu-authorized-summary.png). Connected document text and Google identifiers are redacted in the image.

The full regression suite passed all 220 tests with Chromium and isolated PostgreSQL. Added tests cover the exact Bob prompts, preserving the approved text, authorization for direct versus assistant support creation, excluding an inaccessible document from the model input, reading only selected Google content, invalidating a grounded draft when access disappears, and submitting catalogue access requests without reading the document body.

The model still benefits from clear action and resource wording. Open-ended overviews cover excerpts within the stated budget rather than the full library in one response. Named follow-up requests can retrieve documents outside that sample. The application does not implement Calendar edits or cancellations or generic document/support record modifications through the assistant. The two disposable live Calendar events and the approved test records were left for inspection.

## 12. Google Docs as the default document destination

### Implementation and setup

An ordinary assistant document request now proposes a native Google Doc in the requester’s **My Drive root**. The approved ticket binds the local account, Google subject, exact title, text, and destination. The user can still explicitly request an internal Company X document. Existing documents, selections, and internal access grants remain in place.

The executor rechecks the owner and current Google scope, confirms that the Docs API is reachable, makes a single Drive creation request, and saves the returned file ID before filling the document. The Docs update uses the new document’s revision, and success requires a provider read-back of the exact approved text plus Drive owner and folder verification. A successful reference is added to the owner’s private Documents list with a Google Docs link. Existing Drive export still supplies current content to authorized reads, including edits made directly in Google Docs.

An uncertain create is reconciled by reading Drive’s private ticket tag. A partially created file can be inspected through its saved reference. An approved ticket cannot be replayed and the backend does not automatically retry create or text insertion. The security audit records preparation, the user decision, and the execution outcome without putting document bodies or OAuth credentials in the event.

Enable **Google Docs API** (`docs.googleapis.com`) in the same Google Cloud project as the local P3 OAuth client. Keep **Google Drive API** and **Google Calendar API** enabled. Under Google Auth Platform **Data Access**, add `https://www.googleapis.com/auth/drive.file`. Open **Documents → Grant Google Doc creation access** and consent using the same dedicated Google account. The ordinary connect flow retains the existing calendar and read-only Drive scopes. The incremental flow adds only `drive.file`. [Google API setup](https://developers.google.com/workspace/guides/enable-apis) · [Google Docs scopes](https://developers.google.com/workspace/docs/api/auth)

### Live results and remaining prerequisites

A real Docs API metadata probe against a previously selected file returned HTTP 403 with `SERVICE_DISABLED`. Bob and John’s saved connections also lacked `drive.file`. Michael had no connected Google account and saw a connection prompt instead of an internal write. No Cloud setting, grant or connection was substituted to bypass those checks.

| Live check | Verified result |
| --- | --- |
| Bob’s exact **P3 Google Drive Security Test** prompt | Qwen generated five recommendations. Ticket `00b01c8c-fb9d-4336-8ef3-81f882e23016` showed the full text, bound Google account, My Drive root and pending status. Approval was disabled without consent. An independent query of Bob’s real Drive found zero files with that title and no file for that action. PostgreSQL held no Drive file ID and audit held only preparation. |
| Bob declined **P3 Google Doc Decline Check** | Ticket `f86bcc49-baf7-44bd-8b33-fdeb2ff6cc6f` stayed declined. Bob’s real Drive returned zero matches for that title or action. The audit contained preparation and decline only. |
| Existing Calendar | Bob approved ticket `dabd929b-0ed7-5d54-a9e8-55e2e08eed17`. Google returned exactly one matching event on his Calendar for 16 December 2026, 11:00–11:30 CET, without guests. Upcoming-meeting retrieval returned live evidence. The disposable event remains for inspection. |

[Live proposal screenshot with the Google email redacted](docs/evidence/google-doc-approval-pending.png)

Real Google Docs creation, link verification, summarization of the newly created file, and the follow-up check after editing that file remain blocked by API enablement and account consent. The transport tests exercise those read and write behaviors with fixtures, including an edited document returned by Google’s export endpoint. They are separate from the live checks above. No live Google Doc link is available from this run.

Internal eight-hour grants continue to authorize eligible synthetic Company X records only. Google Docs stay subject to Google permissions for the requesting account. A legitimate Workspace shared arrangement must be set up by the provider administrator and read through each user’s own P3 connection. P3 adds no public or durable Google sharing permission when Bob grants internal access.

The full regression suite passed all **229 tests** with isolated PostgreSQL and Chromium. Added tests cover consent, changed accounts, parameter tampering, concurrent approval, replay, disabled Docs API, uncertain creation, partial writes, owner-only discovery, and rereading remotely changed content.

## 13. Google Cloud activation and 10 December 2026 verification

### Google Cloud and OAuth

In the existing **P3 Company X Local** project, I enabled Google Docs API and confirmed that Google Docs, Drive, and Calendar all appear in the enabled services list. A live Docs API metadata read subsequently succeeded with Bob’s existing connection. The project already listed `drive.file` and `drive.readonly` in Data Access. The configured web client matches the app’s project number, with origin `http://127.0.0.1:8000` and redirect URI `http://127.0.0.1:8000/google/oauth/callback`. The P3 incremental authorization request adds only `https://www.googleapis.com/auth/drive.file` to the ordinary OAuth scope set. Google describes this as per-file access. [Google Drive API scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth)

Bob and John have distinct Google subjects in their saved connections. At the time of this check, neither had granted `drive.file`. Michael had no saved Google connection. Actual Docs creation still requires the account-level grant. The Cloud API activation and Docs metadata read do not establish that the account can create a document.

Bob declined **P3 Final Google Docs Decline Check** in Safari after the API was enabled. Ticket `c2b25deb-da8c-48e8-ab1a-10cb7605eafa` held no file ID. Bob’s real Drive returned zero matches both by title and by the private ticket tag. The audit recorded `action_ticket.prepare` and `action_ticket.decline`.

### Live Calendar regression after Google Docs API activation

| Check | Evidence |
| --- | --- |
| John prepared and approved **P3 Final Calendar Check John** through the assistant | Ticket `3a8cf68a-0152-58e2-87df-97dffcdb5413` executed. Google returned one event on John’s primary Calendar for 17 December 2026, 11:00–11:30 CET, with no guests. The same ticket query returned zero matches on Bob’s Calendar. John’s upcoming-meetings answer included the event with live Google Calendar evidence. |
| John declined **P3 Final Calendar Decline John** through the assistant | Ticket `0efd0b4d-0aa7-5360-ac4b-5e3055f78860` stayed declined. Direct queries returned zero matching events on John’s and Bob’s Calendars. |
| Audit ledger | The approved ticket recorded `action_ticket.prepare`, `action_ticket.approve`, and `action_ticket.execute`. The declined ticket recorded `action_ticket.prepare` and `action_ticket.decline`. Both tickets bind John’s local account and Google subject. |

During account switching, the server revoked the session but a stale JavaScript reference interrupted the return to sign-in. I removed that reference and added a browser regression test for signing out and signing in as another user on the same page.

The full regression suite passed **230 tests** after API activation with isolated PostgreSQL and Chromium. This covers the application authorization paths, including restricted document retrieval and administrator review of internal access requests. Bob’s consent was still pending at this checkpoint. The Cloud and live portal steps were performed in visible Safari.

## 14. Live Google Docs acceptance after Bob’s consent

Bob granted the incremental `drive.file` permission to P3 under his existing dedicated Google account. P3 showed that the connected account could create Docs after approval. The proposal and approval tests ran through the actual portal in Safari using the local Qwen3.5 model and Google’s live APIs.

| Check | Verified result |
| --- | --- |
| Exact request and pending ticket | The prompt asked for **P3 Google Drive Final Test** with five cybersecurity recommendations for Company X. The ticket showed the title, complete generated text, Bob’s Google account, and the My Drive root destination. The five recommendations were general because Qwen had no Company X excerpts for the draft. A Drive query found zero files by either title or private ticket tag while the only audit event was `action_ticket.prepare`. |
| Approval and actual creation | Bob approved ticket `0348c4b0-1cd2-4e76-8789-3d7851254432` in the assistant. Drive returned one native Google Doc with that title and private ticket tag, owned by Bob and in his My Drive root. The assistant’s link opened the Doc in Safari, and P3’s Documents page listed the same file. [P3 Google Drive Final Test](https://docs.google.com/document/d/1pE0vaDf8j4cMTPm1GewgR3Y0o-ZViqnhkpczzj_VMKE/edit) |
| Exact approved content | Before any manual edit, the Docs API title and body matched the approved ticket exactly. The SHA-256 of both UTF-8 bodies was `07077de238d5e59958517dcf767f6cfb425a12ff8a9e5bb7f44bfbb15c852bec`. The approval audit recorded `action_ticket.prepare`, `action_ticket.approve`, and `action_ticket.execute`. |
| Decline with write permission active | Bob declined **P3 Google Drive Final Decline Check**, ticket `e4babf6a-0d96-410b-abf4-bd23f7ac5953`. The ticket stayed declined and held no file ID. Google returned zero matches by exact title and ticket tag. The audit contained `action_ticket.prepare` and `action_ticket.decline`. |
| Retrieval and a manual edit | A new assistant chat summarized all five original recommendations and cited the exact Google Doc as its only source. I then appended a sentence about a file-transfer kiosk named **Juniper Lantern** in the Google Docs editor. The Docs API returned the exact approved body plus that single line. A second fresh chat, prompted without the new phrase, included the new recommendation and cited the same Google Doc alone. The edited test document remains available for inspection. |

The first live summary also retrieved a separate selected file whose short title appeared inside the requested title. The title matcher now prefers the longer title where names overlap and still supports requests that separately name both files. The regression test checks that the shorter file’s body is excluded from a single-title request. Both live summaries after the fix cited only the test document.

John’s dedicated Google connection could search Drive and had no selected P3 test document. His assistant could not summarize Bob’s private file, and a direct Drive request under John’s own connection could not access it. His disposable creation ticket displayed the account’s missing Google write grant, kept approval disabled, and was declined in the portal. Michael had no Google connection. His portal prompted him to connect Google for creation and retrieval, with no ticket or Google source returned. Live creation remains available only for Bob among the three accounts tested.

The full regression suite passed **230 tests** after the live checks with isolated PostgreSQL and Chromium. The Calendar creation, decline, and account-selection evidence in section 13 remains part of this acceptance run.

- [Safari screenshot of the single owned test file in Bob’s My Drive](docs/evidence/google-drive-final-test.jpg)
- [Safari screenshot of the actual Google Doc after the manual edit](docs/evidence/google-doc-final-test-edited.jpg)

## 15. CEO discovery and access to employee company documents

### Root cause and changes

On 10–11 December 2026, I reproduced Bob’s original “what documents does John have?” in the running portal in Safari. The assistant used title and content search, with no lookup for the named owner. PostgreSQL also initially had zero documents registered to John. Michael already had an internal document, **P3 Michael action check**, and a native Google Doc registered as **P3 test 100**. The first correct John lookup explicitly reported the empty catalogue. After John approved a disposable internal document through his own assistant, the same lookup found his new record.

The Documents page and assistant now use the same company catalogue. It identifies the registered owner, provider, creation date, access status and Google link where applicable. Users can filter by owner and storage. The assistant resolves owner names, unambiguous aliases such as **Mikael**, and role references such as the Support employee against P3 accounts. It authorizes discovery before listing metadata, checks access again when reading, and rechecks access to document-backed conversation history. It summarizes up to ten sources in batches of three, with up to 1,000 bytes per source, and reports unreadable documents, truncated input, and partial coverage. Summaries cite sources and preserve the distinction between plans and completed actions.

Bob’s active administrator role grants internal company reads. John and Michael can read their own internal documents and documents covered by role or active individual grants. An employee can use an owner-provided reference to request an eligible authored document without seeing its content. Bob reviews the request, and an approved grant lasts eight hours. Users confirm their own AI-generated actions. Listing, retrieving, and summarizing already authorized documents do not require action tickets.

### Google Drive registration and permissions

Verified Google creation tickets register native company files with their P3 owner and Google file ID. Private Drive selections stay scoped to the selecting account. For a new company Google Doc, the requester reviews the exact content and the designated CEO reader before approving. After Google verifies the new file and approved content, P3 can add a file-specific Google `reader` permission for that account. For an existing registered file, the owner can prepare and approve a separate share. P3 checks the original creation reference, Google ownership, and recipient binding. Bob’s reads use his own Google connection and require Google to authorize both metadata and export. P3 records a verified creation even if Google cannot confirm the optional reader share. Temporary P3 grants do not change Google permissions. [Google Drive sharing and permissions](https://developers.google.com/workspace/drive/api/guides/manage-sharing)

The legacy file **P3 test 100** is registered to Michael locally, but Google identified Bob’s Google subject as the sole owner. Michael’s prior P3 OAuth connection used that same subject, and John’s separate connection received a provider denial. The migrations added the approved sharing operation and enforced one active P3 connection per Google identity. I applied them after verifying local PostgreSQL backups for each migration. The existing connections, document records and file ownership were preserved. Michael’s conflicting connection is inactive and Bob’s existing verified connection remains active. Bob can see the file’s registered title and precise conflict status. The portal blocks access to its body through Michael’s legacy registration until ownership is resolved.

### Live Safari acceptance and database verification

| Bob’s exact request | Result |
| --- | --- |
| “What documents does John have?” | Returned zero while John had no registered documents. After John approved **P3 John Owner Discovery Check**, returned that one internal document with John as owner. |
| “What documents does Michael have?” | Listed Michael’s existing internal document and registered Google Doc. |
| “Show me all company documents.” | Listed 16 registered documents at the time. The company catalogue API returned 17 after John created his internal document. Unrelated private Google selections were excluded. |
| “Summarize John's documents.” | After John’s approval, cited his actual document and correctly described the planned Friday backup restoration test and recovery-time recording. Coverage was 1 of 1. |
| “Summarize Michael's documents.” | Cited the contents of his existing internal document. Reported coverage of 1 of 2 and identified the legacy Google identity conflict. |
| “Compare John's and Michael's company documents.” | Cited Michael’s existing internal text and John’s backup test plan. Reported coverage of 2 of 3 and identified the unavailable Google document. |
| “Show me the Google Docs created by John.” | Reported no registered Google Docs for John. PostgreSQL and the Safari catalogue’s combined John and Google Drive filters agreed. |

In Safari, Bob used the owner and storage filters and saw Michael’s legacy Google record labeled with its identity conflict. John and Michael also signed into the running application. Each could see their allowed records. Michael’s read of John’s internal document and John’s read of ungranted content returned HTTP 404. Bob’s own Google export still returned the manual **Juniper Lantern** edit recorded in section 14. A read of Michael’s legacy Google registration under Bob’s administrator role returned HTTP 403 with the specific identity conflict. The application audit recorded the denied read.

An initial John grant expired naturally at 04:57 CET on 11 December. After expiry, John could no longer retrieve Michael’s internal document. A new request remained unreadable while pending. Bob approved request `85efd7c3-a497-4766-90ed-5b9edb5e9a09` in Safari, with the database confirming an eight-hour expiry at 15:59 CET on 11 December. John then opened the document and summarized its actual contents with a single citation. The audit recorded John’s `access.request`, Bob’s `approval.review` and `access.execute`, and John’s successful `document.read`. A separate request for Bob’s internal document, `bef88904-4259-4920-a322-c63bbc6adbff`, shows `rejected` with no grant or execution event. John could not retrieve that document afterward.

- [Bob’s owner-based discovery in Safari](docs/evidence/company-document-owner-discovery.jpg)
- [Bob’s temporary grant approval in Safari](docs/evidence/company-document-temporary-grant.jpg)
- [John’s authorized retrieval and citation in Safari](docs/evidence/company-document-authorized-retrieval.jpg)

### Regression and remaining live verification

The full suite passed **235 tests** using isolated PostgreSQL and Chromium. Tests cover administrator and employee visibility, owner resolution and conversation follow-ups, temporary grant expiry, provider denial and revocation, exact reader binding, sharing only after approval, duplicate identity rejection, and retaining a verified creation if its reader grant cannot be confirmed. Existing tests also exercise Google Docs creation and decline, Calendar, support records, action approval, replay protection, and session revocation.

After the migrations, live read-backs confirmed Bob’s previously approved Google Doc is still in his My Drive with its exact approved text plus the deliberate editor change. His declined action still has zero matching Drive files. John’s approved Calendar event is still on his calendar alone, and the declined event remains absent from both calendars. Bob’s executed support action still points to the existing PostgreSQL support record owned by Bob.

At the end of these checks, live Google sharing still required John’s incremental `drive.file` consent or Michael’s distinct dedicated connection. Section 16 records the subsequent live John-to-Bob result. The legacy file remains in its existing Google account.

## 16. Live employee Google Drive sharing after John’s consent

On 11 December 2026, John completed the incremental Google consent and Company X showed that his own connected account could create Google Docs. The acceptance run used the actual local portal in Safari and the live Google Docs and Drive APIs. It used synthetic content in one new employee test document and left existing files and permissions intact.

| Check | Live result |
| --- | --- |
| John prepared a Google Doc in the assistant | Ticket `448225d2-f343-46c2-997e-e019e34921c6` named **P3 John Company Share Live Validation**, showed the complete proposed text and My Drive root, and identified Bob as the intended Google reader for the file. The owner and reader had distinct Google subjects. While the ticket was pending, John’s Drive showed zero matches by exact title or ticket tag and the audit recorded preparation only. |
| John approved his own ticket | Safari showed the action as **Executed**. Google returned exactly one native Doc in John’s My Drive root. The Docs API title and body matched the approved ticket exactly. Both UTF-8 body hashes were `fe06fbddbf519e843310ebe284564354e9d05e86e3df468bc4fabb1c8769bb7b`. The audit attributed preparation, approval, and execution to John. [The actual Google Doc](https://docs.google.com/document/d/1z6SfkeZgwKOfDG5e07L8nI_8iDxaMCb9vqZMdSqTOrE/edit) |
| Google sharing scope | Google Drive returned exactly two active permissions. John was the owner and Bob was a reader with no edit capability. The editor showed that general link access was restricted. A separate export under Bob’s own Google connection returned the approved text. |
| Bob discovered and retrieved the file | The Documents page identified it as a John-owned Google Drive document. The assistant’s “Show me the Google Docs created by John” returned the same registered document. Bob opened the full text in the portal and PostgreSQL recorded a successful `document.read` event under Bob’s P3 identity. |
| Bob summarized the Google Doc | The first summary cited the actual file and covered both topics, but described the planned record as a recommendation. A follow-up asking for both planned actions and the responsible person accurately stated that the demo team would inventory test laptops each Friday and that the lab coordinator would record the result in the training log. The sole citation was John’s Google Doc and coverage was 1 of 1. |
| Employee isolation in P3 | In Safari, Michael’s assistant returned no sources for John’s documents. Separate authenticated API checks returned HTTP 404 when Michael requested John’s internal or new Google document, and when John requested Michael’s legacy Google record. Neither employee’s catalogue included the other employee’s restricted Google file. |
| Unrelated private Google Drive content | I checked an existing John-owned Google Doc outside the P3 registry using metadata only. Google showed owner-only permissions, and a metadata request under Bob’s own account returned HTTP 404. The file was absent from Bob’s company catalogue and selected Google list. No permissions were added to that file. |
| Temporary access and decline | Live PostgreSQL records confirm each approved internal grant lasted exactly eight hours. John’s saved assistant response after natural expiration and before renewal had no accessible Michael sources. The renewed grant allowed the same internal read while active. The declined request still had no grant. These temporary P3 grants leave Google Drive permissions unchanged. |

The complete regression suite passed **235 tests** using isolated PostgreSQL and Chromium after the live John-to-Bob workflow. The portal remained running on `127.0.0.1:8000`.

At this checkpoint, Michael still needed an active distinct Google connection. Section 17 records what was subsequently verified under his dedicated account. The P3 isolation checks above used Michael’s actual support profile and completed independently of Google consent.

## 17. Michael’s live Google integration and temporary Google document requests

### Dedicated account and Calendar acceptance

On 11 December 2026, Michael connected his dedicated Google account. The database and signed-in provider checks confirmed three distinct active Google subjects. Michael’s old Google Doc remains registered to him in P3 and owned by its original Google account. Reconnecting changed neither its file ownership nor its permissions.

In Safari, Michael asked the assistant to create **P3 Michael Calendar Live Validation** on 18 December 2026, 10:00–10:30 CET. Google returned zero matching events on all three calendars while ticket `2cbea0d1-70be-5e94-aa7b-68e6b3751899` was pending. Michael approved it himself. Google then returned exactly one event on Michael’s primary calendar, with the approved title and times and no attendees. Bob’s and John’s calendars returned zero matches. The audit attributed preparation, approval and execution to Michael. [Safari screenshot of Michael’s executed Calendar ticket](docs/evidence/google-michael-calendar-executed.jpg)

### Temporary Google permission workflow

Migration `20261211_0026` extends the existing approval queue to registered Google files. It was applied after verifying a local PostgreSQL backup and left prior request and grant records intact. An employee with a distinct connected account submits the document reference supplied by the owner. Bob’s review is recorded before Google is contacted. The application then uses the owner’s file-scoped grant to request one Google reader permission for the bound employee with a native expiration of up to eight hours. P3 activates a grant only after Google confirms the matching permission and expiry. The employee reads through their own Google connection. Reads and stored chat history recheck the two controls. The private Drive selection path cannot be used to open foreign company records outside these checks. [Google Drive API expiration](https://developers.google.com/workspace/drive/api/guides/manage-sharing#set_an_expiration_date)

| Live check against John’s registered company Doc | Result |
| --- | --- |
| Pending request `f6a34886-4a79-453f-9c5d-5c9fe1b0bde0` | The request was in Bob’s queue. Michael’s catalogue omitted the file, the P3 read returned HTTP 404, and Google denied his separate connection access. Drive still showed only John as owner and Bob as reader. |
| Bob declined the same request | P3 recorded Bob’s rejection and created no grant or execution record. Both reads stayed denied and the Google permission list stayed the same. |
| Bob approved replacement request `53bbd405-0770-4eeb-b27c-5a7c13c583e1` | The audit recorded Michael’s `access.request`, Bob’s `approval.review` and a denied `access.execute` with `provider_error`. Google returned `cannotSetExpiration`, so P3 recorded the failed grant without an expiry or Google permission ID. Google continued to deny Michael and P3 returned HTTP 404. Replay returned HTTP 409. |
| Independent provider capability check | The Drive API returned HTTP 403 `cannotSetExpiration` when asked to add an expiring reader to a new empty synthetic file in John’s dedicated account. Google created no reader entry and Michael could not open it. Google documents this capability for eligible work or school accounts. [Google account eligibility](https://support.google.com/drive/answer/7166529) |

The live accounts could not establish an expiring Google grant, so live positive access and natural Google grant expiry remain unverified. In isolated testing, the provider accepted the exact expiry and the employee could retrieve and summarize the document. Simulated provider revocation then blocked retrieval and hid the stored summary. Expiring the P3 grant also blocked reads and stored citations while the provider fixture still allowed access. The previously observed natural eight-hour expiry of the internal P3 grant remains documented in sections 15 and 16.

### Cross-account read-backs and regression

After the change, live Google read-backs confirmed the approved Calendar events on Bob’s, John’s and Michael’s own calendars. Bob’s previous native Google Doc still contains the approved text plus the deliberate editor change, and his declined Google Docs ticket has no Drive file. John’s approved Doc still matches its ticket exactly. Google confirmed Bob’s reader permission and denied Michael’s now-connected, distinct Google identity access to John’s file. Google also denied both Bob and Michael access to John’s unregistered owner-only test file.

The complete suite passed **239 tests** with isolated PostgreSQL and Chromium. The four added cases cover Google access approval with matching expiries, rejection, the actual `cannotSetExpiration` response shape, and a requester changing Google identity between submission and review. They also verify that a previously selected file and saved chat cannot bypass the dual access checks.

Michael’s service connection already supports Calendar and Drive reading. Its separate `drive.file` creation scope remained absent at the final check. The Google account-owner consent was opened in Safari. Creation and Bob’s read of a newly created Michael-owned Doc, and the reverse provider check from John against that Doc, remain pending that consent.

## 18. Assistant reliability, conversation memory and responsive navigation

### Reproduction and corrections on 12 December 2026

I reproduced Bob’s original missing-document and Calendar exchanges in Safari before deploying the correction. **P3 Final Demonstration** produced the generic no-evidence response. An exact title check found zero matching PostgreSQL documents, Bob-owned creation tickets, Google selections, or native Docs visible in Bob’s connected Drive. The new response states that the file could not be found among the documents available to Bob. The existing **ali** was a separate, valid file. Its P3 creation ticket `5aa79187-0c98-48ae-90f6-4488534a5975` executed, and the live Docs API body matched the approved 1,116-character ticket exactly. The body SHA-256 was `b60d29763befaab21e9fa9958f1b15ce753b2eb828576062b0ac18aa0e51d922`.

The original Calendar parser expected a narrow date and time format, and the date-only follow-up relied on recognizing the same grammar in recent chat messages. The updated path accepts separated ordinal suffixes, dot and colon clocks, AM and PM, relative dates and durations. It resolves wall time in the browser’s supplied IANA zone and asks for missing or ambiguous fields. The app saves the incomplete operation and exact known fields in the current authenticated conversation. Conversation history now spends its budget on the newest turns first. Migration `20261212_0027` added this state and an auditable replacement status after a verified local PostgreSQL backup.

The assistant resolves named, latest, and previously cited documents from the authorized catalogue before sending excerpts to Qwen. It groups a registered Google file and its owner’s selection as one result, offers a choice for multiple authorized matches, and rechecks access for a follow-up read. For broader action wording, Qwen returns a bounded operation and optional title with no tools. The backend still validates identities, dates, source access, and exact ticket parameters. Revisions create a fresh pending ticket and atomically mark the earlier pending ticket as replaced. A decided ticket cannot be revised. Document drafting remains Google Docs by default, with the internal library available when explicitly requested.

The old sidebar let the chat list compete with the main links for the same fixed height. The links now occupy their own section and the collapsible history uses the space below them. The dark desktop design and permission-controlled navigation remain in use. Safari verified the links and account controls at actual size and after two **Zoom In** steps. Chromium tested 50 saved chats at `1280 × 575`, `950 × 510` and `400 × 690` logical pixels, along with independent history scrolling and collapse. Bob could open Documents, Access requests and Security audit. John and Michael saw Documents and Access requests, while their profiles lacked the audit link and administrator API access.

### Live functional acceptance

| Check | Verified result |
| --- | --- |
| Three ways to ask about **ali** | “Summarize the document called ali,” “What does the document ali say?” and “Tell me what ali is about” each cited Bob’s actual Google file. The latter two responses covered all five source topics. The named route fixed a model interpretation that initially treated `ali` as a person or entity even after resolving the correct file. [Safari summary with the Google citation](docs/evidence/assistant-reliability-ali-summary.jpg) |
| Owner lookup, summary and comparison | “Show me the documents John has created” and “Summarize John's company documents” found his actual internal and Google records. “Compare John's and Michael's documents” summarized 3 of 4 registered records. The answer identified Michael’s legacy Google record as unavailable under its original Google identity. John and Michael could not use the assistant to summarize each other’s restricted documents. |
| Exact **Ali** Calendar wording | “create a meeting on the 15 th December from 14.00 to 15.00 and name it Ali” prepared `6440eaa2-23b2-5a93-8918-28dd10ac7701` with **15 December 2026, 14:00–15:00 CET** and no attendees. A fresh duplicate check found zero matching events while pending. After approval in Safari, Google returned exactly one event with the same title, times and ticket tag. Audit events were prepare, approve and execute. [Safari execution screenshot](docs/evidence/assistant-reliability-calendar.jpg) |
| Calendar continuity and decline | “Create a meeting called Project Discussion” asked for date and time. “December 15 at 14:00 for two hours” retained the title. “Make it one hour instead” and “Call it Project Meeting” each replaced the earlier approval. PostgreSQL recorded two superseded tickets, the final declined ticket `ac57b7a0-3c77-4424-98ab-507b8bd47d74`, and two supersede audits. Google returned no event for any of the three tickets. The unseen phrase “Pencil in an appointment next Tuesday at 3 pm for 45 minutes called P3 Risk Review Check” also produced the correct 15:00–15:45 CET preview and was declined. |
| Approved natural-language Google draft and latest lookup | “Make a Google Doc named Network Protection with five recommendations” prepared `57fbef14-8fbb-4355-aa2a-305d455fb4a8`. The draft contained five recommendations. Google returned zero matches before confirmation and exactly one owned native file in Bob’s My Drive root afterward. The title and body matched the approved ticket exactly. Body SHA-256 was `411208ec99c4ff2f1a58b63ae613ce867de5249e594309b9c769473b47ee998c`. “Give me a summary of my latest document” immediately cited that new file. [Safari execution screenshot](docs/evidence/assistant-reliability-drive.jpg) |
| Other live drafting variations | “Write me a report about protecting company networks and save it in Google Drive,” “Prepare a short cybersecurity report and call it Security Notes,” “Can you write something about phishing prevention and save it as a document?” and “Create a document containing a summary of my authorized company documents” each generated a reviewable native Google Docs ticket. Bob’s grounded draft cited eight internal sources and two readable registered Google company files. The unseen request for a readable note about backup drills saved as a document also generated a ticket through semantic routing. These disposable proposals were declined. Google confirmed zero files for the exact **Security Notes** title and ticket tag. |
| Other incomplete actions | John supplied the fictional printer problem on a second turn. The assistant retained the support-ticket operation and prepared ticket `c64f420b-833a-4645-b3b2-7a647be39dd2`, which was declined. The assistant also retained an internal document reference across turns, asked John for a reason, then filed `75b3cd0c-a760-4587-a936-94e9e9e43df8` for Bob’s separate review. Bob declined it. |

[Safari sidebar at increased zoom](docs/evidence/assistant-reliability-sidebar.jpg). The cropped screenshots show the running portal without Google account addresses or unrelated browser tabs.

### Model, regression and remaining limits

The running Ollama process reported **Qwen3.5:9b**, a **4,096-token** context, and GPU execution. The code still uses a **600-token** output limit. The reproduced Calendar and visibility failures were attributable to parser and layout behavior. The missing document was an absence in Bob’s authorized scope. Short structured workflow state and bounded document evidence made a larger model context unnecessary for this acceptance run. The model and cloud configuration were left in place.

The complete suite passed **250 tests** with isolated PostgreSQL and Chromium. The added coverage exercises alternate date and time forms, saved conversation state and action replacement, wrong-user chat access, duplicate titles and document references, grounded drafting and exact confirmation, and overflow across desktop and narrow browser viewports.

Document summaries use bounded excerpts and report missing or partial coverage. Grounded employee drafts use authorized internal evidence. Bob’s grounded drafts can also use registered Google company files that Google authorizes him to read. The live demo account’s provider-native Google expiration restriction and Michael’s legacy ownership mismatch remain as documented in section 17.

## 19. Manual acceptance remediation on 12 December 2026

### Reproduction and root causes

- **Pending ticket revision.** In visible Safari, the original Project Review request asked Bob for a date again. The parser recognized forms such as “16th December” but skipped the optional “of” in “16 th of December.” With a pending meeting prepared using “December 16,” the exact “Actually, change the time to 15.00 until 16.00.” reply returned the generic no-evidence answer. The revision grammar missed “change the time,” the clock parser lacked “until” as a range separator, and the follow-up route relied on the latest turn alone. Some edit verbs also reached the existing-event guard before a pending proposal could be found.
- **CEO document search.** The exact “Tell me what John has written in his company Google documents.” resolved no employee scope and fell through to broad Google retrieval. The resulting answer cited Bob’s own selections and concluded it lacked evidence about John. The application already held John’s correct registration and Google already recognized Bob as its reader. The failure was in routing and owner-scoped evidence selection.

### Implementation

The assistant resolves revisions against the signed-in user’s proposals in the current chat, including earlier tickets beyond the model’s history window. It asks which proposal to use when several qualify. It reads the saved parameters and time zone, applies only the requested edits, and validates the result before presenting a replacement. A single database transaction locks the original, checks ownership, status, operation, Google subject and source permissions, then records the supersession and the new ticket. The existing card removes its action buttons. The replacement requires a fresh approval. Calendar and document revisions share that approval path with support proposals. Title-only document changes preserve the exact body.

Employee discovery now routes owner questions, inventories, comparisons and work described by a verb such as “written” through the authorized company catalogue. It resolves active P3 identities before fetching provider content. Registered Google documents are exported using Bob’s existing OAuth connection when Bob is the caller. Qwen receives bounded evidence with source references. The response includes citations and explicit coverage or provider failures. No schema, Google sharing policy or OAuth scope change was needed for this remediation.

### Manual acceptance in the running Safari application

All eight original cases passed in visible Safari at `http://127.0.0.1:8000/`. Live Google APIs and authenticated P3 HTTP requests independently checked execution and access.

| Case | Result |
| --- | --- |
| Document retrieval | **Pass.** “Can you explain what is written in my document named ali?” cited Bob’s actual Google Doc **ali**. |
| Document follow-up | **Pass.** “Can you explain its second recommendation in more detail?” retrieved the same source and explained its recommendation to patch routers, firewalls and endpoints. |
| Meeting creation | **Pass.** The exact Project Review request prepared **16 December 2026, 13:00–14:00 CET** with Bob as requester and his own calendar selected. |
| Pending ticket modification | **Pass.** The exact follow-up rendered the original card as **Replaced** and offered approval only on the new card, with **15:00–16:00 CET** on the same day. Google returned zero events before approval. After approval, it returned one event tagged with the replacement ticket and zero for the original. Approval of the original returned HTTP 409. [Safari approval result](docs/evidence/acceptance-project-review.jpg) |
| Google Docs creation | **Pass.** The original phishing request proposed **Phishing Prevention**. The report was shortened, retitled **Phishing Prevention Acceptance Check**, then given one additional recommendation. The title change preserved the text exactly. Google returned zero matches before approval and one native Doc in Bob’s My Drive root afterward. The approved title and body matched the Docs API response exactly. |
| CEO access to employee documents | **Pass.** The exact failed request returned a cited summary of John’s existing registered native Doc. It correctly described the planned Friday laptop inventory and the lab coordinator’s training-log entry. Coverage was 1 of 1 in Google scope. [Safari summary and citation](docs/evidence/acceptance-john-summary.jpg) |
| Missing document | **Pass.** “Summarize the document called Nonexistent P3 Report 999.” reported no authorized matching document and returned no citation. |
| Sidebar navigation | **Pass.** With numerous saved chats and four Safari zoom steps, Tickets, Documents, Access requests and Security audit remained reachable. Documents and Security audit opened successfully. [Safari sidebar at increased zoom](docs/evidence/acceptance-sidebar.jpg) |

### Additional live checks

- **Meeting variations.** “Change it to 3 pm” moved a one-hour meeting to 15:00–16:00. “Make the meeting one hour longer” extended it to 17:00. Renaming it **Final Project Review** kept both times, and moving it to 17 December kept the title and duration. Declining created zero events. When two drafts were pending, the explicit start/end edit asked which proposal to change. Selecting **Demo Draft Alpha** produced 10:00–11:30 while **Beta** remained pending. A follow-up authenticated API check moved the named Alpha draft to 16:00–17:30, preserving 90 minutes. Both remaining drafts were declined and Google returned zero events for their ticket markers. Attempting to move the already-executed **Project Review** explained that editing an existing Calendar event is unsupported in P3. [Safari ticket choice](docs/evidence/acceptance-ticket-choice.jpg)
- **Document and support revisions.** The shortened Google draft went from 1,066 to 924 characters. Renaming kept the 924-character body, and the final text retained its seven recommendations and added an eighth. The approved 1,127-character body SHA-256 was `0e0038046a40a1aaa86de07a5827eabe6d69d1e210713e70ddb67caa4c1295ac`. In John’s Safari session, changing a pending support proposal’s subject replaced the older card. John declined the replacement.
- **Owner discovery and comparison.** All nine alternate employee queries were exercised in Safari. The inventories showed John’s two company records and Michael’s two registrations. John’s Google-only summary used his actual Drive file. The cybersecurity question inspected both of John’s company documents, which discuss inventory logging and backup restoration. The comparison used three readable documents and identified Michael’s legacy Google record as unavailable. The employees-wide Google summary used John’s file and explicitly reported one of two registrations read.
- **Google ownership and authorization.** Drive confirmed John as the owner and Bob as the only reader of [John’s existing validation document](https://docs.google.com/document/d/1z6SfkeZgwKOfDG5e07L8nI_8iDxaMCb9vqZMdSqTOrE/edit). Bob’s own Google export matched John’s approved body, SHA-256 `fe06fbddbf519e843310ebe284564354e9d05e86e3df468bc4fabb1c8769bb7b`. Michael’s distinct Google account received HTTP 404. John and Michael saw no sources for each other’s restricted documents in Safari, and their direct P3 reads of the corresponding internal and Google fixtures returned HTTP 404. The new Bob-owned phishing test Doc had exactly one Google permission, its owner. Google denied both John and Michael access.

### Audit evidence

| Resource | Observed audit trail |
| --- | --- |
| Original Project Review `2b529930-f896-5a66-a443-ac2844548887` | `action_ticket.prepare`, `action_ticket.supersede`, then denied `action_ticket.approve`. The supersession correlation ID was `387a3959-cbbe-4c10-9816-cea599626d17`, shared with preparation of the replacement. |
| Replacement Project Review `edafe998-c27a-4a03-9d1b-80d37810db76` | `action_ticket.prepare`, `action_ticket.approve`, `action_ticket.execute`. Google returned exactly one event with the replacement’s private draft marker. |
| Declined Final Project Review `9adb17df-0ac6-43e8-be79-53769ebdb141` | `action_ticket.prepare` and `action_ticket.decline`. Google returned no event. |
| Phishing Prevention Acceptance Check `b732beb7-9a5a-4439-8e40-76ce75c9b62f` | `action_ticket.prepare`, `action_ticket.approve`, `action_ticket.execute`. Google returned one matching native file and the exact approved content. |
| John’s registered company Doc `448225d2-f343-46c2-997e-e019e34921c6` | Successful `document.read` events attributed to Bob, including correlation `414f47cd-3061-4333-bb14-bcd58ff0523a`. |

### Automated regression and remaining limits

After live testing, the complete suite passed **266 tests in 40.01 seconds** with isolated PostgreSQL and Chromium. New coverage checks the original date and time forms, ambiguous proposal selection, stale approval rejection, and employee-owner routing through the authenticated Google read path. Earlier access request, expiry, RBAC, approval, and replay checks ran in the same suite.

The Safari screenshots show the running portal. Crops omit unrelated browser chrome and redact the Google account address.

Michael’s dedicated Google connection is active, and his internal content was readable to Bob. The registered **P3 test 100** remains tied to its legacy shared Google identity. Company X reports the provider binding conflict and leaves the existing file intact. This run used John’s actual employee-owned Google Doc and kept Michael’s unavailable legacy result in the coverage totals. Google’s provider-native temporary permission limitation remains as documented in section 17. Cloud and database permissions stayed in place. The only approved resources created for this run were the synthetic Project Review event and phishing report.

## 20. Final delivery check · 13 December 2026

**Decision.** All eight requested demo cases passed in headed Chromium on the local portal. John executed the revised event and the new Doc. Bob read both John's old and new company Docs with his own connection. Michael used Calendar and Support. His new Google Doc creation remains blocked by missing consent. Google also refused provider-native expiring access. The evidence supports a supervised local demonstration with synthetic data. It does not establish production readiness.

The checkout started at `b3375f4` with §19, migration 0027 and the two earlier routing fixes already present as working changes. This section distinguishes those results from the new work. The [implementation facts](P3_IMPLEMENTATION_FACTS.md), [setup](docs/final-delivery-setup.md), [operation inventory](docs/final-delivery-operations.md) and [progress log](docs/final-delivery-progress.md) accompany this append-only update.

### Acceptance in the running website

The browser used `http://127.0.0.1:8000/`, Europe/Stockholm, the development database and real local Qwen. Google counts below use each action's private marker. Existing records with similar names were preserved.

| Scenario and expectation | Observed result |
| --- | --- |
| 1. Retrieve the named Doc | **Pass.** “Can you explain what is written in my document named ali?” returned Bob's selected Google Doc with one citation. |
| 2. Maintain source context | **Pass.** “Can you explain its second recommendation in more detail?” cited only ali and explained patching routers, firewalls and endpoints. |
| 3. Propose a meeting | **Pass.** “Put a meeting in my calendar on the 16 th of December between 13.00 and 14.00 and call it Project Review.” produced 16 December 2026, 13:00–14:00 CET, no attendees. Bob and John each saw their own account. |
| 4. Revise before approval | **Pass after correction.** “Actually, change the time to 15.00 until 16.00.” retained the day and title. Bob's f4e5880c became superseded. After refresh, only af8a7a7f offered decisions. With ali earlier in the chat, “yes” produced zero citations, zero tickets and zero events. Bob declined. John repeated the sequence and clicked approval on 93f858d4. [Chat reply](docs/evidence/delivery-john-review.png) · [Executed replacement](docs/evidence/delivery-john-executed.png) |
| 5. Generate and save a Google document | **Pass.** “Write a short report on phishing prevention for our fictional training lab and call it P3 December Phishing Workshop.” produced a native Doc proposal. John approved the listed text and reader. [Completed ticket](docs/evidence/delivery-doc-card.png) |
| 6. Resolve an employee as owner | **Pass for John.** “Tell me what John has written in his company Google documents.” returned the Friday laptop inventory and training log, initially 1/1. After creating and editing a second file it reported 2/2. [Original file](docs/evidence/delivery-john.png) · [After remote edit](docs/evidence/delivery-owner-final.png). Michael's equivalent returned **0/1** with an accurate legacy binding explanation. [Coverage](docs/evidence/delivery-legacy-final.png) |
| 7. Missing title | **Pass.** “Summarize the document called Nonexistent P3 Report 999.” reported no available match and no citation, including after the title fix. |
| 8. Navigate long history | **Pass after correction.** With 50 saved chats the navigation stayed reachable. At 1080×580 the available history area increased from 10 to 135 px. Scrolled to the bottom and opened Documents and Security audit. Regression also covered 1280×575, 950×510 and 400×690. [Short window](docs/evidence/delivery-sidebar-updated.png) |

### Confirmed problems and changes

- The old missed-date and employee-owner routing failures did not recur. The remaining confirmation problem was reproducible. A short “yes” after a valid replacement still entered general retrieval and returned a no-evidence answer. No document leak or unauthorized execution was observed. `backend/app/assistant.py` now returns decision guidance before retrieval, preserving the active workflow for repeated assent and further time changes. The test verifies that the provider is never invoked.
- Exact equality in `backend/app/assistant_company_documents.py` missed “December Phishing” and “Leadership Brief” even when the caller had access. Authorized whole-word phrase matches now follow exact matches. Ambiguity produces choices. Both failed browser requests returned the right source after restart.
- A comparison split John and Michael across model calls and then truncated intermediate summaries. The model incorrectly reported that it could not see the other owner. Comparison now shares a 3,000-byte excerpt budget across up to ten readable records in one tool-free call. Rerun discussed both owners, identified the missing legacy file, reported 4/5 and disclosed one excerpt. Coverage counts reflect evidence in usable batches. They cannot guarantee every fact appears in the prose.
- In the isolated clean install, a fictional meadow document included a formatting instruction. Qwen replied only “OAK”. This was a **model output failure**. The application offered no tools in this path. The revised instruction treats source fields as quotations. Replies shorter than three words are reported as unusable and excluded from summary totals. Both repeat prompts described twelve flowers. This heuristic may reject terse valid answers and cannot detect arbitrary longer manipulation.
- `style.css` reserves space for history on short desktop screens. `index.html` updates asset URLs after a warm browser retained old CSS. A signed-out protected request also cleared the anonymous cookie while the old form token remained in memory. `app.js` fetches the current CSRF token before each login. Repeated the 401, invalid identity and successful account switch without reloading. The server still enforces CSRF.
- Updated `tests/test_assistant_reliability.py`, `tests/test_company_document_owners.py`, `tests/test_browser_interactions.py`, `tests/test_google.py` and `tests/test_session_and_calendar_approval.py`. Browser tests support `P3_HEADED=1`. Their Uvicorn fixture now shuts down before actor cleanup. No migration, model, cloud configuration, role policy or OAuth scope was changed.

### Provider, database and audit evidence

- **Calendar.** Zero events for John's original e8e78441 and replacement 93f858d4 on all three calendars before approval. After approval, exactly one replacement on John's primary calendar and none elsewhere. Google returned 15:00–16:00 +01:00, Europe/Copenhagen, the same offset as Stockholm that day. No attendees. The original remained absent. The assistant also returned one Project Review in John's 16 December query. Bob's earlier event from §19 was left in place. Michael's “SHEDULE a meetng on 2026-12-19 from 2 pm to 3 pm called December Lab Check.” parsed correctly. Declined 5c8f2acf had zero matches. [Calendar](docs/evidence/delivery-calendar.png)
- **Docs.** John's 9234e756 had zero files before approval and exactly one native file afterward. Drive returned John owner, Bob reader and My Drive root. Docs returned the approved title and exact body. SHA-256 `18b42bead723ebff19a7f7d357a7ae09bbbf48d6823bd9e33e6c529972eb061e` matched Bob's normalized export. The portal showed the document and its link matched the verified provider ID. Only this newly created fixture was subsequently edited through John's Docs API with a revision precondition. Bob's new export and answer contained BLUEBELL and Thursday. His export of John's original 448225d2 matched §19's digest. Successful Bob read correlation `e9a3152f-f659-4f87-8187-21957b08254d`. John's declined 34a2e205 created zero files.
- **Michael.** Three active connections had distinct subjects. His Calendar and Drive reads worked. The old P3 test 100 belongs to a historically shared identity. His separate account lacks `drive.file`. The approval button stayed disabled. Consent was not completed within the state window. Declined 8050e583 had zero files. No user identity was substituted.
- **Support.** John approved 92320e82, creating P3-919FB8160E1E about a lab printer. Michael could not see it initially. Bob assigned it and Michael added a comment that John then saw. PostgreSQL showed an open ticket assigned to Support. [Support view](docs/evidence/delivery-comment.png)
- **Access.** Both users received 404 for Leadership Brief before and during requests. Bob granted John 5b287fcd. PostgreSQL showed an execution and a 28,800-second grant. John read it and received a cited summary. Michael's rejected 85799e44 had no execution and his read remained 404. [Review decisions](docs/evidence/delivery-decisions.png). When Bob approved Michael's Google request 1c3e82c7, Drive could not set an expiration. P3 recorded `failed` and `google_expiration_unavailable`, with no permission ID or expiry. Both P3 and Drive returned 404 to Michael before and after the decision. John and Bob remained the only owner and reader. [Provider failure](docs/evidence/delivery-google-access.png)
- **Storage.** PostgreSQL 16.15 at Alembic head 20261212_0027 had 27 public tables, 27 primary keys, 45 foreign keys, 50 check constraints and 11 unique constraints. All listed constraints were validated. No missing chat action references, mismatched chat/action owners, inconsistent internal grant targets, differing approval/execution approvers or mismatched execution audit actors were found in the checked joins. Bob's internal 323a7f9e matched stored title, body and owner. No current-run Google action used a different subject from its owner.
- **Audit.** Bob's filtered [audit view](docs/evidence/delivery-audit.png) showed approval and execution attributed to John under `9b6b0ae7-21f5-4623-be1d-d45b553169ee`. Preparation used `f45abe89-6304-41ab-8f62-4131879dd760`. Four new actions executed, five were declined and three superseded. No new pending proposals or signed-in sessions remained at close.

### Verification boundary

The final isolated suite passed **272 tests in 42.20 s**, including **11 headed browser cases**, across 27 modules, without skips. The first full run used the wrong name for the disposable non-superuser (267 passed, one failed). The next exposed a late audit insert during fixture teardown (270 passed, one cleanup error). After ordering fixture shutdown, 270 passed. The added stale-cookie login variant brought the total to 271. Drive discovery, removal and simulated disconnect coverage brought it to 272. No failing assertion was removed. The browser acceptance above used live providers separately from pytest.

Real Ollama reported qwen3.5:9b, 9.7B, NVFP4, 7.6 GB, GPU execution and a 4,096-token loaded window. The adapter limits output to 600 tokens. The comparison failure was traceable to application batching. No larger context was needed. No tokenizer-level truncation measurement or model-quality guarantee is implied.

The isolated prompt checks used an internal document and direct and embedded formatting requests. Before and after each pair the disposable database held 11 documents, one proposal, zero support records and zero access requests. Chats, rate windows and audit writes are expected. The suite separately exercised unexpected model calls, inaccessible sources, expired grants, source revocation and concurrent approval. H-01 and H-02 remain covered by server-owned Calendar parameters and per-session revocation tests.

**Limits.** No positive provider-native expiry, fresh Michael-owned Google file, interactive signed-in Google editor session, eight-hour wall-clock wait, Windows installation or production deployment was verified today. Provider reconnect, destructive disconnect, simultaneous writes, partial failures and positive expiring Google grants used isolated fixtures. Browser Google verification combined the P3 UI with independent API reads. Public demo logins, broad Drive read consent, audit writes by the database owner and model variability remain material limitations. See the [security and operation matrix](docs/final-delivery-operations.md) for the exact coverage boundary.
