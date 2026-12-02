# D11. Security Testing

## Automated checks
| Area | Method | Gate |
|---|---|---|
| authentication | integration: session flags (HttpOnly/Secure/SameSite), expiry, revocation, lockout | blocking |
| CSRF | mutation without token rejected | blocking |
| authorization / IDOR | every permission tested permitted AND prohibited; direct object id probing across branch/org | blocking |
| organization leakage | cross-org reads/writes rejected at API and DB (composite FKs) | blocking |
| separation of duties | creator cannot approve/post where policy forbids | blocking |
| SQL injection | parametrized-only rule + bandit + probe tests on filter/sort inputs | blocking |
| XSS | React escaping; dangerouslySetInnerHTML forbidden by lint; CSP header assertions | blocking |
| password handling | Argon2id parameters asserted; no plaintext/hash in logs or responses | blocking |
| secret leakage | log/response scanners assert never-logged list (P0.2 D10) | blocking |
| sensitive logging | assert credentials/tokens/PII/bank numbers absent from logs and audit payloads | blocking |
| dependency vulnerabilities | pip-audit + npm audit; high/critical block | blocking |
| file upload | type/size validation, content-addressed storage, no execution path | blocking if uploads enabled |
| rate limiting | auth endpoint throttle behaviour | non-blocking trend + assertion on configured policy |

Static analysis: ruff (incl. security-oriented rules), bandit, mypy, eslint. Dynamic: the integration
and security suites above against a real running app + PG. Manual review: session lifecycle, SoD
matrix, privilege model, backup encryption, secret handling — checklist per release.

## Limits (stated honestly)
Automated scanning does NOT prove the application secure. It proves the absence of known patterns
and the presence of specified controls. No claim of comprehensive penetration testing is made.
MFA is deferred (P0.1 ADR-010); RLS is deferred (P0.3 DB-010) — isolation currently depends on
application scoping plus composite FKs, so negative-authorization tests are the primary defense
and are mandatory, not optional.
