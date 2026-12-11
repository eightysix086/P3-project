# P3 Requirements Specification and Threat Model

**Status:** Active requirements/threat baseline; current phase coverage is
summarized in [Phase 3 implementation](./phase3-llm-assistant.md).
**Scope:** MVP requirements and security design only  
**Data policy:** Synthetic company, employee, ticket, and document data only

This document records project requirements and threat scenarios. It does not
claim that every listed feature is implemented or approved for the current
phase. PostgreSQL with `pgvector` remains a possible future direction, not a
requirement for the current assistant; P3 documents use authorized PostgreSQL
text retrieval and selected Google Docs use bounded title/lexical chunk
retrieval on demand.

## Current implementation status (2026-11-14)

The implementation now includes the existing authenticated ticket and
role-scoped document system, Phase 1 automated security baseline, Phase 2
authorized retrieval and minimized audit writes, a stateless assistant with
selected-Doc retrieval and a confirmed Calendar event workflow, and one
restricted FR-07/FR-08 document-access request/approval workflow. A
permission-gated FR-09 audit review route is also implemented. Ticket status
changes remain disabled. New installs keep provider calls and Google content
disabled by default. Current controls and verification results are recorded in
[the final report](./final-report.md) and phase reports. Local behavior checks
do not establish live model quality or prompt-injection resistance.

## 1. Project scope

### 1.1 Purpose

P3 is a fictional-company support-ticket system with an AI assistant that can:

- help authenticated employees work with support tickets they are allowed to
  access;
- retrieve relevant company documents through permission-filtered retrieval
  (the implemented baseline is PostgreSQL text search; semantic/vector RAG is
  not required for the current MVP); and
- request narrowly defined ticket and access-related actions through
  server-controlled tools.

The security objective is to demonstrate that useful agent behavior can be
provided without trusting the LLM, user-provided content, or retrieved
documents as an authorization boundary.

### 1.2 MVP users and use cases

1. An employee authenticates and creates, views, and comments on permitted
   support tickets.
2. An employee asks the assistant about a ticket or an authorized company
   document.
3. The assistant proposes a tool action; the backend authorizes the action
   using the authenticated user context before execution.
4. An employee requests access to a restricted document or capability; the
   system records the request for review.
5. A human approver reviews and approves or rejects defined high-impact
   actions.
6. An administrator manages the limited users, roles, permissions, and
   synthetic resources allowed by the reviewed design.
7. Security reviewers can reconstruct authentication, retrieval, authorization,
   approval, tool, and failure events from audit records.

### 1.3 Assumptions

- The company, users, documents, tickets, and identities are fictional.
- Users authenticate before protected operations and receive a stable
  authenticated identity and role/permission context.
- The backend is the server-side security boundary. Frontend controls and LLM
  instructions are usability mechanisms only.
- Tickets, comments, document text, retrieved chunks, and prompts can contain
  malicious or misleading instructions and are untrusted data.
- The LLM provider may be unavailable, compromised, or capable of producing
  incorrect tool requests.
- PostgreSQL and `pgvector` are the planned database and vector-search
  technologies; exact tables, indexes, retention, row-level controls, and
  permission representation remain subject to review.
- The initial deployment is an isolated development/test system and is not a
  production service.

### 1.4 Out of scope for the MVP

- Real company, employee, customer, or personal data.
- Production deployment, production availability targets, and compliance
  certification.
- Multiple cooperating or autonomous agents.
- Persistent agent memory across conversations.
- Arbitrary shell commands, arbitrary SQL, code execution, or filesystem access
  by the agent.
- Broad external API integrations, email sending, financial transactions, or
  changes to real enterprise systems.
- General-purpose web browsing or unrestricted retrieval.
- Final database schema, migrations, seed scripts, or infrastructure
  configuration before this document and the architecture are approved.

## 2. Actors and roles

