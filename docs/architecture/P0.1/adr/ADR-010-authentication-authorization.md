# ADR-010: Auth — Server-Side Sessions, RBAC, Branch-Scoped Grants
Status: Accepted
Context: one first-party SPA; instant revocation and SoD needed; low infra budget.
Options: PG-backed sessions + cookies; JWT access/refresh; external IdP (Keycloak/Auth0).
Decision: PG sessions, HttpOnly/Secure/SameSite=Lax cookie + CSRF token; Argon2id; permission
strings module:action scoped to org+branch; SoD guards on financial transitions; app-layer tenant
scoping mandatory in query services.
Rationale: revocation simplicity; JWT machinery buys nothing for a single SPA; IdP is extra
service/RAM for one developer.
Consequences: session lookups per request (indexed, cheap); rate limiting in-process (single-host
assumption documented).
Risks: scoping bug leaks cross-branch data → mandatory negative-authorization tests; MFA absent
initially (Proposed phase 2).
Revisit: SSO/multi-app requirement, or multi-host app tier (then shared rate limiting).
