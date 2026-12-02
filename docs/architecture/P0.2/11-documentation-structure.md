# D11. Documentation Structure and Maintenance

## Authoritative locations (no duplication)
    docs/
    ├── adr/                    living register: index + ADR-016 onward
    │   └── README.md           index; links founding ADR-001..015 in P0.1/adr
    ├── architecture/
    │   ├── P0.1/               architecture authority (frozen; changes via new ADR)
    │   └── P0.2/               repository authority (this set)
    ├── project/
    │   ├── STATUS.md           current state - SINGLE source of truth
    │   ├── OPEN-ISSUES.md      references P0.1 R-xx by ID; never copies content
    │   └── HANDOFF.md          latest rolling handoff
    └── guides/
        ├── getting-started.md
        ├── development-termux.md
        ├── testing.md
        ├── deployment.md
        ├── backup-recovery.md
        └── security.md

Module charters live at backend/src/pyrb/modules/<m>/README.md (next to code).
Root README.md (orientation+links), CHANGELOG.md (user-visible changes).
API docs: generated OpenAPI (contracts/openapi.json + FastAPI /docs), never hand-written.
DB docs: derived from models/migrations + module README ownership, no parallel schema doc.

## Single-source rules
Architecture decisions -> ADRs only (specs reference IDs, never restate rationale). Current state ->
STATUS.md only. Open issues -> P0.1 R-xx IDs canonical; OPEN-ISSUES adds status by ref. Module charter
-> module README. No document copies another; link instead.

## Maintenance matrix (same PR as the change)
| Change | Must update |
|---|---|
| Architecture decision | new ADR in docs/adr + STATUS |
| Module facade signature | module README + openapi.json + generated client |
| New module | D6 matrix amendment + module README + linter contracts |
| Policy value validated | OPEN-ISSUES status + seed/config docs + CHANGELOG |
| Migration | migration docstring + testing guide if new category |
| Phase completion | STATUS + CHANGELOG + HANDOFF |
| Error code added | module README error table |

Unresolved assumptions recorded as [O] with R-xx IDs; never silently promoted. Validated value moves
from OPEN-ISSUES to config/seed with dated note + source (interview/memo reference).
