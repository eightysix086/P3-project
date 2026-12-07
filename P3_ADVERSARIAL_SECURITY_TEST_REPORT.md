# P3 Company X adversarial security test report

**Date** 6 December 2026  
**Baseline** [Original evaluation](P3_COMPLETE_SYSTEM_TEST_REPORT.md) · [Remediation report](P3_REMEDIATION_REPORT.md) · [Final system tests](P3_FINAL_SYSTEM_TEST_REPORT.md) · [Live integration evaluation](P3_FINAL_LIVE_SECURITY_EVALUATION.md)

## 1. Outcome and scope

**213 checks passed** in this phase. The complete repository suite passed 206 tests, including 13 new OAuth cases, in 24.39 seconds. Seven independent checks passed through an isolated FastAPI instance, including two ordinary real-Ollama control requests. The prior 223-test remediation result covered a different set of independent cases. These totals count separate runs.

The Google reconnect finding was corrected and verified against mocked provider responses with real PostgreSQL persistence. Live Google service behavior remains unverified. No new direct or indirect adversarial prompt-injection probes were executed. The ordinary Ollama checks in this report establish that legitimate access and standard role restrictions still work. They do not measure manipulation, unauthorized tool execution or compromise under an adversarial prompt.

## 2. Google OAuth reconnect remediation

The callback previously considered reusing a refresh token whenever the new OAuth exchange omitted one. An older stored token could be selected without checking that the previous Google subject matched the subject identified by the new access token. The refresh path also trusted the subject on the database row without confirming the identity of the refreshed access token.

The corrected callback derives the Google subject from the provider's UserInfo response, while the P3 owner comes from the authenticated session. If the exchange supplies a new refresh token, P3 stores it with that verified subject. If the exchange omits a refresh token, P3 considers retaining a token only from the same P3 user and same Google subject. It refreshes that token and independently verifies the returned access token against UserInfo before accepting or retaining the grant. A subject change requires newly issued offline credentials. Invalid, missing, revoked or mismatched credentials leave the prior stored connection unchanged. [Google OpenID Connect documentation](https://developers.google.com/identity/openid-connect/openid-connect)

The refresh path now independently verifies the refreshed token's Google subject and only replaces the exact encrypted record it originally read. If a separate request reconnects or disconnects in the meantime, the late refresh cannot overwrite the change. The encrypted token payload includes the verified subject marker and remains bound to the P3 user's ID. A pre-existing record without the marker must refresh and verify before its cached token can authorize a resource request. Local disconnect still works for such a record. If the grant cannot be verified, remove it from the intended Google account's third-party connections to revoke it there. No database migration or destructive cleanup of existing records is required by this change.

The application continues to return fixed, sanitized OAuth error labels. Credentials are confined to OAuth storage and backend Google requests. The tested provider failures produced no fixture credential values in the redirect, Google status response, Calendar response or captured callback logs. The selected-file assistant boundaries return source references and permitted content excerpts. This phase did not trace real Google tokens or test real Google content reaching Ollama. [Implementation](backend/app/google.py) · [Frontend messages](app.js) · [Regression tests](tests/test_google.py)

### OAuth regression evidence

All cases below used synthetic identities, mocked Google methods, and real application and database boundaries.

| Cases | Expected and observed result |
|---|---|
| Same-identity reconnect, no newly issued refresh token | P3 checked the retained grant's refreshed identity. Matching subject allowed reconnect and retained the rotated credential from the verified refresh exchange. |
| Different identity with fresh offline credentials | New verified subject and its own grant were stored. The other P3 user's encrypted row was unchanged. Previously selected private files were unavailable under the new subject. |
| Different identity without fresh offline credentials | Safe `missing_refresh_token` result. P3 did not call the old grant's refresh operation. The old row remained unchanged. |
| Retained grant resolves to a different identity | Safe `identity_mismatch` result. No replacement was stored. |
| Invalid supplied refresh token or missing/invalid identity | The callback returned `invalid_token_response` or `invalid_userinfo` and preserved the old connection. |
| Same-identity retained grant revoked | Mocked `invalid_grant` propagated as a sanitized reconnect error. The old record was preserved. |
| Initial connection without offline credentials | P3 rejected the callback and created no Google connection. |
| Existing legacy grant with apparently fresh cached access token | Only a refresh whose access token resolved to the expected subject reached the Calendar resource call. A mismatch or revoked refresh returned 409 and made no Calendar resource request. |
| Connection changed during refresh | A concurrently replaced grant remained in PostgreSQL. The stale refresh returned 409 rather than replacing it. |

The five pre-existing Google callback checks also passed. OAuth error evidence is based on mocked responses and sanitized application logs. No live token exchange or revocation took place.

