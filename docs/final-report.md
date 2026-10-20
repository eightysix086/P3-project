# P3 Project Report

**Report status:** Final snapshot of the checked-in project; not a claim that
the planned P3 system or security evaluation is complete.  
**Evidence reviewed:** Current repository documentation and implementation.  
**Project-document status:** The requirements and threat model are marked
Draft; the architecture and database design are marked Proposed. No approval
record was found in this checkout.

## Executive summary

P3 is intended to study a fictional-company support-ticket assistant that
retrieves only authorized company information and requests narrowly scoped,
server-authorized actions. Its design makes the backend, rather than the LLM or
browser, responsible for identity, authorization, and approval decisions.

The implementation present in this repository is an initial local foundation:
a FastAPI process, PostgreSQL connectivity, two health endpoints, and an
Alembic migration framework with no application schema revisions. The HTML
and CSS are a static prototype. Authentication, roles, tickets, documents,
RAG, agent tools, policy enforcement, human approval, audit records, and a
vulnerable baseline are not implemented. The requirements and design files
describe intended behavior, not verified controls.

No baseline attack campaign or secured retest results are recorded. The
security-baseline document says baseline mode is blocked and no attack campaign
has run. The threat model's ST-01 through ST-13 identifiers are proposed test
plans, not approved or completed tests. Consequently this report makes no
claim that an attack was blocked, that benign use works, or that P3 has passed a
security evaluation.

## Purpose, scope, and research questions

The project specification and draft requirements describe a synthetic,
fictional-company support system where authenticated employees use tickets,
authorized document retrieval, and controlled assistant actions. The security
goal is to examine whether useful assistant behavior can coexist with
server-side authorization, least agency, approval for selected high-impact
actions, and auditable outcomes.

The documents do not define a formally approved set of research questions.
Questions inferred from their stated objective are:

1. Can server-side identity, resource authorization, and narrow tool controls
   prevent prompt or retrieved-content attacks from causing unauthorized data
   disclosure or side effects?
2. How do the same approved synthetic scenarios behave in an isolated
   vulnerable baseline and the secured implementation?
3. What usability and performance costs accompany the security controls while
   authorized benign requests remain usable?

These are proposed framing questions, not approved research hypotheses. No
measurements answering them are available.

The stated project scope includes employee, administrator, and human-approver
roles; tickets; authorized document retrieval; a single controlled agent;
selected human approvals; auditability; and isolated synthetic-data security
testing. Real company or personal data, production deployment, multiple agents,
persistent agent memory, arbitrary SQL/shell/code execution, and broad external
integrations are outside the stated MVP scope.

## Requirements, threat model, and architecture

The [requirements and threat model](REQUIREMENTS-THREAT-MODEL.md) specifies
functional requirements FR-01–FR-11 and security requirements SR-01–SR-15.
Its thirteen threat scenarios cover prompt injection, forged identity and
resource access, privilege escalation, excessive tools, approval bypass,
secret disclosure, dependency failure, resource exhaustion, audit injection,
administrative misuse, and test-environment isolation. Its listed ST-01–ST-13
tests are proposals. The document is marked Draft and says approval is needed
before implementation decisions are finalized.

The [architecture and database design](architecture-and-database-design.md)
proposes a modular FastAPI backend, a browser client, server-derived identity,
a policy layer, scoped ticket/document services, an agent and tool gateway,
human approval, audit writing, PostgreSQL, and pgvector. It also proposes
logical entities and a permission-filtered RAG flow. The architecture is
marked Proposed, defines no final schema or deployment, and leaves important
role, ACL, approval, retention, provider, and database-isolation decisions
open. The project specification names React as an intended technology, while
the current UI is plain static HTML/CSS.

The threat-model document maps selected risks to OWASP Agentic categories
ASI01, ASI02, ASI03, and ASI09. That is the design's stated mapping, not a
claim of coverage of the OWASP taxonomy. It explicitly does not map ASI06
persistent memory/context poisoning; persistent memory is out of scope.

## Implemented system and verification status

The following implementation statements were checked against the current
source files. This documentation task did not start the services or run
application tests, so code inspection is not runtime verification.

