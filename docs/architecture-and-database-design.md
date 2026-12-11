# P3 Architecture and Database Design

**Status:** Proposed architecture; parts of the local demo architecture are implemented
**Scope:** MVP architecture and logical data model  
**Data policy:** Synthetic company, user, ticket, and document data only

This design follows the [project specification](../PROJECT_SPEC.md) and the
[requirements and threat model](./REQUIREMENTS-THREAT-MODEL.md). It describes
component responsibilities and a proposed logical model. The local demo role
policy is approved and implemented; wider agent/RAG schema and authorization
decisions remain open. Current migrations are documented in
[`database-migrations.md`](database-migrations.md). PostgreSQL is used by the
local demo; `pgvector` remains a possible future vector-search direction.

This proposal predates the current local implementation. For the working
ticket and document permissions, optional Google integrations, and VS Code
workflow, see the [local demo guide](demo-guide.md) and
[authentication and tickets](authentication-and-tickets.md). In particular,
the static HTML/CSS interface and FastAPI backend are already implemented;
statements below describing them as planned components are architectural
intent, not a claim that those features are missing.

The local checkout does not contain a `sources/` directory or the `The system
(long).pdf` blueprint referenced by the project guidance. This draft therefore
uses the available project specification and requirements as its baseline; no
source material was available to modify.

## Current approval architecture — 9 December 2026

**Tickets** shows assistant proposals owned by the signed-in user. The user can approve and execute the exact saved operation or decline it. Supported writes are creating an event on the requester’s primary Google Calendar, creating a Google Doc in the requester’s My Drive, explicitly authoring an internal document, and opening an ordinary support ticket. Unsupported edits and deletions produce guidance without an executable proposal. Authorized reads continue through retrieval. **Support tickets** preserves the original workspace and its records.

**Access requests** shows catalogue-based document requests to employees and Support, and the review queue to authorized reviewers. Bob’s grant action records a decision and activates eight hours of read access to that specific synthetic document in the same transaction. Bob’s decline records a decision and leaves the requester’s access unchanged. Document bodies remain behind the existing retrieval policy. Catalogue titles and IDs are deliberately public to signed-in requesters. Authored documents and external or published Drive copies are excluded.

The backend treats the model’s output as proposed data. It validates the operation and stores its canonical parameters in `assistant_action_tickets` with the owner, original request, current role labels, expiry, decision and outcome. `assistant_messages.action_ticket_ids` links the proposal to chat. The existing `access_requests`, `action_approvals`, `action_executions`, and `document_user_grants` tables continue to handle access decisions. Legacy Calendar records remain in their original table. Old pending administrator Calendar proposals cannot execute under the new flow.

### Google Docs execution

The approval binds the requesting account, Google subject, My Drive root destination, title and full body. After approval, the backend rechecks the owner’s P3 permissions, Google subject and explicitly granted `drive.file` scope. Drive creates a native document tagged with the action ID. The backend checkpoints the Google file ID in PostgreSQL, inserts the text with a Docs revision guard, and verifies the Drive owner, folder and exact content. Only verified references enter `google_drive_selections`. Live reads still require the current binding and provider access.

A stopped or partial execution does not authorize another write. The original ticket, any known external ID and the audit event support reconciliation. The Google token never goes to the model. Internal eight-hour document grants stay separate from Google access. The assistant does not grant, change or publish Google sharing permissions.


## 1. Architecture overview

Use a small, modular application with explicit server-side boundaries. The MVP
does not need multiple backend services: the modules below can live in one
backend deployment while keeping authorization, retrieval, approvals, tools,
and data access as separately reviewable responsibilities.

