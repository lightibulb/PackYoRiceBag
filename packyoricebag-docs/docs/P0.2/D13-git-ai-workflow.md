# D13 — Git and AI-Agent Workflow

## Branch model

- `main` is the deployable branch. It is always in a state that could be
  tagged and released.
- Work happens on short-lived branches merged into `main` via PR (see
  below).
- Release tags: `vMAJOR.MINOR.PATCH` (semver) on `main`.
- No long-lived `develop` branch. No release branches at v1.

## Branch naming

- `feat/<short-slug>` — new feature.
- `fix/<short-slug>` — bug fix.
- `refactor/<short-slug>` — internal change, no behaviour change.
- `chore/<short-slug>` — tooling, docs, dependencies.
- `test/<short-slug>` — test-only change.
- `docs/<short-slug>` — documentation only.

Slugs are kebab-case, at most 5 words.

## Commit messages

Conventional Commits:

~~~text
<type>(<scope>): <subject>

<body, optional>

<footer, optional>
~~~

`type` ∈ `feat`, `fix`, `refactor`, `chore`, `test`, `docs`, `perf`,
`ci`, `build`.
`scope` is the module directory name (`inventory`, `finance`,
`weighbridge-qc`), or `repo` for cross-cutting.

Examples:

- `feat(inventory): reserve stock atomically with row lock`
- `fix(finance): reject posting into a closed period`
- `docs(P0.2): freeze repository standards`

Subject is imperative, ≤ 72 characters, no trailing period.

## Pull requests

Even a solo developer opens a PR for each change. The PR serves four
purposes:

1. CI runs.
2. Diff review by the developer (self-review is real review).
3. Permanent record of why the change was made.
4. Trigger for the AI-agent implementation report.

PR description contains:

- **What** — the change in one paragraph.
- **Why** — the reason (link to ADR, issue, or user need).
- **How verified** — list of tests run with their results.
- **Risks** — what could break; what to watch after deploy.
- **Scope** — modules touched.

A PR touching more than two bounded contexts is split unless the change
is genuinely cross-cutting.

## Merge policy

- Squash-merge into `main`, keeping the PR title as the commit subject.
- No force-push to `main`, ever.
- Rebase or merge `main` into the feature branch as needed before merge.

## Migrations

- Migrations are added under `db/migrations/` in their own commit on the
  feature branch, before the code that depends on them.
- Migration filenames are timestamped plus a short slug
  (`20250130_1200_add_stock_reservation_table.sql`).
- Once merged to `main`, a migration is **never** edited. Correction is
  a new migration.
- A migration that fails to apply on a fresh database is a blocker.
- Migrations are applied by a one-shot container before the app starts
  (P0.1 D13).

## Rollback expectations

- Rolling back code is `git revert <sha>` and a new deploy.
- Rolling back schema is **not** supported. A migration that must be
  undone is corrected with a new forward migration.
- Rolling back a data-affecting change is expressed as a new operation
  (reversal document, correcting entry), not by database time travel.

## Tags and releases

- Tag `vX.Y.Z` on `main`.
- Release notes in `docs/CHANGELOG.md`.
- Deploy to staging automatically on merge to `main`. Deploy to prod is
  a manual workflow dispatch.

## AI coding-agent contract

Every coding agent that touches this repository must follow these rules.

### Before starting

1. Read `docs/PROJECT_STATUS.md`, `docs/NEXT_TASK.md`, and
   `docs/OPEN_ISSUES.md`.
2. Read the module doc for every module the task will touch
   (`docs/modules/<module>.md`).
3. Read `docs/P0.1/D16-implementation-constraints.md` and
   `docs/P0.2/D8-naming-coding-standards.md` in full.
4. Read any ADR referenced by the task.
5. Inspect the actual repository state — do not assume file contents.

### During work

- Do not redesign approved architecture without opening a draft ADR
  change and getting it accepted first.
- Do not modify files outside the modules declared in the task unless a
  build/config change is required; if so, note it.
- Do not duplicate existing functionality. Search for the functionality
  before writing it.
- Do not silently change a public interface (any export in a
  `index.ts`, or any `packages/contracts` schema). Interface changes
  require a note in the PR description.
- Do not invent business rules. If a rule is not covered by P0.1 or a
  module doc, stop and report the gap.
- Do not bypass module boundaries (see D6).
- Do not weaken or delete tests to make implementation pass. If a test
  is wrong, report it; do not change it silently.
- Do not remove validation to hide a failure.
- Do not touch financial or inventory logic without adding or updating
  tests that prove the invariants still hold.
- Do not add dependencies without a specific need and a note in the PR.
- Do not run destructive commands (`git reset --hard`, `rm -rf`,
  `DROP TABLE`) against any environment other than a local dev database.

### Reporting (mandatory format)

The agent ends every work session with an **Implementation Report**:

~~~text
## Implementation Report

**Task:** <short description>
**Status:** COMPLETE | PARTIAL | BLOCKED
**Branch:** <branch-name>

### Files changed
- path/to/file.ext — <one-line reason>
- ...

### Files added
- path/to/new.ext — <one-line reason>

### Files deleted
- path/to/removed.ext — <one-line reason>

### Tests executed
- command: <exact command>
  result: PASS | FAIL | NOT RUN
  notes: <optional>

(repeat per command)

### Tests that failed
- test name — why it failed — what was attempted

### Assumptions made
- <assumption> — basis — risk if wrong

### Open questions
- <question> — why it matters — suggested resolution

### Unresolved work
- <item> — why not done — suggested next step

### Contract changes (if any)
- <interface / schema changed> — old signature — new signature —
  migration path for callers
~~~

A report claiming tests passed must show the exact command and result.
If a command was not run, the report says NOT RUN, not PASS.

### Handoff (mandatory when ending mid-task)

If the task is not complete, the agent additionally writes a **Handoff
Report** to `docs/NEXT_TASK.md` (see D14):

~~~text
## Handoff — <timestamp>

**Task in progress:** <description>
**Branch:** <branch>
**Working:** what is done and committed.
**Not working:** what is unfinished and why.
**Blocker:** what is preventing progress.
**Commands to resume:** exact commands to reproduce current state.
**Next step:** the specific next action.
**Files touched so far:** list.
~~~

### When the agent must stop and ask

The agent stops and reports if any of these occur:

- The task requires a decision the architecture does not make.
- The task would require modifying a frozen document (P0.1, P0.2).
- The task conflicts with an ADR.
- A test failure reveals a real bug in code the agent did not write.
- The scope is significantly larger than described.
- A dependency would need to be added.
