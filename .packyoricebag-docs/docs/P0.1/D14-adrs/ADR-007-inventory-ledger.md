# ADR-007 — Inventory: movement ledger plus materialised balance

**Status:** Accepted
**Date:** P0.1

## Context
Stock needs to be auditable, reconciled, and concurrency-safe. Options: pure ledger (compute balance on the fly), pure balance (update in place), hybrid.

## Options considered
- **Pure ledger** — no balance table; balance computed by SUM on movements.
  - Pro: single source of truth, trivially correct.
  - Con: linear cost for hot queries; locking by movement append-only is difficult without a header table.
- **Pure balance** — no movement ledger, only current balance.
  - Pro: fast; simple.
  - Con: destroys auditability; cannot reconcile or replay; unacceptable for an ERP.
- **Hybrid (chosen)** — immutable movement ledger plus `stock_balance` row per lot updated within the same transaction.

## Decision
Hybrid. Ledger is authoritative. Balance is a materialised cache, updated atomically, reconcilable.

## Rationale
- Speed of balance queries.
- Auditability and reconciliation preserved.
- Locks on `stock_balance` serialise concurrent writers correctly.
- Reconcile job (nightly) catches any drift.

## Consequences
- Positive: both correct and fast.
- Negative: two writes per operation (movement plus balance update); slight write amplification.
- Neutral: reconcile job must be maintained.

## Risks
- A code path that updates balance without inserting a movement. Mitigation: DB trigger plus integration test plus code review. See D16.

## Revisit conditions
- If a lot acquires very high movement volume (millions), consider partitioning `stock_movement` by lot or by date. Not needed at v1.