| Component | Responsibility | Security boundary |
|---|---|---|
| Web client | Present tickets, document search, access requests, approvals, audit views, and assistant interactions. The project specification names React as the intended frontend; the current prototype is static HTML/CSS. | Untrusted presentation layer. It cannot make authorization decisions or supply authoritative user/role claims. |
| Backend API | Accept browser requests, validate request shape and size, create a correlation ID, call application services, and return minimized results. FastAPI/Python is the project specification’s planned backend direction. | Trusted server-side entry point. Every protected operation rechecks the authenticated user and resource. |
| Authentication adapter | Validate the selected identity provider/session and resolve its stable subject to a P3 user record. | Authentication mechanism and session lifecycle are open decisions. Invalid or missing identity fails closed. |
| Policy enforcement and decision module | Enforce endpoint, ticket, document, tool, approval, and administrative permissions using server-derived user context, action, target, and validated parameters. Return allow, deny, or approval-required. | The only authority for application authorization. The LLM and browser are never policy authorities. |
| Ticket and access-request services | Apply business rules for ticket creation, comments, permitted status transitions, access requests, and administration. Call repositories only after policy checks. | Accept typed requests from the backend; do not accept model-supplied identity or unchecked target IDs. |
| Document and RAG service | Manage synthetic document versions and chunks; search with the current user’s authorization predicate; return only permitted excerpts and citations. | ACL filtering happens before chunk content or sensitive metadata leaves the retrieval boundary. |
| Agent orchestrator and LLM adapter | In a later implementation phase, assemble only minimum authorized context, call one selected LLM provider, and return a response or a proposed typed tool request. | Model output is untrusted. The model has no database connection, secrets, or direct tool execution path. Persistent memory and multiple agents are excluded. |
| Tool gateway | Allow-list tool names and schemas, validate arguments, attach the authenticated user context from the server, and send each action through policy and approval checks. | A model tool call is only a proposal. No tool executes directly from model output. |
| Human oversight | Store the exact action or document request and show it to the person authorized to decide. | Ordinary actions need confirmation from their owner. Document access needs an independent reviewer. Decisions expire, cannot be reused, and are checked by the backend. |
| Audit writer and reviewer access | Record security-relevant authentication, retrieval, policy, approval, tool, administrative, and outcome events with correlation IDs. Provide access only to authorized reviewers. | Structured, minimized events; never log secrets, full prompts, or unauthorized document text. Retention and tamper-evidence choices remain open. |
| PostgreSQL and `pgvector` | Persist users, roles, tickets, access and approval records, document ACLs, versions, chunks, embeddings, and audit events. | Backend-only access through reviewed service credentials. Database roles, row-level controls, and exact schema are not finalized here. |
| Server-side secret provider | Supply database and LLM credentials to backend components at runtime. | Secrets never enter the client bundle, prompts, tool results, synthetic records, or logs. The secret store choice is open. |

The expected tool families are ticket reads/search, ticket comments and
allow-listed status changes, authorized document search/read, access-request
creation, and permission checks. The exact tool list, schemas, side effects,
and approval classifications require review before implementation.

## 2. Architecture diagram and request flow

### 2.1 Component diagram

```mermaid
flowchart LR
    H[Employee, support, administrator, or approver] -->|HTTPS| UI[Web client]

    subgraph Server[Backend trust boundary]
        API[Backend API]
        AUTH[Authentication adapter]
        CTX[Canonical request context]
        APP[Ticket and access services]
        PDP[Policy enforcement and decision]
        RAG[Document and RAG service]
        AGENT[Agent orchestrator]
        GATE[Tool gateway and validation]
        APPROVAL[Owner confirmation and document review]
        EXEC[Scoped tool executor]
        AUDIT[Audit writer]
        REPO[Data repositories]
    end

    DB[(PostgreSQL + pgvector)]
    LLM[Selected LLM provider]

    UI --> API --> AUTH --> CTX
    CTX --> APP
    APP --> PDP
    APP --> REPO --> DB
    APP --> RAG
    APP -->|authorized ticket context| AGENT
    RAG --> PDP
    RAG -->|ACL-filtered search; authorized chunks only| DB
    RAG -->|minimum authorized context| AGENT
    AGENT --> LLM
    LLM -->|untrusted response or tool proposal| AGENT
    AGENT --> GATE --> PDP
    PDP -->|deny| AUDIT
    PDP -->|approval required| APPROVAL
    H -->|review exact action| APPROVAL
    APPROVAL -->|valid, bound decision| PDP
    PDP -->|allow after recheck| EXEC --> REPO
    AUTH --> AUDIT
    APP --> AUDIT
    RAG --> AUDIT
    GATE --> AUDIT
    APPROVAL --> AUDIT
    EXEC --> AUDIT
```

The backend modules can share one process, but each call into a protected
operation must preserve the same checks. The browser talks only to the
backend. The model talks only through the server-side LLM adapter and can
propose a tool request only through the tool gateway.

### 2.2 Request flow

