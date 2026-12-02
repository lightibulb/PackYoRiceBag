# ADR-014: Multi-Org/Branch Isolation — App-Layer Scoping Now, RLS Deferred
Status: Accepted (RLS sub-decision: Deferred)
Context: multiple branches required; multi-org isolation required; single DB; one developer.
Options: app-layer org/branch scoping; PG Row-Level Security; DB-per-org.
Decision: org_id on all operational rows; branch-scoped grants; mandatory scoping in query
services with negative-authorization tests; DB-per-org rejected (ops cost); RLS deferred as
defense-in-depth enhancement.
Rationale: app-layer is testable and simple; RLS interacts with pooling/session variables and
adds debugging complexity premature for one dev.
Consequences: a scoping bug is a data-leak bug → HARD test gate; RLS adoption later requires
session-variable plumbing design.
Risks: agent-generated queries forgetting scope → CI static check + tests.
Revisit: multi-org production tenants beyond friendly organizations → prioritize RLS.