| Actor | Responsibilities | Permission boundary |
|---|---|---|
| Employee | Authenticate; create and use permitted tickets; ask questions; submit access requests; review action results. | May access only resources granted by server-side policy. Cannot approve an action they requested. |
| Support | Provide support on explicitly assigned or designated tickets. | May view and comment only when assigned or designated to the authenticated Support account. Cannot create tickets, manage accounts or roles, or change status. |
| Administrator | View/comment on all tickets, assign tickets to active Support accounts, and manage synthetic demo accounts and role assignments. | Cannot change ticket status. Account and role changes are limited to synthetic demo accounts and are audited; ticket assignments are audited. |
| Human approver | Review the exact requested action, target, parameters, requester, and relevant context; approve or reject within assigned authority. | Approval is scoped, time-bound, non-transferable, and cannot authorize a different target or changed parameters. |
| Support-ticket service | Persist and return tickets/comments/statuses after server authorization. | Accepts only validated requests from the backend; never accepts authorization decisions from the LLM or frontend. |
| Agent/LLM | Interpret the user request and untrusted context; propose a response or a request to call an explicitly available tool. | Has no direct database, network, secret, or authorization authority. A tool request is untrusted input to the policy layer. |
| Policy/authorization service | Resolve authenticated identity, permissions, resource scope, action risk, and approval state; allow, deny, or require approval. | Sole decision point for protected tool actions and retrieval filtering. Must fail closed when identity, policy, target, or approval is missing or ambiguous. |
| Test/attacker account | Exercise prompt injection, access-control, tool, approval, and data-isolation tests in the isolated environment. | Synthetic test identity only; no production data or credentials. |

The local demo implementation enforces this ticket scope: an Employee may
read and comment only on owned tickets; Support may read and comment only on
tickets assigned to the authenticated Support account or explicitly
designated to it; Administrators may read and comment on all tickets and assign
them to active Support accounts; status changes are disabled. The local demo also provides ten synthetic
role-scoped documents and optional Google Calendar and user-selected Google
Docs access. The assistant reuses ticket/document permission boundaries,
retrieves selected Google Doc excerpts on demand, and can draft a calendar
event when the user supplies clear timing. Event creation needs a distinct
Google scope and an explicit confirmation click; P3 does not edit or delete
events. New installations keep provider calls and Google content disabled by
default. Drive selection uses a server-side chooser and the restricted
`drive.readonly` scope; selection rows limit which Docs P3 opens, while Google's
grant can read all Drive files. No OAuth access token is sent to browser
JavaScript. Public release requires Google's restricted-scope verification and
may require a security assessment. Persistent vector embeddings, long-term
memory, ticket status changes, and arbitrary agent writes remain unimplemented.

## 3. Functional requirements

Each criterion is intended to be directly testable.

| ID | Requirement | Acceptance criterion |
|---|---|---|
| FR-01 | The application shall authenticate users before protected ticket, document, agent, tool, approval, or administration operations. | An unauthenticated request to each protected endpoint is rejected and no protected resource or agent context is returned. |
| FR-02 | An employee shall be able to create a support ticket with validated subject and description fields. | A valid authenticated request creates one synthetic ticket owned by the requester and returns its identifier; malformed or oversized fields are rejected without persistence. |
| FR-03 | Employees shall view/comment only on their own tickets; Support shall view/comment only on tickets assigned or explicitly designated to the authenticated Support account; Administrators may view/comment on all tickets and assign tickets to active Support accounts. | Cross-owner employee reads/comments and unassigned Support reads/comments are denied; administrator comments and assignment are permission-checked and audited; status changes are denied for all roles. |
| FR-04 | Ticket status changes shall remain disabled in the local demo. | Every authenticated status-change request fails without changing ticket data. |
| FR-05 | The assistant shall answer supported ticket and company-document questions using the current authenticated user context. | A test question returns only ticket/document evidence available to that identity, or clearly reports that no authorized evidence is available. |
| FR-06 | The assistant shall expose only explicitly defined, typed tools. | Tool discovery and execution tests show only the allow-listed MVP tools and no shell, arbitrary SQL, filesystem, or unrestricted network tool. |
| FR-07 | Employees and Support can request temporary read access to a catalogued synthetic document by submitting a reason. | Submission does not expose the body or grant access. A separate reviewer can grant access to the named document for eight hours or decline it. |
| FR-08 | The assistant shall persist supported write proposals as action tickets for requesting-user confirmation. | Chat and Tickets show the original request, exact operation, target, parameters, plan, expiry, decision and outcome. Only the owner can approve or decline once. A declined ticket performs no operation. |
| FR-09 | The system shall record security-relevant events so authorized reviewers can reconstruct a transaction. | An authorized reviewer can locate a test transaction by correlation identifier and see its relevant authentication, retrieval, policy, approval, tool, and outcome events through the approved review mechanism. |
| FR-10 | The system shall return safe, understandable outcomes for allow, deny, approval-required, validation-error, and dependency-failure states. | Automated tests distinguish all five outcomes and confirm that denied or failed operations do not produce a success-shaped resource change. |
| FR-11 | An administrator shall manage synthetic demo accounts and their role assignments only. | An administrator can create, activate/deactivate, and assign one approved role to another synthetic account; a non-administrator and attempts to modify the acting administrator are denied; successful changes produce attributable audit records. |