```mermaid
sequenceDiagram
    actor User as Authenticated human
    participant UI as Web client
    participant API as Backend API
    participant Auth as Authentication adapter
    participant Policy as Policy module
    participant App as Ticket service
    participant RAG as RAG service
    participant DB as PostgreSQL + pgvector
    participant Agent as Agent orchestrator
    participant LLM as LLM provider
    participant Gateway as Tool gateway
    participant Exec as Scoped tool executor
    participant Approval as Approval workflow
    participant Approver as Human approver
    participant Audit as Audit writer

    User->>UI: Submit ticket, search, or assistant request
    UI->>API: HTTPS request and session credential
    API->>Auth: Validate session and resolve stable subject
    Auth-->>API: Canonical user identity and active state
    API->>Policy: Authorize endpoint using server-derived identity
    Policy-->>API: Allow or deny
    API->>Audit: Record request and decision metadata
    API->>App: Execute permitted business operation

    alt Direct ticket operation
        App->>Policy: Authorize ticket action and resource
        Policy-->>App: Allow or deny
        App->>DB: Read/write scoped ticket data
        DB-->>App: Authorized ticket result
    else Assistant request
        opt Request references a ticket
            App->>Policy: Authorize ticket read for this user
            Policy-->>App: Allow or deny
            App->>DB: Read permitted ticket context
            DB-->>App: Authorized ticket data only
        end
        opt Assistant needs company documents
            App->>RAG: Query plus canonical request context
            RAG->>Policy: Resolve current user's document scope
            Policy-->>RAG: Permission predicate or deny
            RAG->>DB: Vector search constrained by active document ACLs
            DB-->>RAG: Authorized chunks and citations only
            RAG-->>App: Minimum authorized document context
        end
        App->>Agent: User request plus minimum authorized context
        Agent->>LLM: Request with authorized context
        LLM-->>Agent: Answer or untrusted typed tool proposal
        Agent-->>App: Answer or proposed tool request
    end

    alt Authorized read
        App->>Policy: Check live resource visibility
        App->>DB: Read only authorized records
    else User requests a supported write
        App->>Policy: Validate operation, parameters, and owner permission
        App->>DB: Save pending action ticket
        App-->>UI: Show exact plan and decision controls
        alt Owner declines
            UI->>API: Send decline with current session and CSRF token
            API->>DB: Record decision
            API->>Audit: Log decline without execution
        else Owner approves
            UI->>API: Send approval with current session and CSRF token
            API->>DB: Claim the unexpired, owner-bound ticket once
            API->>Policy: Check current permissions and target binding
            API->>Exec: Run the saved operation
            Exec->>DB: Record confirmed result or failure
            Exec->>Audit: Log execution outcome
        end
    else User requests document access
        App->>DB: Save catalogue ID and justification
        Approval-->>Approver: Show document permission request
        Approver->>API: Grant or decline
        API->>Policy: Verify independent review authority
        API->>DB: Record decision and grant if approved
        API->>Audit: Log review and any grant
    end

    App-->>API: Minimized result
    API-->>UI: Safe response
```

If authentication, identity resolution, policy, ACL evaluation, approval, or a
required dependency is missing, ambiguous, or unavailable, the request takes
the non-executing deny path. Correlation IDs link the request and its audit
events without making prompts or document contents part of the log.

## 3. Identity and permissions model

| Identity | Purpose | What it may authorize |
|---|---|---|
| Human user | Employee, administrator, or approver authenticated by the selected identity mechanism. The backend resolves a stable subject to `user_id`. | The user’s current role, permission, resource scope, and approval authority. This is the identity on whose behalf a tool action is requested. |
| Application service principal | Backend runtime identity used to connect to PostgreSQL and the selected LLM provider. Credentials remain server-side. | Only the backend operations needed to serve requests. It does not replace the human user’s authorization and must not be used as a blanket user grant. |
| Agent runtime identity (future attribution only) | Identifies the P3 assistant implementation/version and a run for audit and debugging. A run identifier may be transient. | No independent resource authority. It cannot impersonate a user, choose a user ID, or authorize a tool. Multiple agents and persistent agent identity/memory are not part of this MVP. |

For every protected request, the backend creates a canonical request context
from the validated session. The context carries the user identity and the
request correlation ID; roles and resource permissions are resolved or
validated server-side. Client fields and model output never set this context.
The policy module evaluates the same user, action, resource, and validated
parameters for UI, API, and agent-mediated paths.

### 3.1 Proposed permission structure

- Use roles for broad job responsibilities, with a stable permission catalog
  and explicit user-to-role and role-to-permission assignments.
- Apply resource scope separately. Ticket access should be based on an
  owner/assignee or other explicitly approved ticket scope. Document access
  should use a document ACL evaluated for the current user’s roles and any
  approved direct grant.
- Treat administrator as a set of explicit administrative permissions, not an
  implicit grant to all tickets, documents, tool actions, or approvals.
- Require the approver’s own permission to approve the specific action. Reject
  self-approval and recheck the requester’s current authorization immediately
  before execution.
- Use a narrow backend database service identity. Whether to add database
  row-level security as defense in depth, and how it receives request context,
  remains an architecture decision; no database permissions are finalized.

The local demo role matrix and ticket scopes are approved in
[`PROJECT_SPEC.md`](../PROJECT_SPEC.md). These recommendations continue to
apply to future document ACLs, delegated permissions, agent tools, and database
isolation, which remain open for owner review.

## 4. Logical database model

