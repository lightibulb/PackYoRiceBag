# ADR-010 — Authentication and authorisation: session cookie plus RBAC

**Status:** Proposed
**Date:** P0.1

## Context
SPA on same origin. No third-party API consumers in v1. Need strong browser security (CSRF, XSS) and clear RBAC.

## Options considered
Session cookie (chosen); JWT access plus refresh; OAuth2/OIDC; mTLS.

## Decision
Session cookie (httpOnly, Secure, SameSite=Lax) plus CSRF header plus opaque session ID in Postgres. Argon2id passwords. RBAC with verbs on resources.

## Rationale
- Sessions can be revoked instantly; JWTs cannot.
- No need for a separate auth server in v1.
- CSRF mitigated by explicit header plus SameSite.
- OIDC deferred; can be added as an adapter without changing the session store.

## Consequences
- Positive: strong, simple, revocable.
- Negative: every request hits the DB for session lookup — mitigated by an in-process LRU cache of sessions keyed by session id.
- Neutral: horizontal scaling works because sessions are in Postgres.

## Risks
- Stolen session cookie. Mitigation: HTTPS only, no subdomain sharing, short session TTL (24 h with rolling renewal), logout invalidates session id.

## Revisit conditions
- When external API consumers appear, add API keys (with scopes) as a parallel auth method.