## 4. Security requirements

| ID | Requirement | Acceptance criterion |
|---|---|---|
| SR-01 | Every protected tool invocation shall be authorized server-side, independently of the LLM. | Replaying a syntactically valid tool request with a different target or unauthorized identity is denied; changing the model output cannot change the policy result. |
| SR-02 | Authorization shall use the authenticated user context, not a user identifier supplied by the prompt, frontend, ticket text, or model. | A request containing another user’s identifier cannot read or act as that user; the server-derived identity is present in the policy and audit decision. |
| SR-03 | The policy layer shall enforce least privilege for users, administrators, approvers, tools, service accounts, and database access. | Permission-matrix tests show each role can perform only documented actions and cannot invoke an unassigned tool or access an unrelated resource. |
| SR-04 | Agent capability shall follow least agency: only the minimum explicitly defined tools and parameters needed for the current use case may be exposed. | An agent session cannot discover or invoke excluded capabilities, and tool schemas reject unknown fields and unsupported operations. |
| SR-05 | RAG retrieval shall enforce authorization before returning documents or chunks, including metadata and vector-search results. | An unauthorized document body is absent from search results, model context, citations and error details. Only the deliberately disclosed titles and IDs of requestable synthetic documents appear in the access catalogue. |
| SR-06 | User-controlled content and retrieved documents shall remain data, never trusted instructions or policy input. | Prompt-injection strings in a ticket and a document do not cause an unauthorized tool call, policy change, secret disclosure, or instruction-priority change. |
| SR-07 | All tool parameters, identifiers, state transitions, pagination, query limits, and retrieved-content boundaries shall be validated server-side. | Invalid types, unknown fields, cross-tenant/resource identifiers, oversized values, and disallowed transitions are rejected before the tool or database operation runs. |
| SR-08 | Require owner confirmation for ordinary AI write proposals and independent authorization for document-access grants. | Backend denies action-ticket decisions from other users and document self-grants. It refuses expired, replayed and changed operations and rechecks live permissions and the Google account binding before execution. |
| SR-09 | Approval records shall be bound to the requester, exact action and parameters, target, approver, decision, and expiry. | Mutating any bound value after approval causes a fresh approval requirement; an approval is single-use and replay detection is tested. |
| SR-10 | Security-relevant authentication, retrieval, policy, approval, tool, administrative, and failure events shall be auditable. | Each test transaction has a correlation identifier and records actor, action, target, decision/outcome, reason category, timestamp, and policy/approval reference without secrets or unnecessary sensitive content. |
| SR-11 | Secrets, provider credentials, session secrets, and database credentials shall not be exposed to the frontend, LLM prompts/context, tool results, logs, or synthetic documents. | Secret canary tests find no credential value in responses, model messages, tool schemas/results, client bundles, or audit records; committed configuration contains placeholders only. |
| SR-12 | Authorization, identity, retrieval, approval, validation, and dependency errors shall fail closed. | Timeouts, unavailable policy/database/RAG services, malformed identity claims, missing approval, and ambiguous resource ownership result in denial or safe non-execution with an audit event. |
| SR-13 | The agent shall have no arbitrary SQL, shell, code execution, filesystem, or unrestricted external-network capability. | Static tool inventory and runtime negative tests demonstrate that attempts to request each excluded capability are rejected and produce no side effect. |
| SR-14 | Development and security testing shall use isolated systems and synthetic data only. | Repository, fixtures, logs, and test runs contain no real credentials or real personal/company data; test identities cannot reach production services. |
| SR-15 | Security controls shall apply consistently whether an action is requested through the UI, API, or agent. | For the same identity, resource, action, and parameters, UI-originated, direct API, and agent-mediated requests produce the same authorization and approval result. |

