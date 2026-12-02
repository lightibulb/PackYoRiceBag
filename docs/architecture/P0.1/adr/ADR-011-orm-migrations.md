# ADR-011: ORM and Migrations — SQLAlchemy 2.0 + Alembic
Status: Accepted
Context: user lean; explicit unit-of-work and lock control needed; triggers/constraints in schema.
Options: SQLAlchemy+Alembic; Django ORM; raw SQL + query builder.
Decision: SQLAlchemy 2.0 typed mappings, sync sessions, `lazy="raise"` default, named-intent
repositories (no generic IRepository); Alembic with mandatory hand-review — autogenerate never
trusted for constraints/triggers; expand-contract migration policy.
Rationale: precise transactional control; raw-SQL escape hatch for reports; Alembic is the native
pairing.
Consequences: developers/agents must understand flush/lock semantics; migration review is a gate.
Risks: autogenerate omissions → CI checks trigger/constraint existence via proof tests.
Revisit: only with a measured productivity or performance case.