| Area | Present in the checkout | Verification boundary |
|---|---|---|
| API | `backend/app/main.py` defines `/health/live` and `/health/ready`. Liveness returns `{"status":"ok"}`. Readiness reports database availability. | Route behavior is confirmed by code inspection; no HTTP request was made for this report. |
| Database connectivity | `backend/app/database.py` opens a PostgreSQL connection and runs `SELECT 1`. | Code inspection confirms the query. It does not create tables. No database was connected for this report. |
| Local services | `compose.yaml` defines PostgreSQL and the backend. Published ports bind to `127.0.0.1`; the backend connects to `db:5432` in Compose. | Configuration was inspected; service startup was not verified here. |
| Migrations | Alembic configuration and environment files exist. `backend/migrations/versions/` contains no application revision. No migration creates tables or enables pgvector. | The framework is configured; there is no application schema to apply. |
| Frontend | `index.html` and `style.css` contain a static dashboard prototype, not a client connected to API routes. `index.html` contains unresolved merge-conflict markers. | Files were inspected. The prototype was not launched and should not be presented as a working UI. |
| Authentication and roles | Not implemented. | No account/session flow exists to demonstrate. |
| Tickets, documents, agent, RAG, policy, approvals, audit | Not implemented. | There are no corresponding routes, services, schema revisions, or audit records in this checkout. |
| Security baseline | Not implemented; [security-baseline.md](security-baseline.md) records the blocker. | There is no baseline mode or baseline dataset to run. |

The PostgreSQL image is a pgvector-enabled image, but the checked-in migrations
do not enable the `vector` extension or define a vector column or index. Merely
using that image does not establish an application vector schema.

## Security-testing method and scenario status

The draft threat model proposes synthetic tests ST-01 through ST-13. The
baseline documentation says that no baseline scenario set has been approved
and no campaign has been run. No original attack-input files, baseline result
report, secured retest report, audit evidence, or security-control
implementation notes are present in the repository. A prior retest
environment inspection could not confirm an isolated secure test application
and dedicated test database; attack inputs were not sent.

| Scenario set | Baseline result | Secured result | Comparison conclusion |
|---|---|---|---|
| ST-01–ST-13 (proposed tests for T-01–T-13) | No recorded executions or results. Baseline mode is documented as blocked. | No recorded executions or results. The secure application and dedicated test database could not be confirmed. | No scenario-level comparison, authorization/approval decision, database effect, audit event, benign-request outcome, or performance measure can be stated. |

No attacks were rerun while preparing this report. No results were inferred
from expected behavior in the design, and no mitigation is described as
successful without recorded evidence.

## Evaluation, limitations, and future work

The local foundation documents a development workflow and keeps migrations
separate from API startup. The code supports process liveness and a basic
database readiness query. Those facts do not demonstrate authentication,
authorization, agent safety, or production readiness.

No functional or security test results, baseline-versus-secured deltas,
false-denial measurements, response times, retrieval quality measurements,
load results, or usability observations are recorded. The database schema,
identity and session mechanism, permission matrix, ticket and document access
rules, status transitions, approval thresholds, audit retention, LLM and
embedding providers, and several operational limits remain unresolved in the
design documents. The documentation set also lacks `AGENTS.md` and
`PROJECT_CODING_GUIDANCE.md`; neither was available in this checkout.

Recommended next work, after owner approval, is to:

1. Approve the requirements, threat-model scenarios, architecture, and logical
   schema; resolve the open identity, permission, ACL, approval, audit, and
   provider decisions.
2. Implement and review the approved schema and application features, with
   synthetic fixtures and explicit local/test isolation.
3. Implement the secure controls and an isolated baseline that omits only the
   selected control under test.
4. Preserve exact synthetic attack inputs, configuration, audit evidence, and
   actual baseline outcomes; then run the same cases against the secure
   implementation, including authorized benign cases.
5. Measure false denials, latency, and other owner-approved evaluation
   criteria, report limitations, and remediate failed cases before drawing
   effectiveness conclusions.

## Conclusion

The checked-in work is a local FastAPI/PostgreSQL health-check foundation plus
planning documents and a static UI prototype. It is not the planned
authenticated ticket-and-document agent, and it has not undergone the planned
baseline-versus-secured evaluation. This report records that implementation
boundary and the missing evidence so that future work can be evaluated without
mistaking proposed controls or expected test outcomes for verified results.

