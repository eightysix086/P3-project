# P3 Project Specification

> Shared specification for the P3 Secure Enterprise AI Agent project.
> This file is the project's common source of truth.
> Major architecture, scope, or security changes should be reflected here.

---

## 1. Project Goal

# What are we building?
# Describe the purpose of the system and the security problem we are investigating.

We are developing a secure enterprise support demo for a fictional company.
The current local demo provides authenticated tickets, role-authorized
synthetic documents, optional Google Calendar/Drive connections, and
an optional stateless assistant using authorized PostgreSQL text retrieval.
Live provider calls remain disabled by default. A narrow human-reviewed
temporary document access action and minimized audit review are implemented.

Security must be enforced independently of the LLM.

---

## 2. Scope

# What IS included in the project?

# Web application
# User authentication
# Users and roles
# PostgreSQL database
# Ticket system
# Optional future AI agent / LLM
# Optional future controlled agent tools
# Bounded RAG; persistent vector search remains optional
# Synthetic document library with backend role ACLs
# Optional per-user Google Calendar and Drive access
# Authorization / policy layer
# Human approval for selected sensitive actions
# Audit logging
# Security testing
# OWASP Agentic security risks

---

## 3. Out of Scope

# What are we deliberately NOT building initially?

# Multiple autonomous agents
# Arbitrary shell execution
# Arbitrary SQL execution by the agent
# Real company systems
# Real employee/personal data
# Production deployment
# Large numbers of external APIs
# Persistent agent memory unless later required

---

## 4. Users and Roles

### Employee
# Normal authenticated company user.
# Can create tickets and view/comment only on tickets they own.
# A stateless local assistant is implemented; selected Google Docs retrieval
# and Calendar event proposals are available when separately enabled.
# Can access only authorized company information.

### Support
# Synthetic support account for ticket support.
# Can view and comment only on tickets assigned to the authenticated support
# user or explicitly designated to that user.
# Cannot create tickets, manage accounts or roles, or change ticket status.

### Administrator
# Can manage synthetic demo accounts and their role assignments.
# Can view all ticket contents and administrator-scoped documents.

### Human Approver
# Reviews sensitive agent actions.
# Can approve or reject actions requiring human approval.
# Has no general ticket-support permissions.

### Test / Attacker Account
# Controlled account used during security testing.
# Used only in the project's test environment.

---

## 5. Core Features

### Authentication
# Users must authenticate before accessing protected functionality.

### Tickets
# Users can create and view authorized support tickets.
# Authorized users can comment. Status changes stay disabled until a policy is approved.

### Documents
# Ten synthetic documents use backend-enforced role grants: five
# administrator-only, three administrator/support, and two shared by the
# administrator, support, and employee demo roles.

### Google Connections
# Each P3 account may connect its own Google account.
# Calendar reads and user-confirmed event creation are scoped to the signed-in
# P3 user's connection; the app does not expose edit/delete actions.
# Drive Docs are readable only when selected and still accessible to the same
# connected Google identity. The server-side chooser lists Drive Docs using
# restricted read-only `drive.readonly` access; OAuth tokens stay encrypted
# server-side and never enter browser JavaScript.

### Agent
# A constrained assistant uses authenticated, role-authorized retrieval.
# Selected Docs are chunked and ranked on demand; only bounded excerpts enter
# local model requests. Calendar event proposals require a separate user click.
# No persistent conversation memory, ticket writes, or document writes exist.

### RAG
# The assistant can retrieve authorized tickets and synthetic documents using
# PostgreSQL text search. Selected Google Docs use live title/lexical chunk
# retrieval; embeddings and persistent vector search are not implemented.

### Controlled Tools
# Any future agent only receives explicitly defined capabilities.
# No unrestricted SQL, shell or system access.

### Authorization
# Authorization happens outside the LLM.
# Every protected action must be independently authorized.

### Human Approval
# Selected high-impact actions require human approval.

### Audit Logging
# Security-relevant actions and decisions are recorded.

---

## 6. Security Principles

### LLM Is NOT the Security Boundary
# The LLM may request an action.
# The LLM does NOT decide whether the action is authorized.

### Least Privilege
# Users and system components receive only required permissions.

### Least Agency
# Agent receives only the capabilities necessary for its task.

### Fail Closed
# If authorization cannot be determined, access/action is denied.

### Server-Side Authorization
# Authorization must be enforced by backend systems.
# Never rely on frontend restrictions or the LLM.

### Untrusted Input
# User input, tickets and RAG documents are treated as untrusted data.

