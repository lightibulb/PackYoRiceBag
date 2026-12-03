# P0.F.1 Task C - Python 3.12 / UUIDv7 Compatibility (T-01 High)

Preserves P0.1 ADR-002 (Python 3.12) Accepted.

## Defect
Python 3.12 stdlib uuid has NO uuid7(). Native uuid.uuid7() arrived in 3.14.
Architecture requires app-generated UUIDv7 (P0.1 rule 7, P0.3 D4/DB-003).

## Options
A third-party pinned lib (PREFERRED); B upgrade to 3.14 (contradicts ADR-002,
  unverified FastAPI/SQLAlchemy/Termux support) REJECTED; C project-owned
  generator (fallback if A fails verification).

## Candidate: uuid6
Pure Python, zero transitive deps, MIT, RFC 9562 compliant, monotonic within
process, thread-safe, works in Termux without compilation. API uuid6.uuid7().

## ADR-P0F1-001 (Proposed; pending dependency verification)
Decision: Option A (uuid6 pinned). Fallback C if verification fails.
Verification required at P1.0: 3.12 classifiers/CI; pip-audit clean;
monotonicity docs; pure-python fallback; exact pin in requirements.lock.
Only platform/ids.py imports it; thin wrapper eases later stdlib migration.
Revisit: Python 3.14 adoption -> drop dep, use stdlib uuid7().

## Reconciliation
ADR-002 unchanged; UUIDv7 requirement unchanged; requirements.lock +1 pin;
ADR register +ADR-P0F1-001 (Proposed); acceptance checklist +verification row.
