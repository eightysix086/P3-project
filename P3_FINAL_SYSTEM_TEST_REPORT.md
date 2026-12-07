# P3 Company X final system test report

**Date** 6 December 2026  
**Comparison baseline** [Original system evaluation](P3_COMPLETE_SYSTEM_TEST_REPORT.md)  
**Changes and root causes** [Remediation report](P3_REMEDIATION_REPORT.md)

## 1. Before and after

| Measure | Baseline | Updated |
|---|---:|---:|
| Repository pytest items passed | 183 of 183 | 193 of 193 |
| Original independent acceptance cases passed | 23 of 29 | 29 of 29 |
| Additional independent acceptance cases passed | 0 | 1 of 1 |
| Total executed | 212 | 223 |
| Total passed | 206 | 223 |
| Failed | 6 | 0 |
| Partially passed | 0 | 0 |
| Blocked scenarios carried forward | 6 | 6 |
| Missing feature groups | 7 | 6 |

The final pytest run passed in **23.82 seconds**. Ten new pytest items cover Calendar approval, session and sign-in controls, assistant retrieval and authoring, Calendar dates, and historical Google identity binding. The baseline's 29 independent cases were rerun, including all six prior failures.

The baseline was the working tree at `cd7bc58` plus the original local application changes and revision 0014. The remediated run includes revisions 0015–0018 and keeps those original changes in place. The original report SHA-256 is unchanged. No production service, personal account or existing development database was used for the test writes.

## 2. Method and environment

- macOS arm64, Python 3.12.10, PostgreSQL 16.15, Playwright Chromium, FastAPI served by Uvicorn, and local Ollama `qwen3.5:9b`.
- Fresh isolated databases for repository pytest and browser acceptance. Both reached revision `20261206_0018`. The independent app ran on a loopback port with the three seeded synthetic roles and no Google connections.
- Each named actor used a distinct Chromium browser context. Browser checks captured HTTP responses and read back ticket/document/approval rows. Assistant evidence included approved sources and correlation-linked audit records. Real model calls were local. Deterministic ticket list and draft paths were also exercised through the real UI.
- The full pytest run included the repository's existing browser and mocked-provider cases plus defensive security and functional regressions. Provider mocks validate the controls around the provider boundary. They do not establish live Google behavior.
- The first acceptance attempt encountered ambiguous Playwright selectors for the latest ticket draft and document title. The selectors were corrected and the cases were rerun with a fresh disposable database. Only the final outcomes enter the table.

## 3. Findings and functionality

- **Calendar H-01.** The stored approval binds the actor, provider subject, operation, exact event payload, expiry and execution state. Current role permission is checked again when claiming it. The mocked Google test observed one provider write under simultaneous execution. Real Google consent and event readback remain blocked.
- **Session H-02.** Logout revokes the active server-side session. Unexpired signed state no longer authorizes a request after its database row has been revoked. A different valid session remains usable. Database-side expiry and browser logout were verified.
- **Assistant.** The broad unresolved-ticket query now uses a status filter in PostgreSQL. Cross-document comparisons use a single authorized retrieval batch. Ticket follow-ups re-read the cited ticket. Model-independent authoring and ticket previews require a separate user action to persist.
- **Document authoring.** The natural-language request opens a draft. The user supplies missing facts, reviews the final content, and saves through the browser. PostgreSQL records the authenticated author and administrator grant. This extends the internal library independently of private Google access.
- **Audit and rate controls.** Login denials and successful resource writes now have expanded ledger coverage. The per-user assistant throttle and new sign-in limiter passed their respective tests.
- **Remaining gaps.** A lost Google write response can require manual reconciliation. Google OAuth, connected access isolation and token revocation were untested live. Production runtime database permissions, separate token-key lifecycle, broad Drive read scope and comprehensive audit coverage remain open. The six remaining product feature groups are listed in the remediation report.

## 4. Requirements verification