The model below is a relational proposal for PostgreSQL. It is a reviewable
entity map, not a final schema. Primary and foreign keys, uniqueness rules,
and checks are proposed invariants; exact data types, indexes, delete behavior,
database roles, and PostgreSQL row-level security are not finalized.

### 4.1 Implemented approval entities

```mermaid
erDiagram
    USERS ||--o{ ASSISTANT_ACTION_TICKETS : owns_and_decides
    ASSISTANT_MESSAGES }o..o{ ASSISTANT_ACTION_TICKETS : references
    USERS ||--o{ TICKETS : owns_support_records
    USERS ||--o{ ACCESS_REQUESTS : requests
    ACCESS_REQUESTS ||--o| ACTION_APPROVALS : independently_reviewed
    ACCESS_REQUESTS ||--o| ACTION_EXECUTIONS : activates_once
    ACCESS_REQUESTS ||--o| DOCUMENT_USER_GRANTS : grants_specific_read
    USERS ||--o{ ACTION_APPROVALS : reviews
    USERS ||--o{ SECURITY_AUDIT_EVENTS : attributed_actor
```

The audit log links an event to a ticket or access request through its resource type and ID. This is a logical reference so that deleting a chat does not erase the decision history.

### 4.1a Earlier design model

```mermaid
erDiagram
    USERS ||--o{ USER_ROLES : assigned
    ROLES ||--o{ USER_ROLES : includes
    ROLES ||--o{ ROLE_PERMISSIONS : grants
    PERMISSIONS ||--o{ ROLE_PERMISSIONS : assigned
    USERS ||--o{ TICKETS : creates_or_owns
    TICKETS ||--o{ TICKET_COMMENTS : contains
    USERS ||--o{ TICKET_COMMENTS : authors
    USERS ||--o{ ACCESS_REQUESTS : requests
    DOCUMENTS ||--o{ ACCESS_REQUESTS : may_be_target
    PERMISSIONS ||--o{ ACCESS_REQUESTS : may_be_target
    ACCESS_REQUESTS ||--o{ ACCESS_REQUEST_REVIEWS : reviewed_by
    ACCESS_REQUESTS ||--o| DOCUMENT_ACL_ENTRIES : may_create
    ACCESS_REQUESTS ||--o| USER_PERMISSION_GRANTS : may_create
    USERS ||--o{ ACCESS_REQUEST_REVIEWS : reviews
    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : versions
    DOCUMENT_VERSIONS ||--o{ DOCUMENT_CHUNKS : splits_into
    DOCUMENTS ||--o{ DOCUMENT_ACL_ENTRIES : protects
    USERS ||--o{ DOCUMENT_ACL_ENTRIES : may_receive_grant
    ROLES ||--o{ DOCUMENT_ACL_ENTRIES : may_receive_grant
    PERMISSIONS ||--o{ USER_PERMISSION_GRANTS : may_be_granted
    USERS ||--o{ USER_PERMISSION_GRANTS : may_receive_grant
    USERS ||--o{ ACTION_REQUESTS : requests
    TICKETS ||--o{ ACTION_REQUESTS : may_be_target
    ACCESS_REQUESTS ||--o{ ACTION_REQUESTS : may_be_target
    ACTION_REQUESTS ||--o{ ACTION_APPROVALS : requires
    USERS ||--o{ ACTION_APPROVALS : decides
    ACTION_REQUESTS ||--o| ACTION_EXECUTIONS : executes_once
    USERS ||--o{ AUDIT_EVENTS : attributed_actor
```

`AUDIT_EVENTS` also records non-user service events. Its target is represented
by a typed target kind and identifier rather than a foreign key to every
business table, so audit evidence can survive later resource deletion. Exact
retention and identity-deletion behavior require review.

### 4.2 Proposed entities, fields, and constraints

All listed identifiers are proposed UUID primary keys unless a composite key
is specified. Timestamps should be stored consistently in UTC. These names
describe logical entities only.

#### Identity and authorization

- **`users`** — `user_id` (PK), stable `identity_subject` (unique), synthetic
  `display_name` and email/handle, active state, created/updated timestamps.
  Do not store identity-provider passwords, session tokens, or provider
  credentials here.
- **`roles`** — `role_id` (PK), stable unique `role_key`, display name, active
  state.
- **`permissions`** — `permission_id` (PK), stable unique `permission_key`,
  description. Permission keys are server-defined; a prompt cannot invent one.
- **`user_roles`** — composite PK (`user_id`, `role_id`), assigned-by user and
  assignment timestamp. Both columns reference `users` and `roles`.
- **`role_permissions`** — composite PK (`role_id`, `permission_id`), with FKs
  to `roles` and `permissions`.
