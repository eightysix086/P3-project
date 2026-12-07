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
