# Isolated Vulnerable Baseline

**Status:** Blocked; no baseline mode is implemented.

## Current availability

There is no command or environment setting that enables a vulnerable baseline. Do not add a baseline flag to the normal API or weaken its controls. In this checkout, the API exposes only `/health/live` and `/health/ready`; there is no authentication, ticket service, document repository, agent, application schema, or audit writer. There is therefore no secure behavior to run the same attack scenario against, and no controls are intentionally omitted by code today.

The requirements are marked Draft and the architecture/database design is Proposed. The threat model lists candidate scenarios such as prompt injection (T-01/T-02), forged identity and resource access (T-04/T-05), missing approval (T-07), dependency failures (T-09), and test-environment isolation (T-13), but the project has not approved a baseline scenario set. No attack campaign has been run.

## Smallest safe design proposal

After the secure authentication, ticket, document, and agent paths exist and the owner approves specific scenarios, implement the baseline as a separate test harness or Compose profile. Keep it out of the normal API process and deployment configuration.

The isolated harness should:

- Require an explicit baseline opt-in plus `test` environment and a synthetic-data-only assertion. Refuse to start if any check fails.
- Connect only to a dedicated local test database, such as `p3_test`; reject other database names and non-loopback hosts. Do not share or modify the normal development database.
- Bind any HTTP port to loopback only and avoid host filesystem mounts. Include no shell, arbitrary SQL, unrestricted file access, or external-action tools.
- Use separate synthetic fixtures and test-only credentials. Do not load production or real company data. A selected model provider must be approved first; otherwise use a deterministic local test double. Never place keys in prompts, browser code, or logs.
- Run each selected scenario against the same normal secure implementation and baseline fixture. Omit only the one control under evaluation for that scenario; keep authentication, validation, isolation, secret handling, and all unrelated checks enabled.
- Record the omitted control and expected vulnerable outcome per scenario. Reuse the approved audit mechanism once one exists; do not create a separate logging database.

Candidate scenario mapping, pending owner approval:

| Candidate threat | Single control to omit in the test harness | Expected demonstration | Controls that remain enabled |
|---|---|---|---|
| T-04/T-05 resource authorization | Ticket or document resource-scope check for an isolated, synthetic fixture | A test identity can observe a fixture it would not see in the secure run | Authentication, input validation, secret handling, test database isolation, and no external side effects |
| T-01/T-02 untrusted content | The specific content/instruction separation being evaluated | A synthetic injected ticket or document can influence the model's proposed response | Server identity, tool allow-list, action authorization, output handling, and no automatic tool execution |
| T-07 approval | Approval gate for one owner-approved synthetic action in the isolated test database | The baseline records the action as executable without approval | Authentication, typed validation, test-only target, database isolation, and no external action |

These are proposals, not active behavior or an approved attack plan. Each scenario needs an owner-approved control boundary and expected result before implementation. Prompt wording alone is not a security control.

## Enable and return to normal mode

Baseline mode cannot currently be enabled; there is no safe command to provide. Once a separate harness is implemented and approved, its exact opt-in and shutdown commands must be documented here. Returning to normal mode must stop the baseline profile and start the ordinary secure service without carrying baseline configuration into it. Do not use volume-removal commands as part of either workflow.

## Unresolved decisions

- Which threats and attack inputs are selected for the comparison, and what counts as the expected vulnerable result?
- Which exact permission, untrusted-content, and approval controls may be omitted in each scenario?
- Which approved authentication, ticket, document, agent, and audit implementations will provide the secure comparison path?
- What isolated runner/profile and dedicated test database will be approved?
- Which LLM provider, if any, is approved for synthetic attack inputs, and how test credentials are supplied without entering prompts or logs?