- **`user_permission_grants`** — optional direct grants if the reviewed access
  model needs per-user capability grants: `user_id`, `permission_id`, grantor,
  source access request, start/expiry/revocation timestamps. Enforce one active
  grant per user/permission pair; grant semantics and expiry are open.

#### Tickets and access requests

- **`tickets`** — `ticket_id` (PK), unique synthetic ticket number,
  `created_by_user_id`, `owner_user_id`, optional `assignee_user_id`, subject,
  untrusted description, priority, status, created/updated timestamps. FKs
  reference users. Status and priority values use a reviewed allow-list; status
  transitions are enforced by the ticket service and recorded.
- **`ticket_comments`** — `comment_id` (PK), `ticket_id` (FK),
  `author_user_id` (FK), untrusted body, created timestamp, source channel
  (`web` or `agent`), and correlation ID. `author_user_id` remains the human
  requester even when the agent proposed the comment.
- **`access_requests`** — `access_request_id` (PK), requester, exactly one
  requested target (`document_id` or `permission_id`), justification, status,
  created/closed timestamps. A check requires exactly one target. A request
  itself never grants access.
- **`access_request_reviews`** — review ID (PK), access request (FK), reviewer
  user (FK), approve/reject decision, decision timestamp, and concise reason
  code. A reviewer cannot be the requester; the server enforces approver
  authority. Whether reviews require one or multiple approvers is open.
- **`document_acl_entries`** — ACL entry ID (PK), document (FK), exactly one
  principal (`user_id` or `role_id`), read permission, optional start/expiry,
  grantor, and optional source access request (FK). A check enforces exactly
  one principal. The recommended initial model is explicit allow grants; deny
  precedence and role/user conflict behavior require review. Enforce one active
  grant per document/principal pair.
- **`user_permission_grants`** — when a capability request is approved, the
  resulting grant is recorded separately from the request, with an FK to the
  source request and grantor. An approved request must not silently alter role
  membership or grant broader permissions.

#### Controlled actions and approvals

- **`action_requests`** — `action_request_id` (PK), `requester_user_id` (FK),
  allow-listed `action_key`, typed target (initially ticket or access request),
  minimal canonical validated parameters, parameter digest, request state,
  created/expiry timestamps, and correlation ID. The service rejects unknown
  actions/fields. The target and parameters become immutable when approval is
  requested; exact storage and retention of parameter values require review.
- **`action_approvals`** — approval ID (PK), action request (FK),
  `approver_user_id` (FK), approve/reject decision, reviewed parameter digest,
  decision time, and expiry. Repeated decisions by one approver for one action
  are prevented. The service verifies that the approver is authorized, is not
  the requester, and approved the same action digest.
- **`action_executions`** — execution ID (PK), unique action request (FK) to
  prevent duplicate execution, idempotency key, backend executor identity,
  state, start/completion times, and safe outcome code. It contains no secret
  or unrestricted tool output. Permission and approval are rechecked before
  the side effect.

The action target and action key must be compatible (for example, a ticket
status change targets a ticket). This is a service-level invariant unless the
reviewed schema adopts separate typed action tables. The high-impact action
list and approval threshold are still open.

#### Documents and RAG

- **`documents`** — `document_id` (PK), unique synthetic document key, title,
  classification, lifecycle state, created-by user, and created/updated
  timestamps. No real-company source is allowed.
- **`document_versions`** — version ID (PK), `document_id` (FK), version number,
  content checksum, ingestion/review state, uploader, reviewer, and lifecycle
  timestamps. Unique (`document_id`, version number). Retrieval uses only an
  explicitly active, reviewed version.
- **`document_chunks`** — chunk ID (PK), document version (FK), chunk ordinal,
  untrusted text, `embedding` using the planned pgvector type, embedding model
  identifier, and limited non-sensitive metadata. Unique (version ID, chunk
  ordinal). Embedding dimension, distance metric, and index strategy are open.
- Document ACLs attach to `documents`; chunks inherit that ACL from their
  parent document version. Do not maintain independent chunk permissions that
  can drift from document permissions.

#### Audit

- **`audit_events`** — event ID (PK), correlation ID, timestamp, optional
  `actor_user_id` (FK), service/component identity, event/action key, typed
  target kind and ID, decision/outcome, reason category, optional approval
  reference, and minimized structured metadata. Do not store full prompts,
  retrieved document text, credentials, or unrestricted model/tool output.
  Application access should be append-only; tamper-evidence, retention, and
  deletion rules remain open.

#### Database-wide invariants

- All user-supplied ticket and document text remains untrusted content even
  when persisted or retrieved.
- Foreign keys protect ordinary relationships; unique constraints protect
  stable subjects, role/permission pairs, document versions, and one-time
  action execution. Checks constrain states, priorities, targets, and
  principal shapes.
