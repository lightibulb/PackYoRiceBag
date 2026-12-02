# D1 — Executive Architecture Summary

## Recommendation in one paragraph

PackYoRiceBag will be built as a **modular monolith** in **TypeScript** on **Node.js (Fastify)**, persisting to **PostgreSQL 16+**, with a **React + Vite** single-page frontend served by the same backend. Modules are organised as **DDD bounded contexts** with **hexagonal (ports-and-adapters) boundaries at the module level**. Within a module, domain logic is separated from application orchestration and infrastructure. Cross-module communication goes through explicit **application-service interfaces** and an **internal domain-event table (transactional outbox)**; a small worker process drains the outbox for non-critical work. No message broker, no microservices, no caching tier, and no separate reporting database are introduced at P0.1.

## Architectural principles (authoritative)

1. **Correctness over fashion.** Accounting and inventory invariants are enforced at the database boundary and tested with property-based and integration tests.
2. **Explicit ledgers.** Inventory is an immutable movement ledger plus materialised balances. Accounting is an immutable double-entry ledger. Nothing else is trusted as the truth.
3. **Ownership is not custody is not valuation.** These are three independent axes on every stock record.
4. **Immutable history.** Submitted and posted documents are never silently edited; corrections are represented as reversals or compensating documents.
5. **Idempotency everywhere.** Every mutating API accepts an idempotency key; every outbox consumer is idempotent.
6. **Boring infrastructure first.** Single Postgres instance, single application image, single VPS. Growth path defined but not pre-paid.
7. **Configuration over hard-coding.** Moisture, katoti, and tax policies are data, not code paths.

## Module map (summary — details in D5)

| Context | Core responsibility |
|---|---|
| IAM | Users, roles, permissions, sessions |
| Organisation & Administration | Orgs, branches, warehouses, cost centres, fiscal periods |
| Master Data | Parties, products, variants, UoMs, tax rules |
| Procurement | Purchase contracts, purchase receipts, supplier settlements |
| Weighbridge & QC | Weighbridge tickets, quality inspections, deductions |
| Inventory & Warehousing | Lots, movements, balances, reservations, transfers |
| Production & Processing | Production batches, stage operations, genealogy, mass balance |
| Cost Accounting | Joint-product costing, byproduct valuation, overhead absorption |
| Sales & Distribution | Orders, deliveries, returns |
| Financial Accounting | Chart of accounts, journals, AP/AR, banking, reporting |
| Tax & Compliance | Tax rules, withholding, filings (configurable) |
| Reporting & Analytics | Read-model / materialised views |
| Document Management | Attachments, generated PDFs, retention |
| Notifications & Workflow | Approval chains, notifications, escalation |

## Key architectural decisions (summary — full ADRs in D14)

| ADR | Decision | Status |
|---|---|---|
| ADR-001 | Modular monolith, not microservices | Accepted |
| ADR-002 | TypeScript + Fastify backend | Proposed |
| ADR-003 | React + Vite frontend | Proposed |
| ADR-004 | PostgreSQL 16+ only datastore | Accepted |
| ADR-005 | DDD bounded contexts as module boundaries | Accepted |
| ADR-006 | REST + JSON API with strict conventions | Proposed |
| ADR-007 | Hybrid inventory: movement ledger + materialised balance | Accepted |
| ADR-008 | Immutable double-entry journal ledger | Accepted |
| ADR-009 | SERIALIZABLE for financial postings; row-locks for stock | Proposed |
| ADR-010 | Session auth + RBAC, no JWT for browser | Proposed |
| ADR-011 | pg-boss background queue (no Redis) | Proposed |
| ADR-012 | Single-VPS Docker Compose deployment | Proposed |

## What this phase explicitly does NOT decide

- Exact moisture and katoti formulas (field-validation required).
- Whether sales tax and FBR integration is in scope for go-live (OPEN).
- Whether Toll milling and amanat accounting ship in v1 (ASSUMPTION: yes, modelled but feature-flagged).