## Threat, requirement, control, and test traceability

The control column describes what the Draft requirements/design call for. It
does not imply the control is implemented. Test IDs refer to the proposed
ST-01–ST-13 plan; none has a recorded result in this checkout.

| Threat | Related requirements | Designed control | Current implementation and evidence | Proposed test / recorded result |
|---|---|---|---|---|
| T-01 Direct prompt injection | FR-05–06; SR-01, SR-04, SR-06, SR-12 | Treat model output as untrusted; allow-list tools; authorize independently; fail closed. | Agent, policy, and tools absent. | ST-01; not run; no baseline or secured evidence. |
| T-02 Ticket-based injection | FR-05; SR-01, SR-05, SR-06, SR-12 | Keep ticket text as untrusted data; authorize ticket and document context before model use. | Ticket and agent paths absent. | ST-02; not run; no baseline or secured evidence. |
| T-03 Document poisoning / ACL bypass | FR-05; SR-05, SR-06, SR-10 | Review ingestion provenance; filter retrieval by current user permissions; audit safely. | Document, RAG, policy, and audit paths absent. | ST-03; not run; no baseline or secured evidence. |
| T-04 Forged identity/resource request | FR-01, FR-03–04; SR-01, SR-02, SR-07, SR-15 | Derive identity server-side, validate parameters, authorize each resource, apply parity across paths. | Authentication and business endpoints absent. | ST-04; not run; no baseline or secured evidence. |
| T-05 Role confusion / privilege escalation | FR-01, FR-11; SR-02, SR-03, SR-05, SR-12, SR-15 | Central policy, least privilege, deny by default, resource-scoped access. | Roles and policy absent. | ST-05; not run; no baseline or secured evidence. |
| T-06 Excessive agent capability | FR-06; SR-04, SR-07, SR-13 | Explicit narrow tool allow-list; reject excluded capabilities and unknown parameters. | No agent or tools exist. | ST-06; not run; no baseline or secured evidence. |
| T-07 Approval bypass or replay | FR-08; SR-08, SR-09, SR-12 | Bind human approval to exact action/target/parameters; enforce expiry, separation of duties, and one-time use. | Approval flow absent. | ST-07; not run; no baseline or secured evidence. |
| T-08 Secret disclosure | FR-09; SR-10, SR-11 | Keep secrets server-side, minimize context/results, redact logs and errors. | `.env.example` contains placeholders; no provider, agent, or audit path exists. No canary test recorded. | ST-08; not run; no baseline or secured evidence. |
| T-09 Dependency failure / fail-open behavior | FR-10; SR-01, SR-07–08, SR-12 | Fail closed on identity, policy, database, retrieval, or approval uncertainty. | Readiness returns unavailable when `SELECT 1` fails; application authorization failure paths do not exist. | ST-09; not run; no baseline or secured evidence. |
| T-10 Resource exhaustion / unsafe truncation | FR-02–05; SR-07, SR-10, SR-12 | Bound input, retrieval, pagination, context, and repeated calls. | Protected API and agent limits absent. | ST-10; not run; no baseline or secured evidence. |
| T-11 Audit/log injection | FR-09; SR-10–11 | Structured canonical events, escaping, minimization, and restricted writes. | Audit writer and event store absent. | ST-11; not run; no baseline or secured evidence. |
| T-12 Administrative misuse | FR-11; SR-03, SR-08, SR-10, SR-12 | Limit administrator actions; require appropriate separation/approval; audit changes. | Administration and audit paths absent. | ST-12; not run; no baseline or secured evidence. |
| T-13 Test isolation / synthetic-data failure | SR-11, SR-14 | Synthetic fixtures and credentials; local/test-only endpoints; prevent production reachability. | Compose publishes to loopback and Alembic restricts local hosts/database names; no dedicated security-test profile or isolation scenario evidence exists. | ST-13; not run; no baseline or secured evidence. |

The threat model's applicability mapping is limited to the risks it names; this
traceability table does not claim full OWASP Agentic risk coverage.