- The LLM receives no database connection or database credentials. Only the
  backend repository layer reads or writes these entities.
- The initial stateless assistant design had no persistent chat history. The
  implemented UI stores user-visible conversations in the application
  database. This is scoped to one owner and is not shared memory across chats;
  bounded recent messages are used only when continuing that chat.
- This model does not finalize indexes, deletion/cascade rules, table grants,
  RLS policies, embedding dimensions, or partitioning.

## 5. RAG security flow

1. The backend authenticates the human and derives the canonical user and
   current permission context. A user ID or role in the prompt is ignored.
2. The RAG service validates query length and filters, then asks the policy
   module for document-search scope. Missing or ambiguous permissions deny the
   retrieval.
3. The repository performs vector similarity search with the active document
   version and ACL predicate applied before chunk text or sensitive metadata
   is returned. The same rule applies to exact search, document reads, and
   citations. A post-search filter alone is not sufficient if unauthorized
   chunks or metadata have already left the database boundary.
4. The service returns only the minimum authorized chunks and citation fields
   required for the user’s question. Ticket and document text are marked as
   untrusted data, not instructions.
5. Only then may that authorized context be sent to the selected LLM provider.
   No unauthorized chunk, filename, ACL detail, or existence signal is sent in
   prompts, errors, citations, or user responses.
6. Retrieval decisions are audited with a correlation ID and safe identifiers
   or reason codes. Do not log the query text or chunk contents by default.
7. If the policy module or database cannot evaluate the ACL, return no content
   and record a failure. Never fall back to unrestricted vector search.

ACL filtering should be tested for exact and semantic search, document-version
changes, grants/revocations, and citations. PostgreSQL/pgvector query planning
must preserve the authorization predicate while meeting the project’s bounded
retrieval needs; its concrete implementation is deferred to schema review.

## 6. Sensitive-action flow

1. An authenticated human submits a request. The backend validates identity,
   request shape, and ordinary endpoint permission.
2. If the agent proposes an action, the tool gateway treats the tool name and
   arguments as untrusted input. It accepts only the reviewed allow-list,
   validates the exact schema, and binds the request to the authenticated
   human, target, and correlation ID. Model-supplied identity fields are
   discarded.
3. The policy module checks the current user’s permission for the action and
   target. It returns **DENY**, **ALLOW**, or **REQUIRE APPROVAL**. Dependency
   failure or uncertainty means deny and no side effect.
4. For **REQUIRE APPROVAL**, create an action request containing the canonical
   action, target, minimal parameters, digest, requester, and expiry. Present
   those server-derived details to an authorized approver; do not use the
   model’s summary as the approval record. The requester cannot approve their
   own request.
5. Bind the human decision to the exact action digest, target, requester, and
   expiry. Reject changed parameters, stale permission, expired or replayed
   approval, and an approver without authority.
6. Immediately before execution, recheck requester permission, target access,
   action status, approval validity, and one-time execution state. Execute only
   a narrow backend tool through the appropriate domain service.
7. Record proposal, policy decision, approval/rejection, execution, and outcome
   using the same correlation ID. A transaction should couple approval
   consumption, the database side effect, and its audit event where practical;
   exact transaction and recovery behavior remain design decisions.

## 7. Traceability

| Requirements / threats | Components and entities | Design controls |
|---|---|---|
| FR-01, SR-02; T-04, T-05 | Web client, backend API, authentication adapter, `users` | Derive the canonical user from validated server authentication. Reject client/model identity claims; fail closed. |
| FR-02–04, SR-07, SR-15; T-04, T-10 | Ticket service, policy module, `tickets`, `ticket_comments` | Validate fields and transitions; check owner/scope on every read/write; apply identical policy to UI, API, and agent paths. |
| FR-05, SR-05, SR-06; T-02, T-03, T-05 | RAG service, policy module, `documents`, ACLs, versions, chunks | Apply document ACLs before chunk content/metadata leaves retrieval; treat retrieved text as untrusted. |
| FR-06, SR-01, SR-04, SR-13; T-01, T-06 | Agent adapter, tool gateway, policy module | Explicit typed tool allow-list; server-side user/action/resource validation; no direct SQL, shell, filesystem, or unrestricted network capability. |
| FR-07, FR-11, SR-03; T-05, T-12 | Admin/access services, `access_requests`, reviews, grants, roles | Restrict management operations; an access request is not itself a grant; audit permission changes. |
| FR-08, SR-08, SR-09; T-07 | `assistant_action_tickets` for owner decisions and `action_approvals` for access review | Bind exact parameters and target, require distinct roles for access review, reject replays and recheck permissions before execution. |
| FR-09, SR-10; T-08, T-11, T-12 | Audit writer/reviewer, `audit_events` | Correlated structured events, canonical actors and outcomes, minimized data, restricted read access, append-only application behavior. |
| SR-11; T-08, T-13 | Secret provider, backend configuration, audit writer | Keep secrets server-side; redact outputs; synthetic canaries; no secrets in source, frontend, prompts, documents, or logs. |
| FR-10, SR-12; T-09 | Backend API, authentication, policy, RAG, approval, database boundaries | Return distinct safe outcomes and fail closed on timeout, malformed identity, missing ACL, ambiguous target, or failed approval. |
| SR-14; T-13 | Development/test environments, fixtures, service credentials | Synthetic fixtures only; isolate endpoints and credentials from production; test identity cannot connect to real systems. |