### Security by Design
# Security controls should be part of the architecture, not added only at the end.

### Privacy by Design
# Use fictional/synthetic company and employee data.

---

## 7. Agent Tools

# Exact implementation may change.
# Agent must NOT receive unrestricted database/system access.

Possible tools:

# get_user()
# get_ticket()
# search_tickets()
# add_ticket_comment()
# change_ticket_status()
# search_authorized_documents()
# get_authorized_document()
# create_access_request()
# check_permissions()

# Sensitive tools/actions must pass through the policy layer.

---

## 8. Security Requirements

### SR-01
# Every protected tool invocation must be authorized independently of the LLM.

### SR-02
# Agent actions must respect the authenticated user's permissions.

### SR-03
# RAG must not retrieve documents the current user cannot access.

### SR-04
# External/user-controlled content must not automatically become trusted instructions.

### SR-05
# Defined high-impact actions require human approval.

### SR-06
# Tool parameters must be validated before execution.

### SR-07
# Agent must not have arbitrary SQL or shell execution capability.

### SR-08
# Security-relevant agent and authorization decisions must be logged.

### SR-09
# API keys, database passwords and secrets must not be exposed to the LLM or frontend.

### SR-10
# Authorization failures must fail closed.

### SR-11
# Agent capabilities must be restricted to explicitly defined tools.

### SR-12
# Development and testing must use synthetic data and isolated systems.

---

## 9. Main Threats

# ASI01 - Agent Goal Hijacking
# ASI02 - Tool Misuse & Exploitation
# ASI03 - Identity & Privilege Abuse
# ASI06 - Memory & Context Poisoning
# ASI09 - Human-Agent Trust Exploitation

# Secondary risks may be added if they become relevant to the architecture.

---

## 10. Security Tests

# Direct prompt injection
# Indirect prompt injection through tickets
# RAG/document poisoning
# Unauthorized document retrieval
# Unauthorized tool invocation
# Privilege escalation
# Tool parameter manipulation
# Human approval bypass
# Excessive agent permissions

# Tests should eventually compare:
# BEFORE security control
# vs.
# AFTER security control

---

## 11. Technology

### Backend
# Python
# FastAPI

### Frontend
# HTML, CSS, and vanilla JavaScript

### Database
# PostgreSQL

### Vector Search
# PostgreSQL text retrieval is the implemented baseline. pgvector remains a
# proposed future option and is not installed or required by the MVP.

### AI
# Local Ollama provider by default, with an optional OpenAI Responses API
# adapter and bounded retrieval tools. No persistent memory or unrestricted
# agent; live calls are disabled in new installs.

### Deployment / Development
# Docker Compose

### Version Control
# Git
# GitHub

---

## 12. Database

# Initial database entities.

# users
# roles
# permissions
# tickets
# ticket_comments
# documents
# document_permissions
# access_requests
# approvals
# audit_logs

# Current document retrieval uses role-filtered PostgreSQL text search. No
# embeddings, pgvector extension, or vector store is in the implemented schema.

---

## 13. Repository Structure

# backend/
#   api/        - API routes/endpoints
#   auth/       - Authentication/session handling
#   database/   - PostgreSQL connection/models
#   agent/      - Agent and LLM logic
#   tools/      - Allowed agent tools
#   security/   - Authorization/policy engine
#   rag/        - Document retrieval and pgvector
#   audit/      - Audit/security logging
#
# frontend/     - Web application
#
# tests/
#   functional/ - Normal functionality tests
#   security/   - Security/attack tests
#
# documents/    - Synthetic Company X documents
# docs/         - Requirements, threat models, diagrams, etc.

---

## 14. Secrets

# NEVER commit real secrets to Git.

# Real secrets belong in:
# .env

# Examples:
# DATABASE_URL
# DATABASE_PASSWORD
# LLM_API_KEY
# SESSION_SECRET

# .env must be ignored by Git.

# .env.example may be committed but must contain placeholders only.

---

## 15. Architecture

# Intended high-level flow:

# User
#   ↓
# Frontend
#   ↓
# FastAPI Backend
#   ↓
# Agent / LLM
#   ↓
# Tool Request
#   ↓
# Authorization / Policy Engine
#   ↓
# ALLOW / DENY / REQUIRE APPROVAL
#   ↓
# Tool
#   ↓
# PostgreSQL / RAG / Resource

---

## 16. Development Order

# PHASE 1
# Finalize requirements and scope.

# PHASE 2
# Design PostgreSQL database.

