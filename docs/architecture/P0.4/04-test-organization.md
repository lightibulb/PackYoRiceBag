# D4. Test Repository Organization (maps to P0.2 D2)

    backend/tests/
    ├── conftest.py                  PG engine, template DB, session, frozen clock, decimal ctx
    ├── unit/                        marker: unit; NO database
    │   ├── platform/                money, quantity, ids, errors, pagination
    │   ├── procurement/             deduction engine, price basis (policy fixtures)
    │   ├── inventory/               availability, conservation, commingling rules
    │   ├── production/              mass balance, loss classification
    │   ├── costing/                 allocation, NRV, absorption (policy fixtures)
    │   ├── finance/                 journal aggregate balance, transitions
    │   └── sales/ tax/ weighqc/     pure rules
    ├── integration/                 markers: integration (+db where relevant); REAL PG
    │   ├── <module>/                service, repository, API tests per module
    │   ├── db/                      constraints, triggers, deferred balance, composite FKs
    │   └── migrations/              upgrade chain, data migrations, failure behaviour
    ├── concurrency/                 marker: concurrency; REAL PG; multi-connection
    │   └── test_scenario_a..g.py    D7 scenarios (plus P0.1 D10 scenarios 1-8 mapping)
    ├── architecture/                marker: architecture
    │   ├── test_import_boundaries.py
    │   ├── test_commit_ownership.py
    │   ├── test_db_privileges.py
    │   └── test_error_contract.py
    ├── security/                    marker: security; authz, injection, leakage, SoD
    ├── perf/                        marker: perf; scheduled, non-blocking trend
    ├── fixtures/                    builders/factories; deterministic; no ORM dumps
    │   ├── factories/               make_party, make_lot, make_receipt, make_batch...
    │   ├── policies/                EXPLICIT policy fixtures (never invented defaults)
    │   └── synthetic_mill.py        reusable fictional mill dataset (D13)
    └── vectors/                     golden numerical vectors + provenance (D10)

    frontend/src/**/*.test.tsx       co-located component/hook tests
    frontend/tests/setup.ts          Vitest + RTL setup
    e2e/specs/                       workflow_a..f (CI only)
    e2e/playwright.config.ts

Rules:
- Unit tests never import SQLAlchemy models or open sessions.
- Integration/concurrency/db/security/migrations always use real PG fixtures.
- Fixtures are code-built through public facades, not raw cross-module INSERTs.
- Golden vectors are data files with provenance metadata, reviewed like code.
- No test imports another test module; shared helpers live in fixtures/.
- Test naming: test_<behavior>_<condition>; concurrency: test_scenario_<x>_<slug> (P0.2 D8).