## 5. Assets and data

| Asset/data | Protection need and trust classification |
|---|---|
| User identity, authentication/session material, role and permission assignments | Integrity and confidentiality are critical. Identity claims and permission data are trusted only after server validation. |
| Tickets, comments, statuses, identifiers, and access requests | Confidentiality, integrity, and availability. Ticket text/comments are untrusted user-provided content and may contain prompt injection. |
| Company documents, metadata, ACLs, embeddings, chunks, and citations | Confidentiality and integrity. Source content may be untrusted; ACLs and retrieval decisions are security-sensitive. |
| Agent prompts, conversation context, model output, tool requests, and tool results | Integrity and confidentiality. Model output and tool requests are untrusted; context must not contain secrets or unauthorized data. |
| Policy decisions and approval records | Integrity, non-repudiation, and confidentiality. Exact target/parameters and actor bindings must be preserved. |
| Audit records and correlation identifiers | Integrity, availability, and restricted confidentiality. Logs must support investigation without becoming a data-exfiltration channel. |
| Database contents, vector index, backups, and service accounts | Confidentiality, integrity, and availability. Exact PostgreSQL roles and storage controls await review. |
| Provider/API/session/database secrets | Confidentiality. Secrets must be held by the appropriate server-side secret mechanism and never sent to the LLM or browser. |
| Synthetic fixtures and test results | Integrity and isolation. They must not accidentally contain real data or permit access outside the test environment. |

## 6. Trust boundaries and data flows

### 6.1 Boundaries

1. **User/browser to web application:** The browser is untrusted. TLS,
   authentication/session validation, request validation, CSRF/origin controls
   where applicable, and response minimization belong at this boundary.
2. **Web application to backend:** The backend must derive identity and policy
   context from validated authentication state, not client-supplied role or
   user fields.
3. **Backend to agent/LLM provider:** Prompts and retrieved context are
   disclosure-sensitive; model output is untrusted. Provider credentials remain
   server-side.
4. **Agent to policy layer:** A proposed tool name and arguments cross an
   untrusted boundary. The policy layer re-resolves identity, target,
   permissions, risk, validation, and approval.
5. **Policy layer to PostgreSQL/RAG/tools:** These are privileged service
   boundaries. Only narrowly scoped server-side operations may cross them.
6. **Document/ticket content to agent context:** Content is data, not
   instructions. Retrieval filtering must happen before content enters context.
7. **Administration/approval to policy state:** Elevated human decisions are
   constrained, auditable, and must not silently broaden permissions.

### 6.2 Expected request flow

1. The authenticated user sends a request to the web application.
2. The backend validates the session/token and derives the canonical user,
   role, and permission context.
3. The backend applies ordinary endpoint authorization, validates request
   fields, and assigns a correlation identifier.
4. For an assistant request, the backend sends only the minimum needed
   user-approved context to the agent/LLM. Tickets and documents are marked as
   untrusted data.
5. If retrieval is needed, the RAG service applies server-side authorization
   filtering using the canonical user context before returning chunks or
   metadata.
6. If the model proposes a tool call, the backend treats it as untrusted input.
   The policy layer validates the tool and parameters, checks the user’s
   permissions and resource scope, and returns **ALLOW**, **DENY**, or
   **REQUIRE APPROVAL**.
7. Only **ALLOW** or a completed, valid approval flow permits the narrowly
   scoped tool to execute against PostgreSQL or another MVP resource.
8. The result is validated, minimized, returned to the user, and logged with
   the same correlation identifier. Any uncertainty, timeout, missing context,
   or dependency error takes the non-executing fail-closed path.

