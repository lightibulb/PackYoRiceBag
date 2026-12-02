# ADR-007: Inventory — Hybrid Append-Only Ledger + Transactional Balances
Status: Accepted
Context: multidimensional stock; concurrency; auditability; rebuildable truth required.
Options: ledger-only (sum on read); balance-table-only; hybrid.
Decision: hybrid (D7): StockMovement append-only ledger is authoritative; StockBalance maintained
in the same transaction; balance rows are the lock target; nightly recompute reconciliation with
ZERO drift tolerance; corrections only via compensating documents.
Rationale: fast availability checks under row locks + provable reconstruction; balance-only model
rejected because it permits silent history rewrites.
Consequences: every quantity change flows through one inventory service; bypass is a HARD CI violation.
Risks: hot-row contention on popular bulk keys [A] → benchmark; drift via bypass → privilege tests.
Revisit: measured contention exceeding targets → key sharding or queue-per-key design (new ADR).