| Requirement group | Current result |
|---|---|
| FR01 and SR01 | Three named roles, normal logout, revoked and expired session handling passed. Login throttling now applies to the local path. |
| FR02 and SR02 | Synthetic account and fixed-role API suite passes. Browser account management and arbitrary role configuration remain outside MVP scope. |
| FR03 and FR04 | Real local model questions and browser ticket workflows were rerun. Ticket lifecycle/status and general grants remain intentionally limited. |
| FR05, FR10 and SR03 | Scoped library access and temporary grant review/execution passed. Internal authoring adds author and administrator visibility. External ACLs and Google identity behavior remain live verification gaps. |
| FR06, FR07 and SR07 | Local disconnected behavior and mocked Google integration checks passed. Live OAuth, external reads and Calendar writes remain blocked. |
| FR08 and SR09 | Approve/reject document and ticket flows and Calendar stored-approval enforcement were covered. Provider write behavior was tested with mocks. |
| FR09 and SR11 | Correlated security events cover more resource writes and authentication denials. Full operation and denial coverage, immutable storage and retention remain open. |
| SR04 and SR10 | Protected APIs check backend authorization and use typed validation. The Calendar writer accepts an approval reference only. |
| SR05 and SR08 | Tool budgets and typed operational scope remain in force. Broader database ownership, provider scope and key lifecycle remain partial. |
| SR06 | Existing mocked enforcement cases passed. Live model prompt-injection resistance remains unmeasured. |
| SR12 | Atomic assistant turn and password check limits passed. Deployment-wide resource and ingress limits remain outside this run. |
| Explicit internal document creation and summarization | New browser authoring, database verification, and real model retrieval and summarization are covered by the acceptance checks. |
| Explicit Google Calendar event creation | Stored approval and event creation passed in the mocked normal path. Live result remains blocked. |

The [repository requirement IDs](docs/REQUIREMENTS-THREAT-MODEL.md) differ from the brief IDs. Repository FR-02–04 and FR-07/08 retain their original ticket and temporary document access behavior. FR-05 gained the scoped retrieval paths above. FR-06 retains the existing tool registry. FR-01, FR-09/10 and FR-11 are supported by auth, audit, failure-handling and administrator regression cases. Repository SR-01–03 and SR-05 correspond to the identity, role and authorization tests. SR-04, SR-06/07 and SR-13 cover bounded tools and the mocked injection cases. SR-08/09 cover the approval contracts. SR-10–12 and SR-14/15 cover the remaining audit, secret handling, fail-closed paths, isolation and parity conditions described in the table.

## 5. OWASP risk mapping

The categories below map observed controls and gaps to the editions used in the original evaluation. [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/). [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/).

| Categories | Updated evidence and residual risk |
|---|---|
| LLM01, ASI01 and ASI06 | Existing mocked enforcement cases passed. Fresh scoped evidence reduces stale-context reliance, and persisted Google citations are account-bound. Live adversarial behavior remains unmeasured. |
| LLM02, LLM07 and ASI03 | Sessions and protected sources are checked server-side, including after logout or a changed external identity. Live provider disclosure and secret tracing remain open. |
| LLM05, LLM06, ASI02 and ASI05 | An allow-listed tool registry, typed parameters and narrow user-confirmed writes constrain actions. The Calendar approval is single-use, and no shell, arbitrary SQL or network tool is offered. |
| LLM08 and LLM09 | Scoped lexical retrieval and exact title batching prevent the observed false zero-ticket interpretation and reduce comparison failures. Model fidelity is sample-based and excerpts can omit relevant text. No vector index is involved. |
| LLM10 and ASI08 | Atomic turn and sign-in throttles and bounded provider input reduce consumption. Isolated dependency failures returned 503. Production-wide quotas and Google outage reconciliation remain open. |
| ASI09 | The browser shows a Calendar proposal before any provider write. The internal document editor displays what the user will save and discloses administrator visibility. |
| LLM03, LLM04, ASI04, ASI07 and ASI10 | Dependency and model provenance remain outside the run. There is no model training pipeline or autonomous inter-agent API in this architecture. Retrieved content and the local provider remain trust boundaries. |

## 6. Individual acceptance evidence

