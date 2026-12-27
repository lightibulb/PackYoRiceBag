# ADR Register (living)

Authority: Accepted ADRs are binding. Changing an Accepted ADR requires a new
superseding ADR.

Register status: PARTIAL (gate G-02). Founding ADRs are indexed here but not yet
copied from their historical location.

## Founding architecture ADRs (authoritative; historical location)

Location: `docs/architecture/P0.1/adr/` (ADR-001 .. ADR-015)

- Accepted: 001-008, 010-012, 014, 015
- Proposed: 009 (concurrency proof gate), 013 (host profile / site survey)

## Database ADRs (inline)

`docs/architecture/P0.3/17-database-adrs.md` (ADR-DB-001 .. ADR-DB-014)

- DB-001 Accepted: PostgreSQL 17 mandatory.
- Proposed: DB-009, DB-012, DB-013.

## Quality / CI ADRs (inline)

`docs/architecture/P0.4/18-testing-adrs.md` (ADR-QA-001 .. ADR-QA-009)

- Proposed: QA-007. Deferred: QA-009.

## ADRs issued in this register

| ID | Title | Status |
|---|---|---|
| ADR-016 | Platform observability and web kernel | Accepted (owner P1R-2 directive 2026-12-10) |
| ADR-017 | Supported Python runtime range | Accepted |
| ADR-018 | UUIDv7 generation without third-party dependency | Accepted |
| ADR-019 | IAM authorization scoping and permission identifiers | Accepted |
| ADR-020 | Platform-level account administration | Accepted (owner directive 2026-12-04) |
| ADR-021 | Membership revocation cascades to grants | Accepted (owner directive 2026-12-04) |
| ADR-022 | Fiscal calendar and period model | Accepted (owner directive 2026-12-09) |
| ADR-023 | Typed, scoped system configuration | Accepted (owner directive 2026-12-09) |
| ADR-024 | Platform authority lifecycle independence | Accepted (owner directive 2026-12-07) |
| ADR-025 | Branch-level authorization formally deferred | Accepted (owner directive 2026-12-07) |
| ADR-026 | Two-tier module facades and owner-only writes | Accepted (owner directive 2026-12-09) |
| ADR-027 | Platform administrator continuity and break-glass | Accepted (owner P1R-2 directive 2026-12-10) |
| ADR-028 | Inactive-organization operation policy | Accepted (owner P1R-2 directive 2026-12-10) |
| ADR-029 | Branch-level authorization implementation plan | Proposed (B1–B5 schema/config implemented; owner approval for business-module adoption pending) |

## Promotion plan (not performed)

P0.F1/04 specifies COPYING the founding ADRs into this directory with a
supersession note, leaving the originals in place. Outstanding (DOC-14).
