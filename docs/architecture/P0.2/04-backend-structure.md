# D4. Backend Module Structure

## Layer profiles [R]
| Profile | Layers | Modules | Reason |
|---|---|---|---|
| Full | domain+application+infrastructure+api | iam, procurement, weighqc, inventory, production, costing, sales, finance, tax | cross-line invariants, money/stock correctness |
| Lean | application+infrastructure+api | org, mdm, documents, workflow | catalog/CRUD; rules in application services |
| Read-only | application+infrastructure(views)+api | reporting | no writes; DB role read-only |

Do not add domain/ to a lean module for symmetry; add only when a real aggregate invariant
emerges, via normal refactor.

## Two persistence patterns
1. Aggregate pattern (pure domain class + ORM + explicit mapping) REQUIRED only for:
   JournalEntry(+lines), StockTransaction(+movements), StockReservation, StageRun(+inputs/
   outputs/losses), ProductionBatch, PurchaseReceipt(+deductions), Payment(+allocations),
   SalesInvoice, Delivery, SalesReturn, PurchaseContract, WeighbridgeTicket.
   Justification: multi-line invariants unit-testable without DB.
2. Record pattern (ORM model IS the record; application enforces rules) for catalog/simple:
   Party, PartyRole, Product, ProductVariant, Warehouse, Location, Employee, TaxRule config,
   FileObject, ApprovalPolicy, LedgerAccount, FiscalPeriod, CostCenter, BankAccount.
No third pattern; do not apply aggregate pattern to record entities.

## Artifact placement (full profile)
| Artifact | Location |
|---|---|
| aggregate roots | domain/aggregates.py |
| value objects | domain/value_objects.py |
| domain rules/services | domain/rules.py (pure; policy passed in) |
| domain events | domain/events.py (past tense; emitted to outbox in-txn) |
| module error codes | domain/errors.py (subclass platform AppError) |
| commands/services | application/commands/<verb>_<entity>.py (one handler = one txn) |
| queries | application/queries/ (branch-scoped; views ok) |
| repository interfaces | application/ports.py (Protocol; named intent) |
| repository impls | infrastructure/repositories.py (never commits inside command) |
| ORM models | infrastructure/models.py (schema=<module>; lazy=raise) |
| internal/public DTOs | application/dto.py (public exported via facade) |
| edge validators/DTOs | api/schemas.py (Pydantic; shape only) |
| policies | domain/policies.py types+evaluation + infra persistence + app admin |
| adapters | infrastructure/ (implements application ports) |
| routes | api/routes.py (sync def; thin) |
| job handlers | application/jobs.py (registered in worker.py; idempotent) |

## Transaction ownership (P0.1 rule 22, structural)
Command handler opens session.begin() and is the ONLY committer in the chain. Services/repos
receive Session; never begin/commit/rollback. Worker job runner owns txn for async handlers.
Enforced by AST scan forbidding .commit(/.begin( outside application/commands/, jobs.py,
worker.py, platform runtime, tests.

## Composition roots
## Composition roots

**Deployment status: target state, not yet implemented.** This repository snapshot
does not contain `worker.py`, `Dockerfile`, Compose files, or the frontend SPA.
`main.py` (routers, error handlers, middleware, DI); `worker.py`
(outbox+job+scheduler registration); `alembic/env.py` (all module models). These
three are the only wide-import files once worker.py exists.

## Facade contract
Each module __init__.py defines __all__ (public services + DTOs). Foreigners import package root
only. Facade changes are public-interface changes (agent rule 6). Signatures in module README.

## Critical workflow shape (sequence, not code)
Receipt posting: procurement handler opens txn -> weighqc facade query -> procurement domain
deductions -> inventory.receive(DTO) -> costing.value_receipt(DTO) -> finance.post(DTO) ->
outbox emit -> commit. Same shape for delivery, stage completion, invoice, payment. Atomicity
from single Session; boundaries from facades; no handler touches foreign tables.
