# ADR-001: Architecture Style — Modular Monolith with Selective DDD
Status: Accepted
Context: One developer + AI-assisted implementation; limited infra; ERP requires cross-domain
ACID (stock + costing + GL); research provisional direction existed but required re-evaluation.
Options: modular monolith; microservices; plain layered monolith; full hexagonal/clean ceremony;
event-sourced CQRS; external event-driven system.
Decision: Modular monolith; DDD bounded contexts and aggregates; hexagonal ports only where a
second adapter is plausible (storage, notifications, tax determination); in-process events +
transactional outbox; append-only ledgers without event-sourcing infrastructure.
Rationale: Single-DB transactions give correctness cheaply; module fences give maintainability;
avoids distributed-transaction sagas and ops burden with zero current benefit.
Consequences: one deployable + worker; schema-per-module; strict write-ownership rules; module
extraction remains possible via outbox seam.
Risks: fence erosion by AI-generated code → mitigated by import-linter + DB privilege tests in CI.
Revisit: sustained multi-team development, or measured scaling limit of single DB.
