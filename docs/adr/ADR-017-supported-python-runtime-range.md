# ADR-017: Supported Python Runtime Range

Status: Accepted (owner confirmed Python 3.14 on 2026-12-03)
Date: 2026-12-03
Relates to: ADR-002 (Accepted, Python 3.12 + FastAPI). Does NOT change its status.
Relates to: ADR-P0F1-001 (Proposed, uuid6 for UUIDv7).

## Context
Observed development runtime in Termux: Python 3.14.10.
ADR-002 Accepted Python 3.12. P0.1 D2 anticipated a choice between 3.12.x and 3.13
after a dependency check; 3.14 was never evaluated. P0.F1/02 explicitly REJECTED
moving to 3.14 at that time because it contradicted ADR-002 and FastAPI, SQLAlchemy,
and Termux support were unverified.
Termux provides a single system Python. Pinning 3.12 locally would require a source
build or third-party packaging, which is fragile for a solo developer and conflicts
with the P0.1 D12 HARD requirement that the full stack run natively in Termux.

## Proposed decision
Declare a supported range of >=3.12,<3.15 rather than a single minor version.
- Application source MUST remain 3.12-compatible. No 3.13+ or 3.14+ only syntax.
- CI runs the test suite on BOTH 3.12 and 3.14 against PostgreSQL 17.
- The exact interpreter version is recorded in docs/project/STATUS.md.
- ruff target-version stays py312 so 3.12 compatibility is enforced by tooling.

## Verification required before acceptance
1. fastapi, pydantic, pydantic-settings, sqlalchemy, psycopg, alembic install on
   Termux 3.14 and on CI 3.12 and 3.14.
2. pydantic-core availability confirmed on Android aarch64 (wheel or Rust build).
3. Full unit, integration and architecture suites green on both interpreters.
4. pip-audit clean at the locked versions on both interpreters.
5. requirements.lock generated and committed; reproducibility demonstrated.
6. PostgreSQL major parity (17) confirmed for local, CI and production.

## Consequences
- Deviation from the P0.1 D2 single-minor pin plan; recorded openly, not hidden.
- Two-interpreter CI matrix costs extra minutes but protects the Accepted 3.12 baseline.
- If accepted, ADR-P0F1-001 should be re-examined: Python 3.14 provides stdlib
  uuid.uuid7(), which may remove the uuid6 dependency entirely. That is a separate
  decision and is NOT made here.

## Explicitly not decided
This ADR does not accept itself, does not mark ADR-002 superseded, does not accept
ADR-P0F1-001, and does not create platform/ids.py.

## Acceptance condition
Owner accepts or rejects. Until accepted, the widened range in backend/pyproject.toml
is a DECLARED DEVIATION in the P1.1 handoff, alongside ADR-016.
