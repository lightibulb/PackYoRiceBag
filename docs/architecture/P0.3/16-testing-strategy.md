# D16. Database Testing Strategy

## Real PostgreSQL mandate
All schema/constraint/FK/unique/transaction/rollback/concurrency/deadlock/idempotency/migration/
isolation/journal-balance/inventory-reconciliation tests run against REAL PostgreSQL (same major as
prod). SQLite is FORBIDDEN for these (P0.2 D12). Mocks only for external ports. Local Termux uses
native PG; CI uses PG service container. Cite: P0.1 D12; P0.2 D12.

## Test catalogue (mandatory)
Inventory:
- no unauthorized negative stock (CHECK + lock + availability re-check).
- reservation totals cannot exceed available (CHECK + lock).
- ownership cannot change silently (immutability trigger).
- transfers atomic (paired lines; conservation trigger; rollback).
- movement history reconciles with balances (recompute job; zero drift).

Production:
- input/output mass balance validated (policy-aware; tolerance config).
- multiple inputs and outputs supported.
- genealogy traceable (recursive CTE).
- invalid cycles prevented (DAG check).
- abnormal loss separately identifiable.

Accounting:
- every posted journal balances (app + deferred trigger proof).
- posted journal lines cannot be silently modified (immutability trigger).
- duplicate posting prevented (unique source ref + idempotency).
- closed periods reject prohibited postings (period lock).
- reversals preserve original history (linked contra-entry).

Organization isolation:
- cross-org references rejected (composite FKs).
- users cannot access unauthorized org records (app negative-auth tests).

Migrations:
- clean DB builds from migrations (CI upgrade head on empty).
- existing data survives supported migrations (seeded clone test).
- failed migrations do not leave unknown partial state (txn rollback or documented cleanup).

Concurrency (P0.1 D10 scenarios 1-8):
- concurrent reservations/issues; shared stock consumption; duplicate receipt; duplicate event;
  period close vs posting; interrupted transfer; batch failure after inputs.

## Tools and organization
pytest + real PG (per-run template DB); hypothesis for ledger/mass-balance properties; threads/
processes for concurrency; backend/tests/{unit,integration,concurrency,architecture}. Architecture
tests: facade imports, commit-scan, DB privileges (reporting read-only; module role grants).
Migration tests: upgrade/downgrade (if reversible), data migration on seeded clone, drift check.

## Acceptance
ADR-009 proof suite must pass before inventory/finance implementation acceptance. ADR-008 trigger
proof tests are a release gate. Every fixed bug gets a failing-first regression test.
