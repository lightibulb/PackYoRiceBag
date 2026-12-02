# D16. Implementation Constraints — MANDATORY rules for every future coding agent

Violation of any HARD rule fails CI or review. Agents must not renegotiate these without a new ADR.

## Boundaries
1. Write only your module's schema. Cross-module effects go through the owner's application service.
2. Domain layer imports nothing from FastAPI, SQLAlchemy, or infrastructure. Enforced by import-linter.
3. No generic repository. Named intent methods only. No interface-per-class ceremony.
4. Reporting is read-only at DB privilege level.

## Data and numbers
5. All money/quantity arithmetic uses Decimal / PG NUMERIC. Floats for money or quantity are forbidden.
6. Timestamps stored UTC; business dates in Asia/Karachi via org settings.
7. IDs: application-generated UUIDv7. Human document numbers via platform NumberSeries (allocated
   under advisory lock at posting; continuity rules per R-05 validation).
8. `lazy="raise"` on all relationships; explicit loading only. No implicit N+1.

## Inventory
9. Every quantity change is a StockTransaction via the inventory service. Direct balance/ledger
   writes outside it are forbidden. Ledger rows are never updated or deleted.
10. Balance rows are locked (FOR UPDATE, single-table key lookup) before availability checks;
    predicate re-checked after lock; multi-key commands lock in canonical sorted order.
11. No silent negative stock. Discrepancies only via approved adjustment documents.
12. Ownership/custody immutable on a lot. Toll/customer/amanat stock never commingled with owned stock.
13. Reservations never touch physical quantity; they encumber availability only.

## Production and costing
14. Stage runs support N inputs / M outputs. Mass balance checked with configured tolerance.
15. Physical production records contain NO money fields. Valuation only in costing module,
    synchronous with completion, referencing a policy version.
16. Abnormal loss is expensed, never inventoried. Loss bands are configuration, not constants.

## Finance
17. All journals created by finance.post via PostingRule configuration. Operational modules never
    insert journal lines.
18. Posted journals/documents are immutable. Corrections = linked reversal + re-issue. No edit/delete
    endpoints for posted records — ever.
19. Journal balance validated in aggregate AND by deferred constraint trigger; trigger migrations
    ship with proof tests. Never claim a plain CHECK enforces cross-row balance.
20. Unique (source module, source document, posting kind) on journals; idempotency keys on all
    stock/financial commands; inbox dedup for async consumers.
21. FiscalPeriod row locked during posting checks and during close.

## Transactions
22. One command handler = one transaction; module services never self-commit inside a command.
23. READ COMMITTED default; retry only 40P01/40001/transient with idempotency key, max 3, jittered.
24. Outbox rows written in the same transaction as their effects. Async work must never be a
    correctness prerequisite.
25. All DB-touching endpoints are sync def. Never mix async endpoints with sync sessions.

## Policy and compliance
26. No hardcoded tax rates, WHT classifications, moisture/katoti values, loss bands, or costing
    methods. Everything via effective-dated policy configuration (ADR-015). Unresolved [O] items:
    build the seam, do not pick the value.
27. Every query is org/branch-scoped from actor grants; negative-authorization tests required.
28. SoD guards (creator/approver/poster) on financial transitions per workflow policy.

## Process
29. Alembic migrations hand-reviewed; expand-contract only; destructive change requires ADR.
30. D10 scenario suite + ledger reconciliation tests run on real PostgreSQL in CI; SQLite forbidden
    for invariant tests. Domain coverage ≥ 90%.
31. No new infrastructure (broker, Redis, search engine, k8s) without an Accepted ADR.
32. OpenAPI→TS client regenerated in CI; drift fails the build.
