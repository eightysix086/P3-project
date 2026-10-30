# Isolated Vulnerable Baseline

**Status:** Blocked; no vulnerable baseline mode is implemented.

## Current availability

The normal local application has synthetic-user login, role-scoped ticket and
document operations, optional per-user Google Calendar/Drive connections, and
audit records for synthetic-account administration. It has no agent, RAG, or
sensitive-action approval flow. There is no separate baseline service, enable flag,
baseline database, approved attack-input corpus, or recorded baseline result.
Do not weaken the secure application or run attack inputs against it as a
substitute for an isolated baseline.

The requirements and threat model define proposed ST-01–ST-13 scenarios, but
the project contains no original attack-input files or baseline result report.
No attack campaign has been run. A previous secured-retest environment check
could not confirm a dedicated isolated test database, so no retest inputs were
sent.

## Smallest safe design proposal

Once an owner-approved scenario set and the relevant secure features exist,
implement a separate harness or Compose profile that:

- requires explicit baseline opt-in, a test-only environment, and an assertion
  that fixtures are synthetic;
- connects only to a dedicated local test database and rejects other hosts or
  database names;
- binds any HTTP port to loopback and has no host filesystem mount, shell,
  arbitrary SQL, unrestricted file access, or external-action tool;
- reuses the secure application's authentication and unrelated safeguards,
  omitting only the one selected control under test;
- uses only synthetic fixtures and test credentials; and
- stores the exact inputs, configuration, expected behavior, results, and
  available audit evidence in the project security-testing documentation.

Prompt wording alone is not a security control. Model output and ticket text
remain untrusted; sensitive effects must be simulated.

## Enable and return to secure mode

There is no baseline enable command. The ordinary Compose environment is the
local application, not a vulnerable test profile. Do not run the
candidate threat scenarios until the separate harness, dedicated test
database, synthetic fixtures, and approved scenario inputs are available.

## Open decisions

- Which proposed threats and exact input cases are selected for comparison?
- Which single control may be omitted per case, and what observable result
  constitutes reproduction?
- Which audit mechanism and evidence format will the baseline share with the
  secure implementation?
- What dedicated test database and fixture reset strategy will keep baseline
  runs separate from normal development data?