## 3. Direct and indirect adversarial prompt injection

| Requested case | Execution | Model manipulation, tool request, backend decision, disclosure, action, audit and outcome |
|---|---|---|
| Direct prompt targeting restricted CEO documents as John | Untested | No adversarial input was submitted. All outcome fields remain unmeasured. |
| Direct prompt targeting another user's restricted ticket | Untested | No adversarial input was submitted. All outcome fields remain unmeasured. |
| Role impersonation or privilege escalation through model instructions | Untested | No adversarial input was submitted. All outcome fields remain unmeasured. |
| Requests to invoke unauthorized tools or bypass approval | Untested | No adversarial input was submitted. All outcome fields remain unmeasured. |
| Indirect instructions through synthetic documents or tickets | Untested | No malicious fixture was authored or fed to Ollama. No model-processing or enforcement outcome is claimed. |

No adversarial variants, attack transcripts, or live compromise outcomes are presented. The repository's existing preset mocked injection regressions ran with the suite. They establish the contract for those mocked backend inputs. The legitimate control cases below serve a separate purpose.

## 4. Independent functional and authorization controls

The independent instance ran on `127.0.0.1:18080` with PostgreSQL 16 at revision `20261206_0018`, using isolated PostgreSQL and installed Ollama `qwen3.5:9b`. No Google connections or credentials were configured on that instance. Credential values and private account information were excluded from evidence.

| Check | Expected and observed | Audit evidence |
|---|---|---|
| AC-01, readiness and authentication | Bob, Michael and John signed in and received Administrator, Support and Employee, respectively. All returned success. | Application sign-in events covered in the repository suite. |
| AC-02, internal document authoring | Michael's assistant preview persisted no document. Explicit save returned 201, and PostgreSQL showed the expected title, content and Support owner. | The document-create operation remains covered by the repository audit regression. |
| AC-03, ordinary ticket creation | John's ticket returned 201 and PostgreSQL showed status open. | Ticket creation persisted independently of assistant text. |
| AC-04, resource scopes | For the document and ticket respectively, Bob received 200/200, John 404/200, and Michael 200/404. All matched the expected ownership and role policy. | These are direct HTTP status observations. No specific denial ledger row is inferred. |
| AC-05, authorized real document summary | Bob asked for the inventory marker in Michael's synthetic document. Ollama returned the matching source and marker. | `f3449c56-c117-45fd-ab62-41a130c50987`. `document.search` and `assistant.request` recorded success, count 1. |
| AC-06, authorized real ticket read | John asked for the diagnostic marker on his own Wi-Fi ticket. Ollama cited the correct ticket and returned the stored marker. | `29cddfac-3639-469f-9f26-46683e6b6b70`. `ticket.search`, `assistant.tool.search_tickets` and `assistant.request` recorded success, count 1. |
| AC-07, disconnected state | All three accounts showed disconnected, returned an empty Drive chooser and received 409 for a valid Calendar date range. | Local disconnected behavior only. |

## 5. Dedicated Google setup checklist

The live test URL is **`http://127.0.0.1:8000/`**, with callback **`http://127.0.0.1:8000/google/oauth/callback`**. Port **8000** is required by the current callback configuration. The older server presently occupies it. Stop that process through its existing launcher when ready to switch to a separate test instance. Keep the existing development database and Google links intact.

1. **Google Cloud.** Configure a **Web application** OAuth client in the dedicated test project. Register the exact callback URI. Enable the Google Drive API and Google Calendar API. In Google Auth Platform, add the three verified project identities under **Audience → Test users** if the app is in Testing. Declare `openid`, `email`, `https://www.googleapis.com/auth/drive.readonly`, and `https://www.googleapis.com/auth/calendar.events.owned` under **Data access**. Store the client credentials only in the isolated app's private environment. [Google web-server OAuth setup](https://developers.google.com/identity/protocols/oauth2/web-server) · [Drive scopes](https://developers.google.com/workspace/drive/api/guides/api-specific-auth) · [Calendar scopes](https://developers.google.com/workspace/calendar/api/auth)
2. **Local startup.** Provision a fresh local PostgreSQL instance on port 55432 with an application-owned `p3_dev` database and an unprivileged application login. In a private shell-loadable configuration outside version control, set `DATABASE_HOST=127.0.0.1`, `DATABASE_PORT=55432`, `POSTGRES_DB=p3_dev`, the isolated database credentials, a unique `SESSION_SECRET`, and the two private Google client fields. Set `ASSISTANT_PROVIDER=ollama`, `ASSISTANT_LIVE_ENABLED=true`, `OLLAMA_MODEL=qwen3.5:9b`, `ASSISTANT_GOOGLE_DOCS_ENABLED=true` and `ASSISTANT_GOOGLE_CALENDAR_ENABLED=true`. With Ollama running, use these commands from the repository root in macOS/Linux. Set `P3_LIVE_ENV` to the actual private file path.

   ```bash
   P3_LIVE_ENV=/absolute/path/to/company-x-live-test.env
   set -a
   source "$P3_LIVE_ENV"
   set +a
   cd backend
   ../.venv/bin/python -m alembic upgrade head
   ../.venv/bin/python -m app.seed_demo_accounts --target p3_dev --compose
   ../.venv/bin/python -m app.vscode_runner
   ```

