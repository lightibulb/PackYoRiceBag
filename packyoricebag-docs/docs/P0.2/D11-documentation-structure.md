# D11 — Documentation Structure

## Layout

~~~text
docs/
├── P0.1/                           # frozen; not edited after sign-off
├── P0.2/                           # this phase
├── adr/
│   ├── ADR-001-...md
│   ├── ADR-002-...md
│   └── ...
├── modules/
│   ├── iam.md
│   ├── org-admin.md
│   ├── master-data.md
│   ├── procurement.md
│   ├── weighbridge-qc.md
│   ├── inventory.md
│   ├── production.md
│   ├── cost-accounting.md
│   ├── sales.md
│   ├── finance.md
│   ├── tax-compliance.md
│   ├── reporting.md
│   ├── documents.md
│   └── notifications.md
├── runbooks/
│   ├── restore.md
│   ├── migration.md
│   ├── period-close.md
│   ├── incident.md
│   ├── backup-verification.md
│   └── security-incident.md
├── PROJECT_STATUS.md               # D14
├── OPEN_ISSUES.md                  # D14
├── NEXT_TASK.md                    # D14
├── DECISIONS_INDEX.md              # D14
├── ARCHITECTURE.md                 # short; points to P0.1
├── CONTRIBUTING.md
├── API.md                          # generated OpenAPI pointer plus usage notes
└── CHANGELOG.md
~~~

## What goes in each document

### `ARCHITECTURE.md`

Short (≤ 150 lines) — the map. States the architecture style, module
list, tech stack, and links to P0.1 for detail. **Does not duplicate**
P0.1 content; instead references specific sections. Update only when the
map changes (a module added, a stack element changed).

### `docs/adr/ADR-NNN-<slug>.md`

Same format as P0.1 D14 ADRs. New ADRs are added here, never edited into
P0.1. ADRs are **immutable once Accepted**; superseding is done by a new
ADR that references the old one.

### `docs/modules/<module>.md`

One per bounded context. Short — one page. Contains:

- Responsibility (one paragraph).
- Public ports exposed (`index.ts` surface).
- Public events emitted (event_type strings).
- Events consumed.
- Critical invariants (bulleted; links to tests that prove each).
- Owning tables (list of table names with prefix).
- Known unresolved business decisions in this module.
- Links to ADRs that touch this module.

Update whenever the module's public surface or invariants change.

### `docs/runbooks/`

Operational procedures. Each runbook is a numbered step list. Preconditions
and postconditions included. Updated whenever the underlying infra
changes.

### `docs/PROJECT_STATUS.md`, `OPEN_ISSUES.md`, `NEXT_TASK.md`,
`DECISIONS_INDEX.md`

See D14.

### `docs/CHANGELOG.md`

User-facing changes. Format: Keep a Changelog. One entry per release
tag. Internal refactors do not get entries. Bug fixes do.

## Documentation rules

1. **Single source of truth per fact.** A decision lives in exactly one
   ADR. Module docs link to it; they do not restate it. A runbook step
   lives in exactly one runbook.

2. **No duplication of P0.1.** Module docs, ADRs, and ARCHITECTURE.md
   reference P0.1 sections by identifier (D5, ADR-007, etc.) rather than
   copy their content.

3. **Every module doc is checked on every PR that changes the module's
   `index.ts` surface.** A CI check verifies that the "Public ports"
   and "Public events" sections of the module doc match what `index.ts`
   exports and what `application/commands` emit. If a change is not
   reflected, CI fails.

4. **Doc dates and statuses.** Every doc has a header with
   `Status: Draft|Proposed|Accepted|Frozen` and `Last-Updated: YYYY-MM-DD`.
   Frozen docs (P0.1, P0.2) are not edited.

5. **AI-agent-visible docs.** `PROJECT_STATUS.md`, `NEXT_TASK.md`, and
   `OPEN_ISSUES.md` are read by every coding agent at the start of a
   session and updated at the end. See D13.

## What must never appear in docs

- Secrets.
- Credentials, tokens, or example passwords.
- Personal data of real users.
- Copies of ADRs from P0.1 restated as if original.
- Screenshots of the running system stored in git (store them in a
  separate asset store if needed).