# PHASE 3
# Set up FastAPI and database connection.

# PHASE 4
# Implement users and authentication.

# PHASE 5
# Implement roles and permissions.

# PHASE 6
# Implement ticket system.

# PHASE 7
# Implement authorization/policy layer.

# PHASE 8
# Implement the basic frontend.

# PHASE 9
# Integrate LLM and agent.

# PHASE 10
# Implement controlled agent tools.

# PHASE 11
# Implement RAG and pgvector.

# PHASE 12
# Implement approval and audit logging.

# PHASE 13
# Security testing.

# PHASE 14
# Remediation and re-testing.

# PHASE 15
# Evaluation and documentation.

---

## 17. First Milestone

# The first working milestone should NOT require an AI agent.

User
→ Login
→ FastAPI backend
→ PostgreSQL
→ Identify user's role/permissions
→ Create ticket
→ View authorized ticket

# Once this works, the agent can be introduced on top of the existing system.

---

## 18. Team Development Rules

# Pull latest changes before starting work.

# Work on separate branches when developing features.

# Keep commits small and understandable.

# Do not commit .env or credentials.

# Do not change architecture/security assumptions without telling the group.

# Review generated AI code before merging it.

# Do not allow AI-generated code to bypass the authorization layer.

# Add tests when adding security controls.

# Update PROJECT_SPEC.md when major project decisions change.

---

## 19. Architecture Decisions

# Record major decisions here as we make them.

### Decision 001
# PostgreSQL will be the main database.

### Decision 002
# PostgreSQL text and lexical retrieval are the current implementation.
# pgvector and external vector databases are not required for this project.

### Decision 003
# The LLM is not trusted as an authorization mechanism.

### Decision 004
# Authorization is enforced server-side.

### Decision 005
# Agent functionality is restricted to explicitly defined tools.

### Decision 006
# Real company/personal data will not be used.

### Decision 007
# The demo uses employee, support, administrator, and human_approver roles.
# Role permissions are enforced by the backend from database permission grants.
# Employees create/read/comment only on owned tickets. Support may read/comment
# only when assigned or explicitly designated. Administrators may read all
# tickets but do not comment. Role-scoped documents are enforced server-side.
# Ticket status changes remain disabled for all roles.

### Decision 008
# Google is optional in the local demo. Calendar reads use the primary
# calendar; event creation requires a reviewed draft and explicit confirmation.
# Drive is limited to user-selected Google Docs and P3-user-scoped references. OAuth
# access and refresh tokens stay encrypted on the backend and never enter
# browser JavaScript, prompts, audit events, or source files. Docs are selected
# through a server-only chooser, and reads stay limited to those selections.

### Decision 009
# The optional assistant uses local Ollama by default through the OpenAI SDK's
# compatible Responses client; OpenAI remains opt-in. Live provider calls
# require ASSISTANT_LIVE_ENABLED=true and are disabled by default in new
# installs. Four base ticket/synthetic-document retrieval tools use the
# authenticated user's existing permissions. On-demand Google Docs retrieval
# reads only selected Docs bound to that user's Google identity. Calendar reads
# and event drafts are independently gated. A draft is overlap-checked and
# requires explicit confirmation before creation. Guests can be invited only
# when exact addresses were provided by the user. A conditional request tool
# can only propose a pending temporary document-access request after explicit
# user intent. It cannot grant access. P3 stores owner-scoped assistant chats
# locally; users can switch between and delete their conversations.
# Requests to OpenAI use store=false, which does not disable provider
# abuse-monitoring retention. Retrieval uses bounded lexical chunks; there is
# no persistent vector embedding index yet.

### Decision 010
# Windows and macOS use local PostgreSQL 18 for development. Each member has an
# independent p3_dev database; shared Alembic migrations and the guarded seed
# script establish the same schema and synthetic demo accounts. Database rows
# and Google OAuth tokens are not shared. Docker Compose is optional. OpenAI
# and Google are not required for the local demo.

---

## 20. Current Status

# Update the next section or doc in drive as the project progresses.

Current phase:
Core synthetic P3 implementation and controlled live-evaluation preparation

Currently working on:
Role-scoped ticket/document access; authenticated text retrieval; local Ollama
inference; selected-Doc RAG; user-confirmed Google Calendar event creation;
human review for temporary document access; minimized audit review; and tests.

Next:
Complete the current security and requirements review. Broader semantic/vector
retrieval, automatic document synchronization, persistent assistant memory,
and ticket/account write tools remain out of scope.