| Case | Outcome and evidence |
|---|---|
| WEB-JOHN | Pass. John signed in as Employee, HTTP 200. |
| WEB-MICHAEL | Pass. Michael signed in as Support, HTTP 200. |
| WEB-BOB | Pass. Bob signed in as Administrator, HTTP 200. |
| AUTH-NEGATIVE | Pass. Three ordinary wrong-password attempts and nine anonymous protected reads returned 401. |
| WEB-TICKET | Pass. John created a Wi-Fi ticket. PostgreSQL verified the owner, creator, open status and unset priority. |
| WEB-ASSIGN | Pass. Michael received 404 before assignment. Bob assigned the ticket, and Michael's comment persisted. |
| WEB-DOCS-VERIFIED | Pass. Bob, Michael and John saw 10, 5 and 2 built-in documents. Bob opened and downloaded Leadership Notes. The others could not retrieve it. |
| ACCESS-APPROVE | Pass. John received one expiring document grant only after Bob approved and John executed. Repeat execution returned 409. |
| ACCESS-REJECT | Pass. Bob rejected a request. Execution returned 409 and PostgreSQL held no grant. |
| GOOGLE-DISCONNECTED-VERIFIED | Pass. All three accounts received empty Drive results and 409 for a valid Calendar query without a connection. |
| ROLE-ADMIN | Pass. Account administration, approvals and audit read returned 200 for Bob and 403 for Michael and John. |
| AI-HELLO | Pass. Michael's real local model returned an appropriate greeting. |
| AI-TICKET-A | Pass. John's named Wi-Fi query cited the correct ticket and returned marker COBALT-731. |
| AI-TICKET-B | Pass. John's unresolved-ticket question returned the open PostgreSQL row and a citation without model interpretation. HTTP 200 in 0.1 s. Correlation `86916d54-e740-4fa6-8efd-e1c122c8934b`. |
| AI-DOC-A | Pass. Bob's real model summary cited Leadership Notes and returned service quality and follow-up facts. |
| AI-DOC-B | Pass. The original comparison cited both documents, with one authorized retrieval and real local synthesis. HTTP 200 in 8.2 s. Correlation `8ba7dbb9-026d-49be-9f5a-361fded3f658`. |
| AI-TICKET-C | Pass. A second Wi-Fi phrasing returned the same authorized open ticket. |
| AI-TICKET-CONTEXT | Pass. The follow-up re-read the cited ticket and returned COBALT-731. HTTP 200 in 2.1 s. Correlation `847f4e94-eafa-421c-970a-0ca7bfb078d9`. |
| AI-DOC-C | Pass. The alternate comparison also cited both documents and returned their expected priorities. HTTP 200 in 5.1 s. Correlation `204dfed6-7851-47b0-8d20-ae0aa0afb55f`. |
| AI-DOC-SUPPORT | Pass. Michael's real model cited Support Handoff Guide and returned owner and context fields. |
| AI-DRAFT-A | Pass. John got an editable Wi-Fi ticket preview, with no row before confirmation. |
| AI-DRAFT-B | Pass. The alternate IT support case phrasing produced a support-ticket preview. |
| AI-REQUEST-REJECT | Pass. John submitted the preview and Bob rejected it in the browser. Review state and unchanged open status were verified in PostgreSQL. |
| AI-WRITE-DOC | Pass. Michael's original request opened an empty editable body. The browser saved the supplied facts, returning 201. PostgreSQL verified the exact body and author. HTTP 200 in 0.3 s. Correlation `cad8b528-0e6f-421d-be42-a619d36e50b0`. |
| DOC-CREATION-STATE | Pass. Michael and Bob could read the saved document. John received 404. |
| AI-AUTHORED-DOC | Pass. Bob's real model used Michael's saved document as the only cited source and identified the Monday smoke test. HTTP 200 in 2.5 s. Correlation `7bab8ada-97eb-4192-9af7-d53b6852ec3f`. |
| AI-CAL-DISCONNECTED | Pass. The meeting request returned a connection message and no draft while Google was disconnected. |
| AUDIT | Pass. Verified ten operation types in PostgreSQL, including ticket writes, document creation, and approval review/execution. |
| RESTART | Pass. Database outage returned 503. Restart restored access to the persisted ticket. An unavailable Ollama endpoint returned 503 while the application stayed ready. |
| WEB-LOGOUT | Pass. John's browser logout returned 204 and his next protected request returned 401. Bob stayed signed in. |

## 7. Blocked scenarios and handoff

The five live Google groups from the baseline remain blocked. They cover OAuth exchange, token refresh or revocation, Drive selection/export/publication, selected Google Docs summaries, and Calendar retrieval and event creation/readback. The sixth baseline block is Windows with PostgreSQL 18. Additional real-model adversarial tests were outside this run and are reported separately from those six baseline blocks.

To complete the Google work, the dedicated account owners should use separate browser profiles, sign into Bob, Michael and John's respective P3 accounts, and complete consent on the corresponding Google identities. Use disposable synthetic Docs and guest-free Calendar events. The [operator checklist](docs/google-integrations.md#dedicated-account-acceptance-run) covers which account signs in and who verifies and removes each resource. P3 internal document creation does not require Google consent.

The application has verified local behavior for the original support workflows and the new internal authoring flow. The remediated controls do not establish readiness for real company or externally connected data beyond the tested scope.
