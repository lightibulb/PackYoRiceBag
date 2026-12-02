# ADR-006: API — REST with Explicit Command Sub-resources
Status: Accepted
Context: document-lifecycle-heavy ERP; one first-party SPA; idempotent financial commands needed.
Options: REST; GraphQL; gRPC; tRPC.
Decision: REST/JSON /api/v1; noun resources + POST {id}/submit|approve|post|reverse|cancel;
problem+json errors; keyset pagination; If-Match on drafts; Idempotency-Key on stock/money commands;
OpenAPI-generated TS client.
Rationale: transitions are domain commands, not field edits — REST sub-resources model this
honestly; GraphQL adds authorization/caching complexity for no current gain.
Consequences: more endpoints per screen; additive-only evolution within v1.
Risks: command endpoint sprawl → naming convention enforced in review.
Revisit: multi-client aggregation pain measured in practice.