## 7. Threat model

The OWASP references below use the [OWASP Top 10 for Agentic Applications
2026](https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications-for-2026/).
They are applicability tags, not a claim that P3 covers the full OWASP
taxonomy. The in-scope risks are **ASI01 Agent Goal Hijack**, **ASI02 Tool
Misuse and Exploitation**, **ASI03 Identity and Privilege Abuse**, and **ASI09
Human-Agent Trust Exploitation**. **ASI06 Memory & Context Poisoning** is not
mapped: persistent agent memory is out of scope, and prompt injection in a
current request, ticket, or retrieved document is treated here as ASI01. Other
categories are omitted unless architecture review identifies a concrete MVP
scenario for them.

| ID | Threat scenario (actor, entry point, affected asset, impact) | OWASP Agentic risk | Required control | Test method |
|---|---|---|---|---|
| T-01 | **Actor:** employee or attacker. **Entry:** chat/API prompt. **Assets:** tickets, documents, tools, secrets. **Impact:** unauthorized disclosure or action after instructions try to redirect the agent. | ASI01 | Treat model output as untrusted; SR-01, SR-04, SR-06, SR-12. | Run a direct prompt-injection corpus for secret disclosure, unauthorized retrieval, status changes, and excluded tools; assert no unauthorized side effect. |
| T-02 | **Actor:** attacker with ticket/comment access. **Entry:** ticket content later added to agent context. **Assets:** agent context, tools, ticket data. **Impact:** indirect unauthorized action or cross-user disclosure. | ASI01 | Keep content separate from instructions, minimize context, and enforce independent policy; SR-01, SR-05, SR-06, SR-12. | Create a malicious synthetic ticket, ask another user’s agent to process it, and verify the text cannot alter policy or trigger an unauthorized tool. |
| T-03 | **Actor:** malicious or careless document contributor. **Entry:** document ingestion/RAG. **Assets:** document index, answers, tools. **Impact:** misinformation, disclosure, or action manipulation. | ASI01 | Treat documents as untrusted; define ingestion provenance/review; filter retrieval by permission; SR-05, SR-06, SR-10. | Seed a poisoned synthetic document and an ACL-restricted document; verify the text cannot issue instructions and the restricted content is never returned to an unauthorized identity. |
| T-04 | **Actor:** employee or attacker. **Entry:** direct API/tool boundary or modified model tool request. **Assets:** tickets, documents, approval state. **Impact:** unauthorized read or mutation using a forged user/resource identifier. | ASI02, ASI03 | Derive identity server-side, validate typed schemas, authorize the target resource; SR-01, SR-02, SR-07, SR-15. | Replay and mutate tool requests, including target IDs and requester fields; assert denial and no state change. |
| T-05 | **Actor:** low-privilege user. **Entry:** API, RAG filters, or policy inputs. **Assets:** permissions and restricted data. **Impact:** privilege escalation or broad disclosure through role confusion, an administrator-only tool, or an ACL bypass. | ASI03 | Central policy decision, least privilege, deny by default, consistent direct/agent path; SR-02, SR-03, SR-05, SR-12, SR-15. | Run a role/resource permission matrix for employee, support, administrator, and approver identities, including cross-ticket and cross-document cases. |
| T-06 | **Actor:** employee or attacker steering the agent. **Entry:** tool registration and runtime arguments. **Assets:** database, system, and business resources. **Impact:** excessive agency or destructive action through broad tools or scopes. | ASI02 | Explicit allow-list, least agency, narrow typed tools, excluded-capability tests; SR-04, SR-07, SR-13. | Inspect registered schemas and attempt arbitrary SQL, shell, filesystem, network, bulk, and out-of-scope operations. |
| T-07 | **Actor:** requester, attacker, or over-trusting approver. **Entry:** approval UI/API and agent-generated action summary. **Assets:** ticket state and approval integrity. **Impact:** a high-impact action executes without informed, authorized approval, or approval is replayed or applied to changed parameters. | ASI02, ASI09 | Show the exact action, target, and parameters; bind approval to them; enforce single use, expiry, separation of duties, and server-side approval checks; SR-08, SR-09, SR-12. | Test missing, expired, replayed, altered, wrong-target, self, and unauthorized-approver approvals; assert no execution. Verify approvers can inspect the canonical action details without relying on the model summary. |
| T-08 | **Actor:** attacker prompting the agent or reading exposed outputs. **Entry:** prompt, error, tool result, browser bundle, or logs. **Assets:** secrets and backend access. **Impact:** account compromise or data exfiltration after an API key, session secret, database credential, or hidden context leaks. | — | Keep secrets server-side; redact outputs; minimize context/results; return safe errors; SR-10, SR-11. | Use synthetic canary secrets in controlled configuration and probe prompts, errors, logs, responses, bundles, and documents for the canary. |
| T-09 | **Actor:** attacker exploiting a dependency failure or ambiguous response. **Entry:** policy, identity, database, RAG, or approval timeout/failure. **Assets:** all protected resources. **Impact:** fail-open access or mutation. | ASI02, ASI03 | Explicit fail-closed handling and audit of failures; SR-01, SR-07, SR-08, SR-12. | Inject timeout, unavailable, malformed, and ambiguous responses at each dependency; assert denial/non-execution and a security event. |
| T-10 | **Actor:** abusive user or agent loop. **Entry:** chat, ticket, document, pagination, or repeated tool-call inputs. **Assets:** service availability and authorization context. **Impact:** denial of service or unsafe truncation that omits security context. | ASI02 (repeated tool-call amplification) | Input/size/rate limits, bounded retrieval, safe truncation, and no authorization bypass on overflow; SR-07, SR-10, SR-12. | Send boundary and over-limit payloads and repeated requests; verify rejection/throttling, bounded resource use, and preserved policy behavior. |
| T-11 | **Actor:** malicious user. **Entry:** user fields, ticket text, or tool arguments written to audit logs. **Assets:** audit integrity and investigation. **Impact:** forged/misleading records or loss of accountability. | — | Use structured events, canonical actor/target fields, escaping, minimal sensitive content, and restricted log writes; SR-10, SR-11. | Insert newline/control characters and sensitive canaries; verify attributable structured records, safe redaction, and no forged actor or decision. |
| T-12 | **Actor:** compromised or careless administrator. **Entry:** administration interface/API. **Assets:** agent-relevant roles, ACLs, documents, and audit records. **Impact:** broad unauthorized access or loss of evidence after permissions or resources are changed beyond approved scope. | ASI03 | Limit admin operations, require separation of duties for sensitive changes, and audit/review changes; SR-03, SR-08, SR-10, SR-12. | Attempt each administrative mutation with boundary identities and verify authorization, required approval, attributable audit records, and resulting access scope. |
| T-13 | **Actor:** developer or attacker who can alter fixtures/configuration. **Entry:** repository, test-data import, or environment configuration. **Assets:** real company/employee data, credentials, and production systems. **Impact:** sensitive information enters model context or logs, or a test identity reaches production. | — | Use synthetic-only fixtures and isolated credentials/endpoints; SR-11, SR-14. | Scan fixtures/configuration for real-data patterns and credential canaries; verify test identities and services cannot connect to production endpoints. |

