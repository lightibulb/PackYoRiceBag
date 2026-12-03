# P0.F.2 PostgreSQL 17 Consistency Report

Policy: PostgreSQL 17 mandatory. 16 only via explicit superseding ADR.
ADR-DB-001: Accepted. Historical ADR-004 range mention preserved as history.

## Remaining occurrences (must be historical or superseding-ADR context)

/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/19-readiness-checklist.md:6:| 2 | PG major pin confirmed (17 target, 16 fallback) | recorded in STATUS + guides | pending |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/20-final-verdict.md:15:| DB-001 | PG version + extensions | Proposed (pin pending) |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/17-database-adrs.md:6:Status: Accepted (pin pending host confirmation).
/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/01-decision-extraction.md:7:| P0.1 ADR-004 | PostgreSQL 16 or 17 | Accepted | pin one major before P0.4; dev/CI/prod match |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.4/03-tooling.md:39:CI: PostgreSQL service container at the PINNED major (17 target, 16 fallback per P0.3 DB-001).
/storage/emulated/0/projects/pyrb/docs/architecture/P0.4/01-decision-extraction.md:7:| P0.1 ADR-004 / P0.3 DB-001 | PostgreSQL 17 target, 16 fallback; pin pending | RESOLVED: PG 17 (P0.F.1) | CI PG service MUST match pinned major exactly |
