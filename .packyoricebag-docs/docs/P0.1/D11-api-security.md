# D11 — API and Security Specification

## API conventions

- **Base path:** `/api/v1/`.
- **Media type:** `application/json; charset=utf-8` for both request and response.
- **Resource naming:** plural, kebab-case: `/purchase-receipts`, `/stock-movements`.
- **HTTP verbs:**
  - `GET` — idempotent, safe.
  - `POST` — creates a resource or performs a state transition on a sub-resource (`POST /purchase-receipts/:id/submit`).
  - `PATCH` — partial update of a mutable field. Refused on posted records.
  - `DELETE` — only for drafts. Never for posted records.
- **Status codes:** 200, 201, 202 (accepted for async), 204, 400 (validation), 401, 403, 404, 409 (state conflict), 422 (unprocessable), 429 (rate-limited), 500, 503.
- **Error shape:** see the example block below.
- **Pagination:** cursor-based by default (`?cursor=...&limit=50`); offset for small list endpoints only.
- **Filtering:** `?filter[field]=value` and, for ranges, `?filter[field][gte]=...`.
- **Sorting:** `?sort=-created_at,code` (prefix minus for descending).
- **Sparse fields:** `?fields=id,code,state`.
- **Versioning:** URL path only. `v2` only if breaking. Non-breaking additions do not bump version.
- **Idempotency-Key:** required on `POST`, `PUT`, `PATCH`, `DELETE`. See D10.

Example error response:

~~~json
{
  "error": {
    "code": "INSUFFICIENT_AVAILABLE_STOCK",
    "message": "Requested 60 kg but only 40 kg available on lot 12345",
    "details": { "lotId": 12345, "available": 40, "requested": 60 },
    "traceId": "8f5c-..."
  }
}
~~~

## Application layer pattern

Every module adheres to the following structure (indented, no fences used):

    modules/<context>/
      domain/            # entities, value objects, domain services, invariants
        entities/
        value-objects/
        services/
        invariants/
      application/       # use cases (one class per use case), orchestration
        commands/
        queries/
        ports/           # outbound interfaces (repos, external)
      infrastructure/    # adapters: Drizzle repos, HTTP clients
        repositories/
        mappers/
      http/              # Fastify route handlers (thin), Zod schemas
        routes/
        schemas/
      index.ts           # public module interface (only exports application ports)

**Rules:**

- Route handlers must be thin: validate body with Zod, call one use case, map result to HTTP. No domain logic in `http/`.
- Use cases own the transaction boundary (`db.transaction(async tx => { ... })`).
- Domain entities do not import Postgres or Drizzle types. Only `application/ports` speak persistence-agnostic shapes.
- **No generic repository base class** across contexts. Each repository exposes the specific queries its use case needs.
- **No entity getter/setter exposure** to the HTTP layer — DTOs are mapped explicitly.

## Authentication and authorisation

- **Login:** `POST /api/v1/auth/login` with email plus password. Returns `Set-Cookie: session=<opaque>; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=86400`.
- **Session storage:** `sessions(id, user_id, created_at, last_seen_at, expires_at, ip, user_agent, csrf_token)`.
- **Logout:** `POST /api/v1/auth/logout` deletes the session and clears the cookie.
- **Password hashing:** Argon2id (memory at least 64 MiB, iterations at least 3, parallelism at least 1). Migration to future params supported via `hash_params` column.
- **CSRF:** for cookie-authenticated mutating endpoints, require an `X-CSRF-Token` header matching the session’s `csrf_token`. `SameSite=Lax` alone is not relied on. For API clients using `Authorization: Bearer <api-key>`, CSRF is not required (documented).
- **RBAC:** permissions are verbs on resources: `purchase_receipt:read`, `purchase_receipt:submit`, `journal:post`, etc. Roles are sets of permissions, per-organisation. Users can hold multiple roles.
- **Organisation and branch isolation:** every table that is organisational carries `organisation_id`; every branch-scoped table carries `branch_id`. Authorization middleware resolves user to allowed orgs and branches and **adds `WHERE organisation_id IN (...)`** to all repository queries (enforced at repository port level; verified with integration tests that a cross-org query returns empty).

## Data ownership boundaries

- Users **belong** to one organisation.
- A user may have access to multiple branches within an organisation via explicit `branch_access` rows.
- **No user can access another organisation** in v1. Cross-org access is a v2 feature requiring explicit design.
- **Separation of duties:** financial posting permission (`journal:post`) is distinct from the ability to create the document that generates it (`purchase_receipt:submit`). At least two distinct roles must exist for organisations beyond a size threshold — configurable, not enforced by the system.

## Password and secret storage

- Passwords: Argon2id, no plaintext logging.
- **Secrets** (DB credentials, SMTP, bank API keys): environment variables injected by the runtime (systemd `Environment=` or Docker Compose `.env`), never committed to git, **never** stored in the DB.
- A `.env.example` documents required keys.
- Long-lived tokens (future integrations) stored encrypted with a key from env; encryption key rotation documented but not implemented at P0.1.

## Audit trail

- **`audit_log`** table: `id, ts, actor_user_id, actor_ip, action, entity_type, entity_id, before_json NULL, after_json NULL, trace_id`.
- Inserted by every use case via an `AuditService` port. `before_json` and `after_json` for updates; not stored for reads.
- **Read access to audit log is a separate permission** (`audit:read`).
- Log is append-only; a `BEFORE UPDATE OR DELETE` trigger refuses modifications.
- **Sensitive actions** (posting, reversal, payment, period close, permission change) always produce an audit row, even if no field changed.

## Input validation

- All request bodies validated with Zod. Unknown fields stripped.
- SQL is parameterised; **no string concatenation of SQL** with user input, ever. This is a hard rule in D16.
- File uploads: MIME-sniffed server-side, size-limited, stored outside the web root, served only via an authorised route.

## Rate limiting

- Per-session: 600 req/min for reads, 60 req/min for writes, 10 req/min for auth. Enforced in-process (Fastify `@fastify/rate-limit`) using an in-memory store (v1 single-instance). Revisit when scaling horizontally.

## Backup security

- `pg_dump` runs nightly with `--format=custom`, encrypted with `age` (or `gpg`) to a public key held in env; uploaded off-box. Restore procedure tested monthly.

## Sensitive financial operations

These require **explicit re-authentication within the last 5 minutes** and are audited:

- `journal:post` and `journal:reverse`
- `period:close` and `period:reopen`
- `payment:execute` (future bank integration)
- `purchase_receipt:reverse`, `delivery:reverse`
- `stock_adjustment:approve` (above threshold)
