# D13. Test Data Management

## Fixtures and factories
- Builder factories under backend/tests/fixtures/factories: make_org, make_branch, make_party,
  make_variant, make_lot, make_receipt, make_batch, make_journal... Each returns persisted objects
  created THROUGH PUBLIC FACADES (never raw cross-module INSERTs), so fixtures cannot violate the
  very boundaries tests protect.
- Every test gets its own org (and branch where relevant). No shared mutable state across tests.
- Deterministic timestamps via a frozen clock fixture; deterministic UUIDs where ordering matters;
  fixed Decimal context; fixed hypothesis seed.
- Policy fixtures are EXPLICIT and named (e.g., policy_moisture_case_A), never implicit defaults.
- Reference data (UoM factors, COA template) loaded from the same provisional seed templates as
  production init, clearly marked provisional (P0.3 D12).

## Isolation and cleanup
Per-worker database built by full Alembic upgrade. Default strategy: each test runs inside a
transaction that is rolled back; tests that must commit (concurrency, triggers at COMMIT, outbox)
use a dedicated database with truncation cleanup of their own rows. Concurrency scenarios never
share a database with other tests. No test depends on another test's leftovers.

## Synthetic rice-mill dataset (fictional only)
Reusable dataset exercising ownership, inventory, production, and accounting together:
multiple suppliers and customers; raw/white/steam/sella/broken rice plus bran and husk variants;
2 branches and 4 warehouses (incl. WIP and in-transit locations); paddy lots with weighbridge
tickets and quality inspections; multi-stage production batches yielding head rice, broken, bran,
husk and typed losses; owned AND customer-owned/toll/amanat lots; sales orders, deliveries,
invoices, returns; payments and advances; posted journals and reversals; open and closed periods.

Rules: 100% fictional names/contacts; NO real personal or commercial customer data ever committed.
Dataset is versioned, deterministic, and documented; it is distinct from demo data (never loaded in
production) and from production initialization seeds. Large-scale perf variant is generated from
the same builders with a fixed seed.
