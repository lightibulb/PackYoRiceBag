# Phase 3 entry gates

Phase 3 (procurement / paddy intake, then inventory) **must not begin** until
both gates below are satisfied. Neither may be waived silently, and neither is
satisfied by documentation alone.

## GATE-1 — Branch-level authorization architecture (D12 / ADR-025)

ADR-025 formally deferred branch-scoped authorization. Organization-level
authorization is **not** branch-level security; `branch_id` filters in read APIs
are **not** security boundaries.

Before Phase 3 implementation, produce an **approved** architecture covering all
seven areas:

1. **Membership / assignment** — how a user is bound to a branch, and by whom.
2. **Active branch context** — how the acting branch is established and validated
   server-side, never trusted from the client.
3. **Permission evaluation** — deny-by-default resolution of branch-scoped
   grants, and how they compose with organization-wide capabilities.
4. **Query enforcement** — every read and write bounded by the authorized branch
   set, not merely filtered.
5. **System operations** — how platform/system actors and maintenance tasks
   behave under branch scoping.
6. **Migration strategy** — expand-contract path from organization-only grants,
   preserving existing authority without silent widening.
7. **Cross-branch isolation testing** — negative tests proving a user cannot read
   or mutate another branch's data, including nested resources and direct
   application-handler invocation.

**Rejected shortcuts:** endpoint-level checks only; treating an org-wide grant as
branch authority; declaring the gate satisfied because organization isolation
tests pass.

## GATE-2 — Abandoned-import expiration (D10)

The 90-day abandonment window is **owner-approved policy** but **not implemented**.
Phase 2 deliberately retains `uploaded` and `preview_ready` payloads indefinitely
because purging them previously left jobs unusable.

Phase 3 must implement and document:

1. An explicit **terminal `expired` job transition** — a real lifecycle state,
   not a status invented to mask an inconsistency.
2. **Auditable expiration** — actor/system identity, scope, timestamp and outcome
   recorded in the canonical audit trail, in the same transaction as the
   transition.
3. **Lifecycle-safe concurrency control** — expiration must serialize with
   preview, approval and execution using the established lock order, so a job
   can never become executable after its payload is removed.
4. **Preservation of job and audit metadata** — only raw payload bytes are
   removed. `ImportJob`, `ImportRow` and audit events are never deleted.
5. A forward-only migration following the repository's numbering and
   expand-contract policy, tested on fresh **and** populated databases.

Until GATE-2 ships, the Phase 2 interim behaviour stands and must be described
accurately in operator documentation.

## Not a Phase 3 gate, but still open

**D11 — production ingress verification.** This is a deployment action, not an
architecture deliverable. It does not block Phase 3 design work, but production
body-size protection remains **unverified** until the deployed ingress probe
passes. See `docs/project/PHASE2-DECISIONS.md`.
