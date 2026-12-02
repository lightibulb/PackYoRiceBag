# D8. Naming and Coding Standards

## Naming (per ecosystem; never mix within one)
| Thing | Convention | Example |
|---|---|---|
| Python packages/files | snake_case | purchase_receipt.py |
| Python classes | PascalCase | PurchaseReceiptPosted |
| Python functions/vars | snake_case | lock_balance, on_hand_qty |
| Python constants | UPPER_SNAKE | DEFAULT_CURRENCY |
| Enum members | UPPER_SNAKE, lowercase values | Status.DRAFT = "draft" |
| DB schemas | module name | inventory, finance |
| DB tables | SINGULAR snake_case | purchase_receipt, journal_line |
| DB columns | snake_case; PK id; FK <entity>_id | lot_id, owner_party_id |
| DB constraints/indexes | uq_/ck_/ix_/tg_ + table + cols | uq_journal_source_kind |
| API routes | kebab plural nouns + lowercase verb | POST /api/v1/purchase-receipts/{id}/post |
| JSON fields | snake_case end-to-end | net_weight_kg |
| Query params | snake_case | page_size, cursor |
| Pydantic schemas | <Entity>CreateRequest / <Entity>Response | PurchaseReceiptResponse |
| Commands | <Verb><Entity>Command | PostPurchaseReceiptCommand |
| Queries | List<Entity>Query / <Entity>DetailQuery | ListStockBalancesQuery |
| Events | past tense | PurchaseReceiptPosted, StockIssued |
| Error codes | module.snake_case | inventory.insufficient_available |
| Env vars | PYRB_ prefix, UPPER_SNAKE, __ nesting | PYRB_DATABASE__URL |
| Tests | test_<behavior>_<condition> | test_issue_rejects_insufficient_available |
| Concurrency tests | test_scenario_NN_<slug> | test_scenario_01_concurrent_reservations |
| TS dirs | kebab-case | features/purchase-receipts |
| TS components | PascalCase.tsx | DataTable.tsx |
| TS hooks/utils | camelCase, use* for hooks | useStockBalances.ts |
| Git branches | type/scope-slug | feat/inventory-reservations |
| Commits | Conventional Commits, scope=module | feat(inventory): add reservation expiry job |

## Coding standards (enforceable)
- Types: mypy; domain+platform pure strict; disallow_untyped_defs elsewhere; Any needs comment,
  banned in domain.
- Nulls: explicit X | None; no sentinels; no unhandled Optional.
- Validation: Pydantic at edge; invariants in aggregates; never trust edge alone.
- Exceptions: no bare except; catch specific; translate infra to platform taxonomy; never swallow.
- Functions: single responsibility; ~50 lines is a review signal not a hard limit; cohesive 90-line
  invariant fine; 200-line multi-job handler not.
- Classes: one reason to change; no god-services; no entity-per-service explosion.
- DI: constructor/function params; no module-level Session singletons; composition roots wire.
- Immutability: frozen VOs; explicit aggregate mutation; no hidden global mutation.
- Side effects: only application/infrastructure; domain pure.
- Money/quantity: Decimal only; float on money/qty is CI-blocking.
- ORM: lazy=raise; explicit loading; no N+1; parametrized SQL only.
- Endpoints: sync def for DB work; no async+sync-session mixing.
- Docstrings: required on facade exports and non-obvious invariants; reference P0.1/ADR.
- Security: P0.1 D11/D16; no secrets in code; no dangerouslySetInnerHTML; CSRF on state changes.

## AI-assisted shape
Cohesive files over micro-fragmentation; avoid 1000-line god files; mirror names across layers
(command -> handler -> repo -> route) so agents navigate by naming. Explicit over clever; no
metaprogramming that hides control flow.
