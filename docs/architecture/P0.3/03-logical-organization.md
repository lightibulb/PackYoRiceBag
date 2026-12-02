# D3. Logical Database Organization

## Schemas mirror bounded contexts (P0.1 ADR-005)
    platform, iam, org, mdm, procurement, weighqc, inventory, production,
    costing, sales, finance, tax, documents, workflow, reporting

PostgreSQL schemas are namespaces, NOT the bounded contexts themselves. The bounded context is the
Python module; the schema is its persistence namespace. A module owns its tables; foreign modules
call its facade. Cross-module FKs are allowed for referential integrity; cross-module DML is not.

## Naming
No module prefixes on tables (schema provides namespace). Tables singular snake_case (P0.2 D8).
Example: inventory.stock_movement, finance.journal_line, procurement.purchase_receipt.

## Roles and privileges (P0.3 refinement 1)
| Role | Purpose | Grants |
|---|---|---|
| pyrb_owner | migrations/DDL | owns schemas/objects; not used by runtime |
| pyrb_app | runtime | member of all module roles; DML on module schemas |
| pyrb_report | reporting | SELECT only on designated views/tables; no DML |
| pyrb_mod_<module> | NOLOGIN grant-verification roles | DML only on own schema |

Runtime uses pyrb_app because a single transaction spans modules (purchase receipt -> inventory ->
costing -> finance). Per-module roles are grant-tested to prove schema grant structure; they are NOT
switched per call initially (SET ROLE per facade call is overengineering for solo dev). Runtime
boundary enforcement is import-linter + AST architecture tests + facade contract tests. Reporting
role is genuinely read-only at DB level. Future hardening: SET LOCAL ROLE per command (deferred ADR).

## Table boundary rules
- A module writes only its own schema via its application service.
- Foreign modules read via query facades or designated read views.
- Alembic env.py may import all module models (composition exception).
- reporting schema owns materialized views over other schemas (read-only projections).
- platform owns audit, outbox, jobs, idempotency, numbering, settings mechanism.