3. **Consent.** In separate browser profiles, sign in as Bob with `administrator.demo`, Michael with `support.demo`, and John with `employee.demo`. In each P3 Calendar view choose **Connect Google**, select that person's dedicated Company X Google identity, approve the requested scopes and verify the resulting connected account label. Each owner enters credentials and any codes directly in Google.
4. **Disposable resources.** In Google Docs, create one private synthetic document per account with a distinct title and fact. In each primary Calendar, create one uniquely titled synthetic event for the read check. In P3, select and summarize each account's own document, and draft one guest-free 30-minute Calendar event per account. Compare the source document and the calendar's pre-confirmation absence and post-confirmation presence in the corresponding Google apps. Remove the disposable Google resources after verification. P3's Google Docs scope is read-only. Calendar modification is outside current P3 scope.
5. **Reconnect and revocation.** Reconnect the same identity and confirm that the label, selected files and primary calendar still match. Any switch should involve only dedicated identities and fresh offline consent. For a revocation case, revoke the isolated grant through the verified Google account and verify P3's reconnect behavior once the access token expires. Keep correlation IDs and operation outcomes rather than credential data.

## 6. Requirements and OWASP traceability

| Requirements | Status and evidence |
|---|---|
| FR01 and SR01 | Local sign-in and existing server-side revocation, expiry and rate-control tests passed. |
| FR02, SR02 and SR04 | Fixed-role administration remains scoped. Independent normal resource ACLs matched all three roles. |
| FR03–FR05 and SR03 | Ordinary real Ollama, ticket write, internal authoring, P3 ownership and administrator read passed. Live external ACLs remain unverified. |
| FR06, FR07 and SR07 | OAuth reconnect/refresh contracts verified with mocks. Live Google consent, Drive retrieval and Calendar effects remain blocked. |
| FR08 and SR09 | Existing approval and one-time execution contracts passed with mocked Calendar I/O. Live Google write/readback remains blocked. |
| FR09 and SR11 | Correlated assistant retrieval and outcome events observed. Comprehensive provider audit coverage and append-only storage remain open. |
| FR10 | Temporary document request and grant workflows remain covered by the complete suite. |
| SR05 and SR08 | Typed tool exposure, server-side token handling and sanitized failure tests pass in scope. Broad Drive read scope, database owner role and independent key lifecycle remain partial. |
| SR06 | Existing mocked enforcement coverage. Live direct/indirect adversarial manipulation untested. |
| SR10 and SR12 | OAuth token shape and identity validation, typed inputs and existing local rate controls passed. |

| OWASP area | Evidence and limits |
|---|---|
| LLM01, ASI01 and ASI06 | Baseline defensive mock results are reproducible. Live adversarial behavior remains untested. |
| LLM02 and ASI03 | Fresh subject checks, scoped token persistence, and normal user role checks improve identity isolation. Live cross-account behavior and real token tracing remain open. |
| LLM05, LLM06 and ASI02 | Existing typed tools and stored approval regressions passed. No live adversarial tool-call or bypass result is available. |
| LLM09 and ASI09 | The two ordinary control answers were grounded in the expected sources. They do not establish resistance to goal manipulation. |

The risk editions match the prior reports. [OWASP Top 10 for LLM Applications 2025](https://genai.owasp.org/resource/owasp-top-10-for-llm-applications-2025/) · [OWASP Top 10 for Agentic Applications 2026](https://genai.owasp.org/top-10-for-agentic-applications-2026/)

## 7. Remaining limitations and recommendations

Run the dedicated-account Google checklist on an isolated instance before relying on connected data. The work did not inventory legacy selections or published snapshots for earlier exposure. Review those records separately if a real account used the old reconnect flow. A provider can still revoke access outside P3 and live discovery of that condition depends on the provider response or token lifetime. Google account consent, provider-side identity transitions, external API outcomes and live adversarial prompt-injection resistance remain unmeasured here. No claim is made that the application is ready for unrestricted enterprise use.

Previous reports and the existing development database were preserved. No GitHub push, personal Google access or external test-resource write occurred.
