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
synthetic documents, optional read-only Google Calendar/Drive connections, and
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
# Optional future RAG and pgvector
# Synthetic document library with backend role ACLs
# Optional per-user, read-only Google Calendar and Drive access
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
# A stateless read-only assistant is implemented; live model calls are disabled
# by default and must remain off until provider access/privacy/cost are approved.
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
# Calendar reads are read-only; Drive access is limited to Google Docs chosen
# by the user through Picker, with P3 ownership enforced on each request.
# OAuth refresh tokens remain encrypted in the backend.

### Agent
# A constrained read-only assistant is implemented as an optional phase.
# It is disabled by default and uses only authenticated authorized retrieval.
# No persistent conversation memory or write tools are enabled.

### RAG
# The assistant can retrieve authorized tickets and synthetic documents using
# PostgreSQL text search. Embeddings and vector search are not in the current
# implementation and require a demonstrated need and approval.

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
# Optional OpenAI Responses API adapter with bounded retrieval tools. No
# persistent memory, unrestricted agent, or live call by default.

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
# pgvector will be used for vector storage/retrieval.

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
# Google is optional in the local demo. Calendar access is read-only; Drive is
# limited to user-selected Google Docs and P3-user-scoped references. OAuth
# tokens remain encrypted on the backend; Picker gets only a transient access
# token when the user opens Picker.

### Decision 009
# The optional assistant uses the OpenAI Responses API through the official
# Python SDK and defaults to gpt-6.1-sol. Live provider calls require
# ASSISTANT_LIVE_ENABLED=true and a server-side OPENAI_API_KEY; they remain
# disabled by default. Four allow-listed retrieval tools use the authenticated
# user's existing permissions. A conditional request tool can only propose a
# pending temporary document-access request after explicit user intent. It
# cannot grant access. No prompts, responses, or conversations are persisted
# by P3. Requests use store=false, which does not disable provider
# abuse-monitoring retention. Account access and live quality remain unverified.
# Retrieval is PostgreSQL text search; vectors/pgvector are not used.

---

## 20. Current Status

# Update the next section or doc in drive as the project progresses.

Current phase:
Core synthetic P3 implementation and controlled live-evaluation preparation

Currently working on:
Role-scoped ticket/document access; authenticated text retrieval; a stateless,
read-only assistant with a conditional proposal tool; human review for one
temporary document-access action; minimized audit review; and isolated tests.

Next:
Complete the current security and requirements review. A live provider
evaluation is blocked until an account owner verifies model access, retention,
quota, and project spending controls and explicitly authorizes a synthetic
single-request run. Ticket status changes, arbitrary write tools, persistent
assistant memory, and vector search remain out of scope.
