### Login Rate Limiting

The application currently has no login rate-limiting or account-lockout mechanism. Repeated login attempts are therefore not throttled by the application, including attempts against identities that do not exist. Authentication failures return a generic error, but that response does not limit how often credentials can be tried.

This is a security limitation because unrestricted attempts can make automated password guessing easier and increase the chance of account compromise. A limiter would reduce the number of attempts accepted within a defined period. Any design should avoid permanent account lockouts, preserve the existing generic authentication response, and apply consistently to both known and unknown identities.

A small implementation was investigated using the project’s existing PostgreSQL rate-limiting approach: track attempts in a separate database table, enforce a temporary fixed-window threshold with an atomic database operation, and return a throttling response when the threshold is exceeded. This would require a future migration revision, an additional PostgreSQL rate-limit table, changes to `auth.py`, an extension to `rate_limit.py`, and automated tests covering threshold behavior, reset behavior, and normal login compatibility. A reasonable initial implementation and targeted validation would likely take several hours; allowing time for review and full regression testing, a prudent estimate is approximately half a day.

The change was not implemented before submission. Authentication is security-critical, and introducing both schema and request-flow changes close to a submission deadline could cause regressions in login behavior or database setup. Deferring the work preserved the submitted authentication flow and avoided introducing an insufficiently tested security control. This limitation should be addressed in future work with adequate implementation, migration, and regression-testing time; it does not imply that the current authentication behavior has been validated against automated credential attacks.

### Live Google integration verification

The local code keeps OAuth tokens server-side and encrypted. Calendar and Drive
account authorization still need live end-to-end verification. Google Picker
and file selection are intentionally disabled until a server-only selection
flow is available; previously selected files can still be checked through the
connected Google identity. Keep provider-sharing flags off until actual
AI-provider retention settings are documented and private-content sharing is
approved.

