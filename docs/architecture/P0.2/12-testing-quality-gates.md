# D12. Testing Strategy and Quality Gates

## Test organization
| Type | Location | DB | Notes |
|---|---|---|---|
| Unit/domain | backend/tests/unit/<module> | none | pure aggregates/rules; hypothesis for ledger/mass-balance |
| Application/integration | backend/tests/integration/<module> | real PG | services+facades+API; per-run template DB |
| Concurrency proof | backend/tests/concurrency | real PG | P0.1 D10 scenarios 1-8; threads; ADR-009 gate |
| Architecture | backend/tests/architecture | real PG (privilege) | facade imports; commit-scan; role privileges; error shape |
| Migration | CI job | real PG | alembic upgrade empty DB + drift check |
| Frontend unit | co-located *.test.tsx | - | Vitest+RTL |
| E2E | e2e/specs | real PG via stack | Playwright; CI only (no Termux browsers) |
| Regression | alongside owning category | as needed | every fixed bug gets failing-first test |

SQLite FORBIDDEN for invariant/concurrency/repository tests. Mocks only for external ports
(storage, notifications), never for PG behaviour under test.

## Mandatory ERP coverage
Double-entry balance (trigger proof); inventory reconciliation (recompute=balance, zero drift);
negative-stock prevention; ownership separation (custody never valued/commingled); production mass
balance (multi-input/output, tolerance, abnormal loss); joint-product allocation (policy-driven,
totals reconcile); idempotent submission; concurrent reservations/issues (scenarios 1-3);
fiscal-period restrictions (scenario 6); audit immutability; SoD guards; negative authorization
(cross-branch/org denied); rounding reconciliation.

## Fixtures and seeds
tests/fixtures: builder factories (make_party, make_lot, make_receipt), deterministic, no ORM dumps;
scenario builders compose aggregates legally through facades. backend/seeds: reference templates ONLY
(COA, UoM), PROVISIONAL values, explicit documented loader, NEVER auto-run in prod, no real party data.
Test data never leaks into seeds; seeds never imported by runtime.

## Quality gates
| Check | Local (check.sh) | CI |
|---|---|---|
| ruff format --check + ruff check | yes | yes |
| mypy | yes | yes |
| import-linter + architecture tests | yes (PG running) | yes |
| pytest unit + integration | yes (local PG) | yes (PG service) |
| concurrency suite | recommended | yes blocking |
| frontend tsc + eslint + vitest | yes | yes |
| OpenAPI drift (export+regen diff) | when API touched | yes blocking |
| alembic dry-run empty DB | when migrations touched | yes blocking |
| pip-audit / npm audit | weekly | yes (high/critical block) |
| Playwright smoke + image builds | no (Termux) | yes blocking |

Honesty rule: claim tests pass ONLY with executed commands + observed results (D13 template).
"Should pass" is a failure state, not a pass.