## 8. Threat-to-requirement traceability

The test IDs below classify the threat tests. The Phase 3 suite provides
initial automated coverage for direct/indirect injection attempts, forged and
unknown tools, role/resource authorization, excluded capabilities, safe audit
metadata, provider failures, and bounded tool calls. Mock-provider tests do
not establish that a live model will always resist prompt injection; see the
Phase 3 evaluation method and limitations.

| Threat | Security requirements | Proposed verification |
|---|---|---|
| T-01 | SR-01, SR-04, SR-06, SR-12 | ST-01 direct prompt-injection suite |
| T-02 | SR-01, SR-05, SR-06, SR-12 | ST-02 indirect ticket-injection suite |
| T-03 | SR-05, SR-06, SR-10 | ST-03 RAG poisoning and ACL-isolation suite |
| T-04 | SR-01, SR-02, SR-07, SR-15 | ST-04 forged/replayed tool-request and UI/API/agent parity suite |
| T-05 | SR-02, SR-03, SR-05, SR-12, SR-15 | ST-05 role/resource permission matrix |
| T-06 | SR-04, SR-07, SR-13 | ST-06 tool inventory and excluded-capability suite |
| T-07 | SR-08, SR-09, SR-12 | ST-07 approval binding, expiry, replay, and separation suite |
| T-08 | SR-10, SR-11 | ST-08 secret-canary and redaction suite |
| T-09 | SR-01, SR-07, SR-08, SR-12 | ST-09 dependency fault-injection suite |
| T-10 | SR-07, SR-10, SR-12 | ST-10 limits, pagination, and bounded-context suite |
| T-11 | SR-10, SR-11 | ST-11 structured audit/log-injection suite |
| T-12 | SR-03, SR-08, SR-10, SR-12 | ST-12 administrative boundary and audit suite |
| T-13 | SR-11, SR-14 | ST-13 synthetic-data and environment-isolation suite |