Threat IDs refer to the companion [requirements and threat model](./REQUIREMENTS-THREAT-MODEL.md).

## 8. UI alignment — original design snapshot

**Status: Superseded as a description of the current application.** The table
below documents the earlier UI proposal only; the actual implementation is
recorded in [Current UI implementation](#current-ui-implementation).

`index.html` and `style.css` are a visual dashboard prototype. The intended
Company X screen shows navigation, summary cards, recent tickets, pending
access requests, recent audit events, and a placeholder document panel. Names,
counts, and resource labels are synthetic placeholders; references such as
“Production VPN” do not indicate a real system integration. The CSS includes
responsive layouts. These files do not provide authentication, authorization,
persistence, or live data behavior.

| Prototype screen or control | Planned component | Gap before implementation |
|---|---|---|
| Overview cards and recent-ticket table | Backend dashboard and ticket query services | Counts and rows are hard-coded. Future results must be scoped by the authenticated user and use validated pagination. |
| Ticket links and ticket navigation | Ticket service and ticket detail view | Links are fragment anchors. No ticket detail, create, comment, status transition, or access denial flow exists. |
| Access-request list | Access-request service and review UI | Rows are hard-coded and display pending labels only. No request detail, submit form, reviewer authority, approve/reject, or grant behavior exists. |
| Recent audit events | Restricted audit query/view | Events are hard-coded examples. No server event source, authorization, correlation, filtering, or safe-detail policy exists. The device-fingerprint example is not a confirmed P3 requirement. |
| Document panel and global search form | Authorized RAG/document service | The panel is a placeholder; search has no handler. No document ACL filtering, citations, or prompt/context boundary exists. |
| Profile menu and user greeting | Authentication/session UI | “Alice Jensen” is hard-coded. There is no login/logout, session, or role resolution. |
| Navigation, notifications, and action links | React client routes backed by API operations | Current links mostly jump to page fragments. They are not protected routes or functioning controls. |
| Prototype/sample-data badges | Development environment banner | A visual label is not an environment isolation control or data validation. Synthetic-only enforcement belongs in fixtures, configuration, and backend boundaries. |
| Assistant conversation and action confirmation | Later agent UI and approval workflow | No assistant UI, tool proposal preview, permission explanation, or high-impact approval confirmation is shown. |

The preceding design notes are a historical prototype snapshot. Their
references to unresolved markup and a future React implementation describe
that earlier design and not the current application. The current implementation
is described immediately below; it uses the static HTML/CSS and vanilla
JavaScript frontend and has no unresolved merge markers in the current page.

### Current UI implementation

The current application is served from `index.html`, `style.css`, and vanilla
`app.js`; it is not a React client. The browser is an untrusted presentation
layer. It uses the authenticated FastAPI session, sends CSRF headers on
state-changing requests, and renders user-controlled content through text
sinks. The assistant page posts one message at a time and renders answers and
backend-derived source references as text. It does not submit earlier turns or
store a transcript in browser storage.

| Current screen | Current implementation | Remaining gap |
|---|---|---|
| Login and role display | Session-backed login; roles shown from `/auth/me`. | Demo identities and passwords remain synthetic/local. |
| Tickets | Authorized ticket list/detail and permitted comments. | Ticket status changes are disabled. |
| Documents | Role-filtered synthetic PostgreSQL documents and selected per-user Google Docs. The server-side chooser lists Drive Docs and supports search, pagination, selection, and removal. | PostgreSQL retrieval uses text search; Google Drive listing requires restricted read-only `drive.readonly` consent. |
| Assistant | Optional one-turn `/assistant/ask` interface with four base retrieval tools, a conditional temporary-access proposal, and separately gated Google Docs search/read and Calendar context. | Live calls and private Google sharing are gated off by default; no transcript or streaming. The request tool only creates a pending request and never grants access. Mock and unit tests cover Calendar intent, bounded prefetch, empty results, and preservation of the confirmed event-draft flow; live Google behavior remains unverified. |
| Audit | Retrieval, assistant, authentication, access-request and approval events use `security_audit_events`; permission-gated `/admin/audit/events` provides bounded review. | Application-level append-only behavior is not tamper-proof against database-owner or compromised database credentials; retention is unresolved. |
| Access requests and approvals | `/access-requests`, `/admin/approvals`, and the frontend request/review pages support fixed eight-hour synthetic-document grants after separate human review. | Review is limited to one allow-listed action. Approval expires after ten minutes, request after 24 hours; no ticket writes or status changes are enabled. |

Assistant turns are limited by an atomic PostgreSQL upsert to five per user
per UTC-aligned 60-second fixed window. Instances using the same database
share the counter. The fixed window can allow up to ten requests around an
adjacent-window boundary and is not a provider spend ceiling. Authorized
resource retrieval remains in the existing SQL policy layer. No vectors or
embeddings are used. The current test role owns both the database and audit
table, so application-level append-only audit handling is not resistant to
database-owner tampering. See [the final security review](./owasp-agentic-security-review.md)
for the current role inspection and recommended DBA-provisioned separation.

The UI remains a static frontend by design for this semester project. A React
rewrite is not required for the current assistant scope.

## 9. Confirmed decisions, assumptions, and open recommendations

### 9.1 Confirmed project decisions

- P3 is a fictional-company support-ticket system with authorized company
  document retrieval and controlled actions.
- Use synthetic company, user, ticket, and document data in isolated
  development/test environments.
- The LLM is not an authorization mechanism. The server checks each protected
  action against the authenticated user’s permissions.
- Document permission checks happen before retrieved content reaches the LLM.
- High-impact actions require valid human approval; a requester cannot approve
  their own action.
- PostgreSQL with `pgvector` is the planned database direction, not a finalized
  schema or permission model.
- The project specification lists Python/FastAPI, React, and Docker Compose as
  intended technology directions. The current HTML/CSS prototype is not a
  React application.
- Multiple agents, persistent agent memory, arbitrary SQL/shell/code execution,
  real enterprise integrations, real data, and production deployment are out
  of MVP scope.
- The current assistant uses the OpenAI Responses API only when explicitly
  enabled in server configuration. Its verified default model is
  `gpt-6.1-sol`; the live-call flag defaults off. Model evidence and provider
  data controls are recorded in [Phase 3 implementation](./phase3-llm-assistant.md).

### 9.2 Assumptions and recommendations for review

- **Backend shape:** Keep one backend deployment with modular services and
  repositories for the MVP. Split into independently deployed services only
  if later requirements justify it.
- **Identity:** Resolve a stable identity-provider subject to `users.user_id`;
  keep passwords and tokens out of the application database. Provider,
  protocol, session lifetime, revocation, and MFA expectations are undecided.
- **Authorization:** Start with role permissions plus resource-scoped ticket
  rules and document ACL grants. Decide whether role/user grants combine by
  allow, deny, or another precedence rule before defining the final schema.
- **Approval:** Bind approval to an immutable action digest and require a
  pre-execution authorization recheck. Exact high-impact actions, approver
  thresholds, expiry, separation-of-duties, and recovery behavior are open.
- **RAG:** ACLs attach to documents and flow to all versions/chunks. Review
  ingestion provenance, classification, active-version, deletion, and
  permission-change procedures.
- **Database isolation:** Use backend-only database credentials and least
  privilege. Decide database roles, `pgvector` extension/index choices, and
  whether row-level security supplements service-level checks.
- **Audit:** Store structured, minimized events and restrict reviewer access.
  Decide tamper-evidence, retention, deletion, and export requirements.
- **LLM boundary:** Use one approved provider call from the backend with no
  secrets or unauthorized content in context. Provider, data handling, timeout,
  retry, and outage policy are open.
- **Prototype:** Resolve the merge-conflict markers and confirm which dashboard
  elements belong in the first usable UI. The prototype itself is not a
  security control.

## 10. Review checklist before implementation

- [x] Approve the local demo role/permission matrix and ticket scopes.
- [ ] Approve future document ACL rules and agent/tool permission extensions.
- [ ] Select the identity and session approach, including revocation behavior.
- [ ] Define high-impact actions, approver authority, expiry, and replay rules.
- [ ] Approve document classification, ACL inheritance, ingestion, and deletion.
- [ ] Review the logical entities, constraints, indexes, and data retention.
- [ ] Decide backend/database service identities, database roles, and RLS use.
- [ ] Approve audit access, minimization, tamper-evidence, and retention.
- [ ] Approve the LLM data boundary, secret provider, and failure policy.
- [ ] Resolve the static prototype conflict and approve the first UI flows.
- [ ] Only then create implementation code, SQL, migrations, or database setup.
