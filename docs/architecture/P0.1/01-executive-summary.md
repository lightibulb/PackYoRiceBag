# D1. Executive Architecture Summary

## Recommendation [R]
PackYoRiceBag is a **modular monolith** with DDD-derived bounded contexts, deployed as
one FastAPI application + one worker process against a single PostgreSQL database.
Correctness-critical operations (stock movements, costing, journal posting) execute in
**one database transaction** inside the monolith. Non-critical side effects (notifications,
exports, report refresh, reconciliation) run asynchronously through a **PostgreSQL-backed
outbox and job queue**. No message broker, no Redis, no microservices at this stage.

Core architectural pillars:
1. Append-only **stock movement ledger** + transactionally maintained balance table (hybrid).
2. Append-only **double-entry journal** with deferred database-level balance enforcement.
3. **Ownership, custody, stage, condition, location, reservation, valuation** as independent
   inventory dimensions.
4. **Physical production records separated from financial valuation records**, bridged by a
   Cost Accounting module with effective-dated, configurable costing policies.
5. **Configurable commercial/tax policies** (deduction types, price basis, WHT trigger points)
   — no hardcoded business rules where research is unresolved.
6. **Idempotent commands + explicit row locking** for all concurrent stock/financial writes.
7. Posted documents are immutable; corrections are linked reversals plus re-issue.

## R1 — Architecture style evaluation
| Pattern | Verdict | Reason |
|---|---|---|
| Modular monolith | ADOPT [R] | One developer + AI assistance; single DB gives real ACID across inventory+GL; module fences prevent big-ball-of-mud; cheapest to operate; extractable later. |
| Microservices | REJECT | Distributed transactions across stock/costing/GL would replace one DB transaction with sagas — massive correctness risk and ops cost for zero current benefit. Enterprise label is not a justification. |
| Layered monolith (no module fences) | REJECT as sole structure | Layers alone do not stop Procurement writing Inventory tables. Module boundaries are the primary fence; layering is used *inside* each module. |
| Hexagonal / Clean architecture | ADOPT selectively | Domain layer pure Python (no FastAPI/SQLAlchemy imports); ports only where a real second adapter exists (file storage, notifications, tax determination). Reject ceremony: no interface-per-class, no generic repositories. |
| Domain-driven design | ADOPT selectively | Bounded contexts, aggregates, invariants, ubiquitous language. Reject full CQRS/Event Sourcing; ledgers are append-only by domain nature, not by ES infrastructure. |
| Event-driven architecture | ADOPT in-process only | Domain events + transactional outbox inside one DB. External broker REJECTED until a measured need exists (ADR-012). |

## Transactional posture
- Default isolation: PostgreSQL READ COMMITTED + explicit row locks (ADR-009). [V: documented PG semantics]
- Operational document "posting" = one transaction spanning owning modules via their
  application services only (never cross-module table writes).
- Async only for effects whose delay cannot corrupt stock or money.

## Deliberate rejections (overengineering guard)
No Kubernetes, no Kafka/RabbitMQ, no Redis, no Elasticsearch, no GraphQL, no event sourcing
framework, no separate read database, no service mesh. Each may be revisited only via a new
ADR with measured evidence (file 15/17 revisit conditions).

## Development reality [V]
Primary development environment is Termux on Android (limited hardware). The stack must run
natively in Termux (Python, PostgreSQL, Node LTS all installable via pkg); Docker is NOT
available in Termux, so container-based verification lives in GitHub Actions CI. See file 13.