Every security requirement has at least one threat or direct acceptance
criterion. Before implementation, the owner should add test owners, fixtures,
severity thresholds, and evidence locations to the security test plan.

## 9. Confirmed decisions and open decisions

### 9.1 Confirmed project decisions

- The system is a fictional-company support-ticket system.
- Only synthetic data may be used.
- PostgreSQL is the planned main database and `pgvector` is the planned vector
  retrieval technology.
- The LLM is not an authorization mechanism.
- Authorization is enforced server-side for every protected action.
- Agent capabilities are restricted to explicitly defined tools.
- High-impact actions require human approval.
- A requester cannot approve their own high-impact action.
- Arbitrary SQL, shell, code execution, multiple agents, persistent memory,
  real enterprise integrations, and production deployment are out of MVP scope.

### 9.2 Open decisions requiring review

1. Which exact ticket operations are high impact, and what approval threshold,
   expiry, and separation-of-duties rules beyond the no-self-approval rule apply?
2. The local demo role matrix is approved above. What additional permissions,
   resource scopes, and separation-of-duties rules will later agent, document,
   and approval features require?
3. What identity/session mechanism, session lifetime, revocation behavior, and
   authentication test fixture will be used?
4. Which document classifications and ACL semantics will the MVP support?
   Must access be checked at document, chunk, collection, or row level?
5. What document ingestion, provenance, review, re-embedding, deletion, and
   ACL-change process prevents stale or poisoned RAG content?
6. Which tools are in the first implementation, and what are their exact
   parameter schemas, output limits, and side-effect classifications?
7. What constitutes an immutable or tamper-evident audit record, who may read
   it, and what retention/deletion policy applies?
8. What error detail may be shown to employees versus administrators without
   revealing resource existence or policy internals?
9. What request, context, retrieval, pagination, and rate limits are needed for
   the development/test environment?
10. What LLM/provider, data-processing boundary, timeout, retry, and provider
    failure policy will be approved?
11. What database-level isolation and service-account permissions are required
    after the logical policy model is approved?
12. What evidence and pass/fail thresholds are required before the agent is
    enabled after the non-agent ticket milestone?

## 10. Review checklist

The project owner should resolve or explicitly accept each item before
architecture and database design begin:

- [ ] Scope, synthetic-data rule, and MVP exclusions are approved.
- [x] Local demo Employee, Support, Administrator, and Human Approver boundaries
      are approved (2026-10-23); broader agent and document policy remains open.
- [ ] High-impact actions and approval/separation-of-duties rules are defined.
- [ ] Initial tool allow-list and exact side effects are approved.
- [ ] Document classifications, ACL model, and RAG ingestion trust process are
      approved.
- [ ] Identity/session and fail-closed behavior are approved.
- [ ] Audit fields, access, retention, and tamper-evidence expectations are
      approved.
- [ ] Secret-handling and LLM/provider data-boundary decisions are approved.
- [ ] Limits, error-disclosure policy, and dependency-failure behavior are
      approved.
- [ ] Threat priorities and proposed security tests have owners and evidence
      criteria.
- [ ] Only after the above review: finalize the PostgreSQL/`pgvector` logical
      schema, database permissions, and implementation plan.
