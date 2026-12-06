# Project Status

Current phase: P1.5 fiscal periods and system configuration — implementation complete,
acceptance blocked on CI evidence and ADR ratification.

Last completed phase: P1.2 security remediation (R1-R10 addressed; see
docs/project/P1.2-DECISIONS.md). P1.3 organizations/branches/warehouses and
P1.4 audit logging implemented. None of P1.3/P1.4/P1.5 has captured PostgreSQL 17
integration or concurrency execution evidence in the authoring session.

Current scope: P1.5 documentation reconciliation and P1 foundation assessment. No
business-module work. Do not begin P2.

Approved decisions: ADR-001..008, 010..012, 014, 015; DB-002..008, 010, 011, 014;
QA-001..006, 008; ADR-017; ADR-018; ADR-019 (refined by 020/021); ADR-020; ADR-021.

Proposed or deferred: ADR-009, ADR-013, ADR-016, ADR-P0F1-001, DB-009, DB-012, DB-013,
QA-007, QA-009; ADR-022 (fiscal model); ADR-023 (system configuration).

Open issues: see OPEN-ISSUES.md (R-xx, DB-R-xx, ENV-xx, DOC-xx, P11C-xx, P12R-xx,
P15-xx) and docs/project/P1.5-DECISIONS.md.

Known failures: none in the last observed fast-subset run. mypy reports four
argon2-absence errors locally; argon2-cffi is installed in CI, so these are
environment-only and deferred by owner instruction.

Verification status:
- VERIFIED BY OWNER EXECUTION: ruff format, ruff check, mypy (argon2-only), and the
  unit + architecture fast subset. Latest observed count before the final config fix
  was 106 passed / 1 failed; the architecture failure was fixed and the owner reports
  green afterwards. The exact post-fix count was not captured in this session.
- NOT VERIFIED HERE: fiscal integration (10) and concurrency (4); config integration
  (9); P1.4 audit db/concurrency suites; migrations 0011-0014 applying on PostgreSQL
  17; Python 3.12 leg of the CI matrix.

Next task: push and obtain a full green CI run on Python 3.12 AND 3.14 against
PostgreSQL 17, covering integration, db, concurrency, and the fresh migration chain.
Then ratify or amend ADR-022 and ADR-023, close the three untested config paths, and
resolve the org.locale default before any P2 work.

Environment: Termux, Python 3.14.10, ruff is a Termux binary, PostgreSQL absent locally.
Run mypy as `python -m mypy` from inside backend/ with NO path argument; passing a path
bypasses backend/pyproject.toml and produces spurious errors.
