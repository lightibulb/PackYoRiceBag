# D6. Module Dependency Matrix and Communication Rules

Allowed dependencies (caller -> callee), from P0.1 D5 + refinement 2.

| Module | May call (sync facades) | May read | Never import/call |
|---|---|---|---|
| iam | org | org | any ledger module |
| org | - | - | all business modules |
| mdm | org | org | ledgers, stock, money |
| procurement | mdm, weighqc, inventory, costing, finance, tax | mdm, weighqc | inventory/finance internals |
| weighqc | mdm | mdm | procurement, inventory, finance |
| inventory | mdm, org | mdm, org | procurement, sales, production, costing, finance |
| production | inventory, mdm, costing | inventory, mdm | finance directly; sales |
| costing | inventory, finance, mdm | inventory, mdm | production, procurement, sales (receives facts DTOs) |
| sales | mdm, inventory, costing, finance, tax | mdm, inventory | inventory/finance internals |
| finance | iam, org, mdm, tax | iam, org, mdm, tax | procurement, sales, inventory, production, costing (receives PostingRequest) |
| tax | mdm | mdm | finance (returns determination; finance posts) |
| documents | platform | platform | business modules |
| workflow | iam, org, platform | iam, org | document state (owner transitions) |
| reporting | - (no commands) | ALL via query facades/views | any write path |
| platform | - | - | ALL modules |

Callee-never-imports-caller breaks cycles: costing/finance/tax are downstream providers receiving
self-contained DTOs, knowing nothing about callers.

## Layer direction (inside every module)
api -> application -> domain; infrastructure implements application ports and uses domain types.
domain imports ONLY platform pure parts (ids, money, quantity, errors, clock, pagination).
application MAY use SQLAlchemy Session; domain MAY NOT. api NEVER imports infrastructure.

## Enforcement (not discipline)
1. import-linter layered contracts per module; forbidden platform->modules; forbidden
   domain->{sqlalchemy, fastapi, platform.db/outbox/jobs/...}.
2. AST architecture test: facade-only cross-module imports; composition-root whitelist.
3. AST scan: commit/begin ownership (D4).
4. DB privilege test (real PG): module roles cannot write foreign schemas; reporting read-only.
5. Acyclic-siblings contract: no circular imports between module packages.

## Communication modes
| Mode | When | Mechanism | Txn |
|---|---|---|---|
| Direct facade call | correctness-critical (receive/issue/value/post) | caller invokes callee service with Session | SAME txn |
| Outbox integration event | non-critical (notify/refresh/export) | outbox.emit in-txn; worker SKIP LOCKED | NEW txn; inbox dedup |
| Job handler | scheduled/expiry/reconciliation | platform.jobs; module jobs.py | own txn; advisory singleton |
| Ambient in-process bus | NOT USED | - | - |

Refinement [R]: no hidden pub/sub. Domain events are explicit outbox records; control flow stays
readable. Atomicity via single Session through facades; each callee writes only its schema;
caller owns commit; any raise rolls back all. Async never a correctness prerequisite.
