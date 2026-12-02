# ADR-005: Module Boundaries and Write Ownership
Status: Accepted
Context: 14 candidate contexts from research; shared single database tempts cross-module writes.
Options: package-only boundaries; schema-per-module + service facades; separate DBs per module.
Decision: 14 modules + platform kernel (D5); PostgreSQL schema namespace per module; writes only
by owner via application services; cross-module FKs allowed for integrity; reads via facades or
designated read views; ownership conflicts resolved as listed in D5.
Rationale: fences enforceable by CI (import rules) and DB privileges without distributed cost.
Consequences: orchestration handlers span modules transactionally but never touch foreign tables.
Risks: facade bypass by generated code → privilege tests + import-linter as HARD CI gates.
Revisit: module extraction need (new ADR), or evidence a boundary causes chronic friction.
