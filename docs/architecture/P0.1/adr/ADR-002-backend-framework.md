# ADR-002: Backend — Python 3.12 + FastAPI with Synchronous SQLAlchemy
Status: Accepted
Context: User lean FastAPI; needs Decimal-safe money, explicit transactions/locks, OpenAPI,
Termux compatibility, low RAM.
Options: FastAPI; Django+DRF; NestJS. Async vs sync DB access evaluated separately.
Decision: FastAPI with sync `def` endpoints (threadpool) + SQLAlchemy 2.0 sync sessions. Async
SQLAlchemy rejected initially.
Rationale: explicit locking/transaction semantics without async pitfalls; Pydantic edge validation;
Django admin is not an ERP UI; single language ecosystem for one dev.
Consequences: threadpool ceiling (~40) matches user targets; pool sizing budgeted vs PG
max_connections; mixing async endpoints with sync sessions is FORBIDDEN (file 16).
Risks: threadpool saturation under burst → load test gate; ecosystem pin drift → lockfile.
Revisit: >40 sustained concurrent users, or measured I/O-bound bottleneck.
