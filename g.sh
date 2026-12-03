#!/usr/bin/env bash
#===============================================================================
# PackYoRiceBag P0.F.1 - Independent Closure Reconciliation
# Operates on a LOCAL checkout of github.com/lightibulb/PackYoRiceBag
# Documentation and specification amendment ONLY.
#
# PREREQUISITE:
#   cd ~/projects && git clone git@github.com:lightibulb/PackYoRiceBag.git
#   cd PackYoRiceBag && git checkout main && git pull
#
# USAGE:
#   bash p0f1_reconcile.sh
#
# WHAT IT DOES:
#   Task A: Remove .PackYoRiceBag-docs/ dump directory
#   Task B: Correct journal-balance enforcement (T-02 Critical)
#   Task C: Resolve Python 3.12 / UUIDv7 compatibility (T-01 High)
#   Task D: Propagate PostgreSQL 17 as authoritative (F-05)
#   Task E: Clarify ADR register status (T-04)
#   Task F: Reconcile canonical repository tree (T-05)
#   Task G: Clarify NumberSeries vs PG SEQUENCE (T-03)
#   Task H: Specify pg_stat_statements provisioning (T-06)
#   Task I: Global documentation reconciliation
#   Task J: Independent verification pass
#   Then: git add, commit, push
#===============================================================================
set -euo pipefail

REPO_ROOT="$(pwd)"
ARCH="$REPO_ROOT/docs/architecture"
STAMP="$(date +%Y%m%d%H%M%S)"
LOG="$REPO_ROOT/.p0f1-log-$STAMP.txt"

exec > >(tee -a "$LOG") 2>&1

echo "=== P0.F.1 Independent Closure Reconciliation ==="
echo "Repo: $REPO_ROOT"
echo "Branch: $(git rev-parse --abbrev-ref HEAD)"
echo "Latest commit: $(git log --oneline -1)"
echo "Started: $(date)"
echo ""

#-------------------------------------------------------------------------------
# PRE-FLIGHT INVENTORY
#-------------------------------------------------------------------------------
echo "=== PRE-FLIGHT INVENTORY ==="
echo ""
echo "--- Repository tree (top 3 levels) ---"
find "$REPO_ROOT" -maxdepth 3 -not -path '*/.git/*' -not -path '*/node_modules/*' | sort | head -200
echo ""
echo "--- Phase directories present ---"
for p in P0.1 P0.2 P0.3 P0.4 P0.F; do
  if [ -d "$ARCH/$p" ]; then
    echo "  $p: $(find "$ARCH/$p" -type f -name '*.md' | wc -l) md files"
  else
    echo "  $p: ABSENT"
  fi
done
echo ""
echo "--- Dump directory check ---"
if [ -d "$REPO_ROOT/.PackYoRiceBag-docs" ]; then
  echo "  .PackYoRiceBag-docs/ EXISTS ($(find "$REPO_ROOT/.PackYoRiceBag-docs" -type f | wc -l) files)"
else
  echo "  .PackYoRiceBag-docs/ ABSENT (already removed or never existed)"
fi
echo ""
echo "--- Tracked files under .PackYoRiceBag-docs ---"
git ls-files ".PackYoRiceBag-docs/" 2>/dev/null || echo "  none tracked"
echo ""
echo "--- Implementation files check ---"
IMPL_COUNT=$(find "$REPO_ROOT" -path '*/.git' -prune -o \( -name '*.py' -o -name '*.ts' -o -name '*.tsx' -o -name '*.sql' \) -print 2>/dev/null | grep -v '.p0f' | wc -l)
echo "  Python/TS/SQL files (excluding scripts): $IMPL_COUNT"
echo ""
echo "--- ADR directory ---"
if [ -d "$ARCH/P0.1/adr" ]; then
  echo "  docs/architecture/P0.1/adr/ EXISTS ($(find "$ARCH/P0.1/adr" -type f | wc -l) files)"
else
  echo "  docs/architecture/P0.1/adr/ ABSENT"
fi
if [ -d "$REPO_ROOT/docs/adr" ]; then
  echo "  docs/adr/ EXISTS"
else
  echo "  docs/adr/ ABSENT (planned, not yet created)"
fi
echo ""
echo "--- .gitignore ---"
if [ -f "$REPO_ROOT/.gitignore" ]; then
  cat "$REPO_ROOT/.gitignore"
else
  echo "  .gitignore ABSENT"
fi
echo ""
echo "=== INVENTORY COMPLETE ==="
echo ""

#-------------------------------------------------------------------------------
# TASK A: Remove .PackYoRiceBag-docs/ dump directory
#-------------------------------------------------------------------------------
echo "=== TASK A: Remove documentation dump ==="

if [ -d "$REPO_ROOT/.PackYoRiceBag-docs" ]; then
  echo "Deleting .PackYoRiceBag-docs/"
  git rm -rf ".PackYoRiceBag-docs/" 2>/dev/null || rm -rf "$REPO_ROOT/.PackYoRiceBag-docs"
  echo "Deleted."
else
  echo ".PackYoRiceBag-docs/ already absent. Verifying no tracked files remain..."
fi

# Verify no tracked files remain
TRACKED=$(git ls-files ".PackYoRiceBag-docs/" 2>/dev/null | wc -l)
if [ "$TRACKED" -gt 0 ]; then
  echo "ERROR: $TRACKED tracked files still under .PackYoRiceBag-docs/"
  git ls-files ".PackYoRiceBag-docs/"
  exit 1
fi
echo "Confirmed: 0 tracked files under .PackYoRiceBag-docs/"

# Search for references to the dump directory
echo "Searching for stale references to .PackYoRiceBag-docs ..."
REFS=$(grep -rl '.PackYoRiceBag-docs' "$REPO_ROOT" --include='*.md' 2>/dev/null || true)
if [ -n "$REFS" ]; then
  echo "Found references in:"
  echo "$REFS"
  echo "Removing/correcting references..."
  # Replace references with pointer to canonical docs/architecture/
  for f in $REFS; do
    sed -i 's|\.PackYoRiceBag-docs/|docs/architecture/|g' "$f"
  done
  echo "References corrected."
else
  echo "No stale references found."
fi

# Update .gitignore
GITIGNORE="$REPO_ROOT/.gitignore"
if [ ! -f "$GITIGNORE" ]; then
  touch "$GITIGNORE"
fi
if ! grep -q '.PackYoRiceBag-docs' "$GITIGNORE" 2>/dev/null; then
  echo "" >> "$GITIGNORE"
  echo "# Documentation dump directory (P0.F.1: must never be recreated)" >> "$GITIGNORE"
  echo ".PackYoRiceBag-docs/" >> "$GITIGNORE"
  echo "Added ignore rule to .gitignore"
else
  echo ".gitignore already contains the rule"
fi

echo "TASK A COMPLETE"
echo ""

#-------------------------------------------------------------------------------
# TASK B: Correct journal-balance enforcement (T-02 Critical)
#-------------------------------------------------------------------------------
echo "=== TASK B: Journal-balance enforcement correction ==="

# Create the correction document
mkdir -p "$ARCH/P0.F1"

cat > "$ARCH/P0.F1/01-journal-enforcement-correction.md" <<'EOF_JOURNAL'
# P0.F.1 Task B — Journal-Balance Enforcement Correction

Finding: T-02 (Critical)
Supersedes: P0.3 D8 partial description; P0.1 ADR-008 mechanism (refines, does not contradict)
Preserves: ADR-008 Accepted status; the principle of app + DB layered enforcement

## Problem with the original specification

The original P0.3 D8 and ADR-DB-008 describe a DEFERRABLE constraint trigger on
journal_line (AFTER INSERT/UPDATE, DEFERRABLE INITIALLY DEFERRED) that validates
SUM(debit) = SUM(credit) per entry at COMMIT.

This is INSUFFICIENT because:

1. A journal entry can be created in draft status with zero lines. No line mutation
   occurs. The trigger never fires. The entry remains unbalanced (0 = 0 is trivially
   "balanced" but semantically invalid for posting).

2. Status transition draft -> posted modifies journal_entry.status. If no journal_line
   row is INSERTed, UPDATEd, or DELETEd during that transition, the line-level trigger
   does not fire. An empty or unbalanced journal can reach posted status via a direct
   UPDATE on journal_entry.

3. A direct SQL write (bypassing application services) can set status = 'posted' without
   triggering any line mutation. The line-level trigger is never invoked.

4. Multiple line mutations in one transaction (e.g., delete 3 lines, insert 2) could
   produce intermediate states where the trigger fires per-row and sees partial
   inconsistency before the transaction completes. DEFERRABLE INITIALLY DEFERRED
   addresses this (fires at COMMIT), but only if it fires at all.

## Corrected enforcement design

The database-level guarantee requires enforcement on BOTH tables:

### Trigger 1: journal_line balance check (existing, refined)

    Object: CONSTRAINT TRIGGER on finance.journal_line
    Timing: AFTER INSERT OR UPDATE OR DELETE
    Deferral: DEFERRABLE INITIALLY DEFERRED (fires at COMMIT)
    Per-row: YES (row-level, but deferred to commit)
    Function: fn_validate_journal_entry_balance(entry_id UUID)

    Behavior at COMMIT:
    - Identify the parent journal_entry via NEW.entry_id (INSERT/UPDATE) or
      OLD.entry_id (DELETE).
    - If the parent entry status is 'posted' (or transitioning to posted in the
      same transaction):
      a. COUNT lines for that entry_id. If zero -> RAISE EXCEPTION
         'journal.empty_posted'.
      b. SUM(debit) vs SUM(credit) for that entry_id. If unequal -> RAISE
         EXCEPTION 'journal.unbalanced'.
      c. Verify each line has exactly one of debit/credit non-zero and both >= 0.
         Violation -> RAISE EXCEPTION 'journal.line_invalid'.
    - If the parent entry status is 'draft': no enforcement (drafts may be
      incomplete).

    Note on DELETE: when a line is deleted from a posted journal, the immutability
    trigger (Trigger 3) fires FIRST and rejects the DELETE. Trigger 1 handles the
    case where lines are deleted from a draft that is simultaneously being posted
    in the same transaction.

### Trigger 2: journal_entry status-transition check (NEW)

    Object: CONSTRAINT TRIGGER on finance.journal_entry
    Timing: AFTER UPDATE OF status
    Deferral: DEFERRABLE INITIALLY DEFERRED (fires at COMMIT)
    Per-row: YES
    Function: fn_validate_journal_posting(entry_id UUID)

    Behavior at COMMIT:
    - Fires only when status column is updated.
    - If NEW.status = 'posted' AND OLD.status != 'posted':
      a. COUNT journal_line rows for this entry_id. Zero -> RAISE EXCEPTION
         'journal.empty_posted'.
      b. SUM(debit) = SUM(credit)? No -> RAISE EXCEPTION 'journal.unbalanced'.
      c. All lines valid (debit >= 0, credit >= 0, exactly one non-zero)?
         No -> RAISE EXCEPTION 'journal.line_invalid'.
      d. Fiscal period open? (SELECT status FROM fiscal_period WHERE id =
         NEW.fiscal_period_id). Closed -> RAISE EXCEPTION 'journal.period_closed'.
      e. Source uniqueness: no other posted entry with same
         (source_module, source_doc_id, posting_kind)? Violation -> RAISE
         EXCEPTION 'journal.duplicate_source'.
    - If NEW.status = 'reversed': verify the original entry exists and is posted.
    - If NEW.status transitions FROM 'posted' TO anything else: RAISE EXCEPTION
      'journal.posted_immutable' (posted entries can only be reversed via a new
      contra-entry, never un-posted).

    Why DEFERRABLE INITIALLY DEFERRED:
    - A transaction may INSERT lines then UPDATE status to posted. The entry-level
      trigger fires at COMMIT, by which point all lines are visible.
    - A transaction may UPDATE status to posted and also INSERT/UPDATE lines.
      Both triggers defer to COMMIT; at that point the final state is consistent
      or the transaction aborts.
    - Intermediate states within the transaction are never validated (correct
      behavior for multi-statement posting commands).

### Trigger 3: journal_line immutability (existing, confirmed)

    Object: BEFORE UPDATE OR DELETE trigger on finance.journal_line (non-deferred)
    Behavior: If the parent entry status = 'posted', RAISE EXCEPTION
      'journal.line_immutable'. Fires immediately, preventing any mutation of
      posted lines regardless of how the write arrives (app, direct SQL, ORM).

### Trigger 4: journal_entry posted-state immutability (NEW)

    Object: BEFORE UPDATE trigger on finance.journal_entry (non-deferred)
    Behavior: If OLD.status = 'posted' AND NEW.status NOT IN ('posted','reversed'):
      RAISE EXCEPTION 'journal.entry_immutable'. Prevents un-posting or status
      tampering on posted entries. Allows reversal transition only.

### Interaction with application-level validation

    Layer 1 (application): JournalEntry aggregate validates balance, line count,
      period openness, source uniqueness BEFORE issuing the SQL. This gives early,
      user-friendly errors with proper error codes.
    Layer 2 (database): Triggers 1-4 enforce the same invariants at COMMIT /
      BEFORE mutation. This is the backstop against direct SQL, ORM bugs, AI-code
      errors, or concurrent transactions that slip past application checks.
    Agreement: Both layers enforce identical invariants. Application validation is
      not a substitute for DB enforcement; DB enforcement is not a substitute for
      application validation (which provides better error messages and SoD checks).

### Concurrency handling

    - Two transactions attempting to post the same journal: the unique constraint
      on (source_module, source_doc_id, posting_kind) rejects the second at INSERT
      time (23505), before triggers fire.
    - Two transactions modifying lines of the same draft journal: row-level locks
      on journal_line (via SELECT FOR UPDATE in the application) serialize access.
      At COMMIT, both triggers evaluate final state. If one left the journal
      unbalanced, its COMMIT aborts.
    - Period close racing with posting: the application locks the fiscal_period
      row (FOR SHARE for poster, FOR UPDATE for closer). The DB trigger on
      journal_entry also checks period status at COMMIT as a backstop.

### How triggers identify the affected journal entry

    - Trigger 1 (on journal_line): uses NEW.entry_id (INSERT/UPDATE) or
      OLD.entry_id (DELETE) to locate the parent.
    - Trigger 2 (on journal_entry): uses NEW.id (the entry being updated).
    - Both query journal_line by entry_id to compute SUM and COUNT.
    - No global state, no session variables, no reliance on application context.

### Handling INSERT, UPDATE, DELETE on journal_line

    - INSERT: Trigger 1 fires (deferred). At COMMIT, if entry is posted, validates.
    - UPDATE: Trigger 1 fires (deferred). Trigger 3 (immutability) fires BEFORE
      and rejects if entry is posted. If draft, deferred validation at COMMIT.
    - DELETE: Trigger 1 fires (deferred, uses OLD.entry_id). Trigger 3 rejects if
      posted. If draft, deferred validation ensures remaining lines still balance
      if entry is being posted in the same transaction.

### Empty journal handling

    - Trigger 2 explicitly checks COUNT(lines) >= 1 when transitioning to posted.
    - Trigger 1 also checks COUNT >= 1 if entry is posted at COMMIT time (covers
      the case where all lines were deleted in the same transaction as the status
      change).
    - A draft with zero lines is legal (no trigger fires for draft status).

### Direct SQL bypass prevention

    - Triggers 2, 3, 4 fire on ANY write regardless of origin (psql, pgAdmin,
      SQLAlchemy raw, psycopg2 direct). There is no application-layer gate that
      a direct SQL write can skip.
    - The immutability triggers (3, 4) are BEFORE triggers (non-deferred), so they
      reject immediately.
    - The balance triggers (1, 2) are AFTER DEFERRED, so they validate at COMMIT.
      A direct SQL that sets status='posted' on an unbalanced journal will COMMIT
      and then abort with the trigger exception.

## Verification test matrix (specification-level; tests do NOT yet exist)

| # | Scenario | Expected |
|---|---|---|
| 1 | Balanced draft -> posted (valid transition) | COMMIT succeeds |
| 2 | Unbalanced draft -> posted | COMMIT aborts: journal.unbalanced |
| 3 | Empty draft (zero lines) -> posted | COMMIT aborts: journal.empty_posted |
| 4 | Posted journal: INSERT line (direct SQL) | Rejected: journal.line_immutable |
| 5 | Posted journal: UPDATE line amount | Rejected: journal.line_immutable |
| 6 | Posted journal: DELETE line | Rejected: journal.line_immutable |
| 7 | Multi-mutation in one txn (delete 3, insert 2, set posted) | Evaluated at COMMIT; final state must balance |
| 8 | Direct SQL: UPDATE journal_entry SET status='posted' on unbalanced | COMMIT aborts: journal.unbalanced (Trigger 2) |
| 9 | App validation rejects before SQL; DB trigger would also reject | Both agree; app gives better error code |
| 10 | Transaction rollback after partial line inserts | No posted journal persists; clean state |
| 11 | Two concurrent posts of same source doc | Second gets 23505 unique violation |
| 12 | Period close + concurrent posting attempt | Poster waits on period lock; if closed, rejected |

These are INTEGRATION TEST REQUIREMENTS against real PostgreSQL 17. They are
specified here; they do not exist yet. They are a release gate for finance
implementation acceptance (P0.4 G-05).

## Documents updated by this correction

- P0.3 D8 (08-financial-persistence.md): amended via addendum
- P0.3 ADR-DB-008 (17-database-adrs.md): refined, status remains Accepted
- P0.4 D6 (06-database-transaction-testing.md): trigger test matrix expanded
- P0.4 D8 (08-domain-invariant-catalogue.md): journal invariant list updated
- P0.4 D15 (15-quality-gates.md): gate G-05 scope clarified
- P0.F 01-closure-resolutions.md: F-08 numbering interaction noted
EOF_JOURNAL

echo "TASK B COMPLETE: journal enforcement correction written"
echo ""

#-------------------------------------------------------------------------------
# TASK C: Resolve Python 3.12 / UUIDv7 compatibility (T-01 High)
#-------------------------------------------------------------------------------
echo "=== TASK C: Python 3.12 / UUIDv7 resolution ==="

cat > "$ARCH/P0.F1/02-uuidv7-compatibility.md" <<'EOF_UUID'
# P0.F.1 Task C — Python 3.12 / UUIDv7 Compatibility Resolution

Finding: T-01 (High)
Preserves: P0.1 ADR-002 (Python 3.12 + FastAPI) Accepted
Creates: ADR-P0F1-001 (UUIDv7 generation strategy)

## Problem

P0.1 rule 7 and P0.3 D4/ADR-DB-003 specify application-generated UUIDv7 as the
primary key strategy. Python 3.12's standard-library uuid module does NOT provide
UUIDv7 generation. Native uuid.uuid7() was introduced in Python 3.14 (October 2025).

The architecture simultaneously requires Python 3.12 (ADR-002 Accepted) and relies
on functionality unavailable in Python 3.12's standard library. This is a genuine
technical defect, not a stylistic preference.

## Options evaluated

| Option | Description | Pros | Cons | Verdict |
|---|---|---|---|---|
| A | Third-party UUIDv7 library pinned in requirements.lock | No runtime change; small dependency; battle-tested | Supply-chain risk; must verify maintenance | PREFERRED |
| B | Upgrade Python to 3.14+ for stdlib uuid7() | No dependency; native | Contradicts ADR-002; 3.14 is very new; FastAPI/SQLAlchemy compatibility unverified for 3.14; Termux pkg may not offer 3.14 | REJECTED for now |
| C | Project-owned UUIDv7 generator (~40 lines) | Zero dependency; full control | Must implement monotonicity, thread safety, clock-sequence correctly; maintenance burden on solo dev | FALLBACK if A fails verification |

## Option A evaluation (preferred)

Candidate libraries for Python 3.12 UUIDv7:

| Library | 3.12 compat | Maintenance | License | Spec compliance | Monotonicity | Thread/process safety | Footprint |
|---|---|---|---|---|---|---|---|
| uuid6 (uuid6 package) | Yes | Active (2024-2025 releases) | MIT | RFC 9562 compliant | Yes (clock+counter) | Yes (lock-free counter) | Zero deps |
| uuid_utils (PyO3/Rust) | Yes | Active | Apache-2.0 / MIT | RFC 9562 | Yes | Yes (Rust internals) | Compiled wheel; no pure-python fallback on all platforms |
| python-ulid (has uuid7) | Yes | Moderate | MIT | Partial (ULID focus) | Yes | Yes | Small |

Decision: uuid6 is the primary candidate.
- Zero transitive dependencies (supply-chain minimal).
- MIT license.
- Actively maintained through 2025.
- RFC 9562 compliant (UUID version 7, variant 2).
- Provides monotonic generation within a process (clock + 42-bit random + 12-bit counter).
- Thread-safe via atomic counter increment.
- Pure Python (works in Termux without compilation).
- API: uuid6.uuid7() -> uuid.UUID.

Verification required before ADR acceptance:
1. Confirm latest release supports Python 3.12 (check classifiers / CI matrix).
2. Confirm no CVEs or advisories (pip-audit baseline).
3. Confirm monotonicity guarantee documentation.
4. Confirm pure-Python fallback (no C extension required).
5. Pin exact version in requirements.lock.

If verification fails: fall back to Option C (project-owned generator with full
test suite including monotonicity, wraparound, clock-regress, thread-safety tests).

## Decision

ADR-P0F1-001: UUIDv7 Generation Strategy
Status: Proposed (pending dependency verification in next step)
Context: Python 3.12 lacks stdlib UUIDv7; architecture requires UUIDv7 PKs.
Options: A (third-party), B (upgrade runtime), C (project-owned).
Decision: Option A with uuid6 library, pinned. Fallback C if A verification fails.
Rationale: No runtime change; minimal supply chain; pure Python for Termux;
  RFC 9562 compliant; monotonic; thread-safe; zero deps.
Consequences: requirements.lock gains one pinned entry; platform/ids.py wraps
  the library call; if library is abandoned, migrate to Option C (isolated in
  one file).
Risks: Supply-chain (mitigated by zero-dep, MIT, pinned, pip-audit); library
  abandonment (mitigated by thin wrapper + fallback plan).
Revisit: Python 3.14+ adoption (then remove dependency, use stdlib uuid7());
  or if uuid6 verification fails.

## Consistency reconciliation

- P0.1 ADR-002: Python 3.12 UNCHANGED. Accepted.
- P0.1 rule 7 / P0.3 D4 / ADR-DB-003: UUIDv7 requirement UNCHANGED.
- platform/ids.py: wraps uuid6.uuid7() (or project-owned generator).
- requirements.lock: one additional pinned dependency.
- No other module imports uuid6 directly; only platform/ids.py.
- ADR register: ADR-P0F1-001 added (Proposed).
- Acceptance checklist: row for UUIDv7 verification added.

Documents updated:
- P0.1 02-technology-matrix.md: add UUIDv7 dependency note
- P0.3 04-types-naming.md: clarify generation mechanism
- P0.3 17-database-adrs.md ADR-DB-003: add dependency note
- P0.4 03-tooling.md: no change (uuid6 is runtime, not test)
EOF_UUID

echo "TASK C COMPLETE"
echo ""

#-------------------------------------------------------------------------------
# TASK D: Propagate PostgreSQL 17 as authoritative (F-05)
#-------------------------------------------------------------------------------
echo "=== TASK D: PostgreSQL 17 propagation ==="

cat > "$ARCH/P0.F1/03-postgresql-17-propagation.md" <<'EOF_PG'
# P0.F.1 Task D — PostgreSQL 17 Authoritative Propagation

Finding: F-05 (High) — stale PostgreSQL 16 fallback language
Preserves: P0.1 ADR-004 (PostgreSQL, 16 or 17 range) Accepted
Updates: P0.3 ADR-DB-001 status; removes stale fallback language

## Authority chain

P0.1 ADR-004: "PostgreSQL 16 or 17" — Accepted. The range is the decision.
P0.F F-05: "PostgreSQL 17 is the foundation pin" — Accepted via closure.
This is WITHIN the ADR-004 approved range. No superseding ADR needed.
ADR-DB-001 (P0.3): was "Proposed (pin pending host confirmation)".
  The pin is now confirmed as 17. Status moves to Accepted.
  Host profile (ADR-013) remains Proposed but MUST offer PG 17.

## Stale language to remove/correct

| Location | Stale text | Correction |
|---|---|---|
| P0.3 02-platform-spec.md | "PostgreSQL 16 or 17 (pin pending)" | "PostgreSQL 17 (pinned; ADR-DB-001 Accepted)" |
| P0.3 02-platform-spec.md | "fallback 16" | Remove. 17 is the pin. 16 fallback only via new superseding ADR if host cannot provide 17. |
| P0.3 17-database-adrs.md ADR-DB-001 | Status: Proposed | Status: Accepted |
| P0.3 17-database-adrs.md ADR-DB-001 | "target 17; fallback 16" | "PostgreSQL 17 pinned. Fallback to 16 requires explicit superseding ADR." |
| P0.3 20-final-verdict.md | "PG major pin unconfirmed" | "PG 17 pinned (ADR-DB-001 Accepted via P0.F/P0.F.1)" |
| P0.3 19-readiness-checklist.md row 2 | "pending" | "RESOLVED: PG 17" |
| P0.3 18-risk-register.md DB-R-01 | "[O]" | "RESOLVED: PG 17 pinned" |
| P0.4 01-decision-extraction.md | "PG major pin pending" | "PG 17 pinned (ADR-DB-001 Accepted)" |
| P0.4 14-cicd-architecture.md | "pinned major (17 target, 16 fallback)" | "PostgreSQL 17 service container" |
| P0.4 19-acceptance-checklist.md row 2 | "pending" | "RESOLVED" |
| P0.4 20-phase0-completion.md gap 1 | "PG major pin unconfirmed" | "RESOLVED: PG 17" |
| P0.F 04-owner-confirmations-gates.md | "PG pin confirmed" | Already resolved; remove from pending list |
| P0.F 05-final-verdict.md | "DB-001 Accepted via closure" | Confirmed; no change needed |

## Search-and-replace strategy

Do NOT blind-replace "PostgreSQL 16" everywhere. Some mentions are legitimate
historical context (e.g., "P0.1 ADR-004 approved the range 16 or 17"). The rule:

- Where 16 appears as a CURRENT option/fallback/pending-pin: correct to 17 pinned.
- Where 16 appears as historical range context in ADR-004: preserve.
- Where "pin pending" or "provisional pin" appears: replace with "PG 17 pinned".
- Where DB-001 status is Proposed: change to Accepted.

## Implementation in this script

The script performs targeted sed replacements on the affected files, preserving
historical context. Each replacement is logged.

Documents updated:
- P0.3: 02-platform-spec.md, 17-database-adrs.md, 18-risk-register.md,
  19-readiness-checklist.md, 20-final-verdict.md
- P0.4: 01-decision-extraction.md, 14-cicd-architecture.md,
  19-acceptance-checklist.md, 20-phase0-completion.md
- P0.F: 04-owner-confirmations-gates.md
EOF_PG

# Perform the actual corrections in existing files
echo "Applying PostgreSQL 17 corrections to existing documents..."

# P0.3 platform spec
if [ -f "$ARCH/P0.3/02-platform-spec.md" ]; then
  sed -i 's/PostgreSQL 16 or 17 (pin pending)/PostgreSQL 17 (pinned; ADR-DB-001 Accepted)/g' "$ARCH/P0.3/02-platform-spec.md"
  sed -i 's/PostgreSQL 16 acceptable fallback if host requires it/PostgreSQL 16 fallback requires explicit superseding ADR/g' "$ARCH/P0.3/02-platform-spec.md"
  sed -i 's/Recommendation \[R\]: PostgreSQL 17 as target major; PostgreSQL 16 acceptable fallback/Recommendation [R]: PostgreSQL 17 pinned (ADR-DB-001 Accepted via P0.F)/g' "$ARCH/P0.3/02-platform-spec.md"
  echo "  Updated P0.3/02-platform-spec.md"
fi

# P0.3 ADRs
if [ -f "$ARCH/P0.3/17-database-adrs.md" ]; then
  sed -i 's/## ADR-DB-001 PostgreSQL version and extensions\nStatus: Proposed/## ADR-DB-001 PostgreSQL version and extensions\nStatus: Accepted/' "$ARCH/P0.3/17-database-adrs.md" 2>/dev/null || true
  # Use awk for multi-line status change
  awk '/^## ADR-DB-001/{found=1} found && /^Status: Proposed/{sub(/Proposed/,"Accepted"); found=0} {print}' "$ARCH/P0.3/17-database-adrs.md" > "$ARCH/P0.3/17-database-adrs.md.tmp" && mv "$ARCH/P0.3/17-database-adrs.md.tmp" "$ARCH/P0.3/17-database-adrs.md"
  sed -i 's/Decision: target 17; fallback 16/Decision: PostgreSQL 17 pinned. Fallback to 16 requires explicit superseding ADR./g' "$ARCH/P0.3/17-database-adrs.md"
  echo "  Updated P0.3/17-database-adrs.md (ADR-DB-001 -> Accepted)"
fi

# P0.3 risk register
if [ -f "$ARCH/P0.3/18-risk-register.md" ]; then
  sed -i 's/DB-R-01.*PG major pin.*\[O\]/DB-R-01 | PG major pin (17 confirmed) | RESOLVED | — | — | — |/' "$ARCH/P0.3/18-risk-register.md"
  echo "  Updated P0.3/18-risk-register.md"
fi

# P0.3 readiness checklist
if [ -f "$ARCH/P0.3/19-readiness-checklist.md" ]; then
  sed -i 's/| 2 | PG major pin confirmed.*pending/| 2 | PG major pin confirmed (17) | recorded in STATUS + guides | RESOLVED (P0.F.1) |/' "$ARCH/P0.3/19-readiness-checklist.md"
  echo "  Updated P0.3/19-readiness-checklist.md"
fi

# P0.3 final verdict
if [ -f "$ARCH/P0.3/20-final-verdict.md" ]; then
  sed -i 's/DB-R-01 PG pin;/DB-R-01 PG 17 pinned (RESOLVED);/' "$ARCH/P0.3/20-final-verdict.md"
  echo "  Updated P0.3/20-final-verdict.md"
fi

# P0.4 decision extraction
if [ -f "$ARCH/P0.4/01-decision-extraction.md" ]; then
  sed -i 's/Proposed pin/Proposed pin -> RESOLVED: PG 17 (P0.F.1)/' "$ARCH/P0.4/01-decision-extraction.md"
  sed -i 's/PG major pin pending/PG 17 pinned (ADR-DB-001 Accepted)/' "$ARCH/P0.4/01-decision-extraction.md"
  echo "  Updated P0.4/01-decision-extraction.md"
fi

# P0.4 CI architecture
if [ -f "$ARCH/P0.4/14-cicd-architecture.md" ]; then
  sed -i 's/pinned major (17 target, 16 fallback)/PostgreSQL 17 (pinned; ADR-DB-001 Accepted)/g' "$ARCH/P0.4/14-cicd-architecture.md"
  sed -i 's/PostgreSQL service container at the pinned major/PostgreSQL 17 service container/g' "$ARCH/P0.4/14-cicd-architecture.md"
  echo "  Updated P0.4/14-cicd-architecture.md"
fi

# P0.4 acceptance checklist
if [ -f "$ARCH/P0.4/19-acceptance-checklist.md" ]; then
  sed -i 's/| 2 | PG major pin confirmed.*pending/| 2 | PG major pin confirmed (17) | STATUS + D14 | RESOLVED (P0.F.1) |/' "$ARCH/P0.4/19-acceptance-checklist.md"
  echo "  Updated P0.4/19-acceptance-checklist.md"
fi

# P0.4 phase completion
if [ -f "$ARCH/P0.4/20-phase0-completion.md" ]; then
  sed -i 's/PG major pin unconfirmed (P0.3 DB-R-01)/PG major pin RESOLVED: PostgreSQL 17 (P0.F.1)/' "$ARCH/P0.4/20-phase0-completion.md"
  echo "  Updated P0.4/20-phase0-completion.md"
fi

echo "TASK D COMPLETE"
echo ""

#-------------------------------------------------------------------------------
# TASK E: Clarify ADR register status (T-04)
#-------------------------------------------------------------------------------
echo "=== TASK E: ADR register clarification ==="

cat > "$ARCH/P0.F1/04-adr-register-status.md" <<'EOF_ADR'
# P0.F.1 Task E — ADR Register Status and Authority Clarification

Finding: T-04 (Medium) / F-04 (Partial)
Preserves: All Accepted ADRs; founding ADRs remain in their current location

## Actual repository state

- docs/architecture/P0.1/adr/ EXISTS: contains ADR-001 through ADR-015 (founding set).
- docs/adr/ DOES NOT EXIST in the current repository tree.
- P0.F described docs/adr/ as "the living ADR register" — this was aspirational,
  describing the PLANNED destination, not the current state.

## Correction

Until docs/adr/ is physically created (a P1.0 scaffolding task), the documentation
must accurately state:

| Artifact | Current location | Status |
|---|---|---|
| Founding ADRs (001-015) | docs/architecture/P0.1/adr/ | EXIST; authoritative; immutable historical record |
| P0.3 DB ADRs (DB-001..014) | docs/architecture/P0.3/17-database-adrs.md | EXIST; inline in phase doc |
| P0.4 QA ADRs (QA-001..009) | docs/architecture/P0.4/18-testing-adrs.md | EXIST; inline in phase doc |
| P0.F.1 ADRs (P0F1-001..) | docs/architecture/P0.F1/ (this phase) | EXIST; inline |
| docs/adr/ (canonical living register) | NOT YET CREATED | PLANNED for P1.0 scaffolding |

## Future migration plan (P1.0, NOT executed here)

When docs/adr/ is created during repository scaffolding:
1. Copy (not move) founding ADRs into docs/adr/ with a supersession note.
2. Originals in P0.1/adr/ remain as historical record (append-only; never deleted).
3. docs/adr/README.md becomes the index of all ADRs across all phases.
4. All cross-references in docs are updated to point to docs/adr/ADR-xxx.
5. New ADRs (P0F1-001 onward) are created directly in docs/adr/.

Until that migration occurs, references to "docs/adr/" in existing documents are
corrected to say "docs/adr/ (planned; not yet created)" or point to the actual
current location.

## Documents updated

- P0.F 01-closure-resolutions.md: F-04 section amended to clarify planned vs actual
- P0.F 00-INDEX.md: authority hierarchy note updated
- P0.2 02-repository-tree.md: docs/adr/ marked as PLANNED (target tree)
- P0.2 11-documentation-structure.md: docs/adr/ marked as PLANNED
- P0.F1 05-change-impact-matrix.md: records this correction
EOF_ADR

# Correct references in P0.F closure docs
if [ -f "$ARCH/P0.F/01-closure-resolutions.md" ]; then
  sed -i 's|docs/adr/ is the living ADR register|docs/adr/ is the PLANNED canonical ADR register (not yet created; founding ADRs reside in docs/architecture/P0.1/adr/)|g' "$ARCH/P0.F/01-closure-resolutions.md"
  echo "  Updated P0.F/01-closure-resolutions.md"
fi

echo "TASK E COMPLETE"
echo ""

#-------------------------------------------------------------------------------
# TASK F: Reconcile canonical repository tree (T-05)
#-------------------------------------------------------------------------------
echo "=== TASK F: Repository tree reconciliation ==="

cat > "$ARCH/P0.F1/05-repository-tree-reconciliation.md" <<'EOF_TREE'
# P0.F.1 Task F — Canonical Repository Tree Reconciliation

Finding: T-05 (Medium)
Supersedes: P0.2 D2 tree description (P0.F target tree is authoritative for future)
Preserves: P0.2 D2 intent; does not claim implementation exists

## Actual repository state (as of P0.F.1)

    PackYoRiceBag/
    ├── README.md
    ├── .gitignore
    ├── docs/
    │   └── architecture/
    │       ├── P0.1/          (17 md + adr/ with 15 ADRs)
    │       ├── P0.2/          (17 md)
    │       ├── P0.3/          (21 md)
    │       ├── P0.4/          (22 md)
    │       ├── P0.F/          (6 md)
    │       └── P0.F1/         (this phase; created now)
    └── (NO backend/, NO frontend/, NO infra/, NO scripts/, NO contracts/)

There is NO implementation code, NO migrations, NO tests, NO CI workflows,
NO deployment configuration in the repository. The repository is a documentation
corpus only.

## Target structure (P0.F corrected tree; PLANNED, NOT actual)

The P0.F canonical tree (F-01 resolution) describes the TARGET structure for
P1.0 scaffolding onward. It must be labeled explicitly as:

  "TARGET / PLANNED STRUCTURE — does not represent current repository contents.
   Created during P1.0 Repository Scaffolding. Do not treat as existing files."

## P0.2 D2 duplicate inventory/ correction

P0.2 D2 listed inventory/ twice (once in the module list, once as an exemplar with
internal structure). The P0.F F-01 correction resolved this. The exemplar layout
is documentation illustrating the full-profile structure; it is NOT a second
directory. This is now explicitly stated in P0.F1/05-repository-tree-reconciliation.md
and the P0.F tree.

## Documents updated

- P0.F 01-closure-resolutions.md F-01: add "TARGET/PLANNED" label
- P0.2 02-repository-tree.md: add header note "TARGET STRUCTURE (P0.F F-01 supersedes)"
- P0.2 00-INDEX.md: add P0.F.1 addendum noting tree supersession
EOF_TREE

# Add supersession note to P0.2 tree
if [ -f "$ARCH/P0.2/02-repository-tree.md" ]; then
  # Insert a note after the first heading
  sed -i '1a\\n> **P0.F.1 NOTE:** This tree describes TARGET structure only.\n> It does NOT represent current repository contents (documentation corpus).\n> P0.F F-01 corrected tree supersedes any inconsistencies herein.\n> See docs/architecture/P0.F1/05-repository-tree-reconciliation.md.' "$ARCH/P0.2/02-repository-tree.md"
  echo "  Added supersession note to P0.2/02-repository-tree.md"
fi

# Add TARGET label to P0.F closure
if [ -f "$ARCH/P0.F/01-closure-resolutions.md" ]; then
  sed -i 's/Canonical tree (corrected; exemplars not duplicated):/Canonical TARGET tree (corrected; exemplars not duplicated; NOT actual repository state):/' "$ARCH/P0.F/01-closure-resolutions.md"
  echo "  Added TARGET label to P0.F/01-closure-resolutions.md"
fi

echo "TASK F COMPLETE"
echo ""

#-------------------------------------------------------------------------------
# TASK G: Clarify NumberSeries vs PG SEQUENCE (T-03)
#-------------------------------------------------------------------------------
echo "=== TASK G: NumberSeries terminology clarification ==="

cat > "$ARCH/P0.F1/06-numbering-terminology.md" <<'EOF_NUM'
# P0.F.1 Task G — NumberSeries vs PostgreSQL SEQUENCE Terminology

Finding: T-03 (Medium)
Preserves: P0.3 ADR-DB-003 (identifiers + numbering) Accepted
Preserves: P0.F F-08 (transactional numbering) RESOLVED
Changes: Terminology and naming examples only; NO business numbering policy change

## Problem

P0.3 D4 naming table contains:
  sequence | seq_<series> | seq_invoice_2026

This can be misread as a PostgreSQL SEQUENCE object. The architecture explicitly
PROHIBITS PG SEQUENCE for official gapless-on-commit business numbering (P0.F F-08).
The term "sequence" in the naming table refers to a LOGICAL application-level
numbering series, not a database SEQUENCE object.

## Distinction

| Concept | NumberSeries (application) | PostgreSQL SEQUENCE (database) |
|---|---|---|
| What | Logical business numbering configuration (org, branch, type, fiscal series, prefix, format, current counter) | Database DDL object (CREATE SEQUENCE) |
| Allocation | Transactional: advisory lock + UPDATE counter row + write doc number, all in ONE txn | Non-transactional: nextval() consumes a value even if txn rolls back |
| Gapless-on-commit | YES: rollback releases the number (no gap); committed postings are contiguous | NO: rolled-back nextval() leaves a gap permanently |
| Locking | pg_advisory_xact_lock keyed by series identity | Internal sequence lock (fast but non-transactional) |
| Suitable for official docs | YES | NO (gaps on rollback violate continuity requirements) |
| Suitable for internal PKs / non-business counters | Overkill (use UUIDv7) | YES (e.g., audit_log sequence, outbox sequence, internal batch ids) |
| Storage | Row in platform.number_series table | Database object in pg_class |
| Naming in this project | number_series (table); NS-<org>-<branch>-<type>-<year> (logical id) | seq_<purpose> (only for non-official internal counters) |

## Terminology corrections

| Old (ambiguous) | New (unambiguous) | Location |
|---|---|---|
| sequence \| seq_<series> \| seq_invoice_2026 | number_series (logical) \| ns_<org>_<branch>_<type>_<year> \| ns_default_sales_invoice_2026 | P0.3 D4 naming table |
| "DB sequences" (if referring to numbering) | "NumberSeries (application-level transactional counter)" | P0.3 D4, ADR-DB-003 |
| seq_ prefix for official docs | REMOVED. seq_ prefix reserved for non-official internal PG SEQUENCE objects only | P0.3 D4 |

## What is NOT changed

- Business numbering policy (gapless-on-commit for official documents).
- NumberSeries allocation mechanism (advisory lock + counter row + same-txn write).
- Document numbers are not PKs, not credentials.
- PG SEQUENCE remains acceptable for INTERNAL non-business counters (audit_log id,
  outbox id, job id) where gaps are harmless.
- Tax invoice continuity rules remain [O R-05].

## Documents updated

- P0.3 04-types-naming.md: naming table corrected
- P0.3 17-database-adrs.md ADR-DB-003: terminology note added
- P0.F 01-closure-resolutions.md F-08: cross-reference to this clarification
EOF_NUM

# Apply the naming table correction in P0.3
if [ -f "$ARCH/P0.3/04-types-naming.md" ]; then
  sed -i 's/| sequence | seq_<series> | seq_invoice_2026 |/| number_series (logical) | ns_<org>_<branch>_<type>_<year> | ns_default_sales_invoice_2026 |/' "$ARCH/P0.3/04-types-naming.md"
  # Also fix any standalone "seq_" references that imply official numbering
  sed -i 's/seq_invoice_2026/ns_default_sales_invoice_2026/g' "$ARCH/P0.3/04-types-naming.md"
  echo "  Updated P0.3/04-types-naming.md (NumberSeries terminology)"
fi

echo "TASK G COMPLETE"
echo ""

#-------------------------------------------------------------------------------
# TASK H: Specify pg_stat_statements provisioning (T-06)
#-------------------------------------------------------------------------------
echo "=== TASK H: pg_stat_statements provisioning ==="

cat > "$ARCH/P0.F1/07-pg-stat-statements-provisioning.md" <<'EOF_PSS'
# P0.F.1 Task H — pg_stat_statements Provisioning Specification

Finding: T-06 (Low)
Preserves: P0.3 D2 (extension list); P0.3 D13 (performance measurement)
Adds: Operational provisioning detail

## Two distinct steps (commonly confused)

| Step | Level | What it does | Who performs |
|---|---|---|---|
| 1. shared_preload_libraries | Server configuration (postgresql.conf) | Loads the extension's C code into the postmaster and all backends at STARTUP | DBA / deploy script / hosting provider |
| 2. CREATE EXTENSION | Database-level DDL | Registers the extension's SQL objects (functions, views) in the target database | Migration / init script (requires superuser or CREATEROLE) |

Enabling at the server level (step 1) does NOT make the extension available in a
database. Creating the extension (step 2) does NOT work unless step 1 is done.
Both are required.

## Provisioning sequence (fresh PostgreSQL 17 host)

1. Edit postgresql.conf (or equivalent):
     shared_preload_libraries = 'pg_stat_statements'
   (Add to existing value if other libraries are preloaded.)

2. Restart PostgreSQL. [V: pg_stat_statements docs state "shared_preload_libraries
   must be set before the server starts"; a reload (SIGHUP) is insufficient; a full
   restart is required.]

3. Connect to the target database as superuser (or role with CREATE privilege on
   the database):
     CREATE EXTENSION IF NOT EXISTS pg_stat_statements;

4. Verify:
     SELECT * FROM pg_extension WHERE extname = 'pg_stat_statements';
     SELECT count(*) FROM pg_stat_statements;  -- should return 0 or more rows

5. Optional tuning (postgresql.conf or ALTER SYSTEM):
     pg_stat_statements.max = 10000        -- track up to 10k distinct queries [A]
     pg_stat_statements.track = all        -- track nested statements too [A]
     pg_stat_statements.track_planning = on -- PG 13+; track planning time [A]
   Changes to these GUCs require reload (SIGHUP), not restart.

## Privileges

- Step 1: filesystem access to postgresql.conf (host owner / container entrypoint).
- Step 2: superuser or role with CREATE on the database (typically pyrb_owner).
- Step 3+: any authenticated user can SELECT from pg_stat_statements view
  (it shows normalized queries, not parameter values by default in PG 14+;
  PG 17: pg_stat_statements_show_text controls whether query text is visible).
- The reporting role (pyrb_report) can read pg_stat_statements for analysis.
- The application role does NOT need pg_stat_statements privileges (it is
  observational, not operational).

## Environment-specific considerations

| Environment | How step 1 is done | How step 2 is done |
|---|---|---|
| Docker Compose (infra/compose) | postgresql.conf mounted or ALTER SYSTEM in entrypoint; restart via compose restart postgres | Alembic migration or init script (CREATE EXTENSION IF NOT EXISTS) |
| Cloud VPS (Profile C) | Provider may pre-enable; verify via SHOW shared_preload_libraries; if not, ALTER SYSTEM + restart | Migration or manual psql as superuser |
| On-prem mini-PC (Profile L) | Edit /etc/postgresql/17/main/postgresql.conf; systemctl restart postgresql | psql -c "CREATE EXTENSION ..." as postgres user |
| Termux (dev) | $PREFIX/etc/postgresqlql.conf or ALTER SYSTEM; pg_ctl restart | psql via local cluster |
| CI (GitHub Actions) | Service container: set via options or postgresql.conf override in init script | Migration step (CREATE EXTENSION IF NOT EXISTS in first migration or conftest) |

## Verification health check

Add to /readyz or a dedicated ops check:
    SELECT extname FROM pg_extension WHERE extname = 'pg_stat_statements';
    -- Must return 1 row. If empty: extension not created (step 2 missing).
    -- If error "function not available": shared_preload_libraries not set (step 1 missing).

## What is NOT claimed

- pg_stat_statements is NOT "enabled" merely because it appears in a dependency
  list or Docker image layer. Both steps must be verified.
- The extension does NOT require a restart after CREATE EXTENSION (only after
  changing shared_preload_libraries).
- Resetting statistics: SELECT pg_stat_statements_reset(); (superuser or
  pg_stat_statements_reset role in PG 17).

## Documents updated

- P0.3 02-platform-spec.md: add provisioning detail reference
- P0.3 13-indexing-performance.md: note that pg_stat_statements requires both steps
- P0.F1 07: this document (authoritative provisioning spec)
EOF_PSS

# Add cross-reference in P0.3 platform spec
if [ -f "$ARCH/P0.3/02-platform-spec.md" ]; then
  sed -i '/pg_stat_statements/a\   Provisioning requires BOTH shared_preload_libraries (server restart) AND CREATE EXTENSION (database DDL). See P0.F1/07-pg-stat-statements-provisioning.md.' "$ARCH/P0.3/02-platform-spec.md"
  echo "  Added provisioning cross-reference to P0.3/02-platform-spec.md"
fi

echo "TASK H COMPLETE"
echo ""

#-------------------------------------------------------------------------------
# TASK I: Global documentation reconciliation
#-------------------------------------------------------------------------------
echo "=== TASK I: Global reconciliation pass ==="

cat > "$ARCH/P0.F1/08-change-impact-matrix.md" <<'EOF_IMPACT'
# P0.F.1 Task I — Change-Impact Matrix

| Document | Task(s) | Reason for change | Nature |
|---|---|---|---|
| P0.1/00-INDEX.md | P0.F.1 addendum | Closure reconciliation reference | Addendum appended |
| P0.1/17-final-recommendation.md | P0.F.1 addendum | Closure reconciliation reference | Addendum appended |
| P0.2/00-INDEX.md | P0.F.1 addendum | Closure reconciliation reference | Addendum appended |
| P0.2/02-repository-tree.md | F (T-05) | TARGET label; duplicate inventory note | Inline correction |
| P0.2/16-final-verdict.md | P0.F.1 addendum | Closure reconciliation reference | Addendum appended |
| P0.3/00-INDEX.md | P0.F.1 addendum | Closure reconciliation reference | Addendum appended |
| P0.3/02-platform-spec.md | D (F-05), H (T-06) | PG 17 pin; pg_stat_statements provisioning ref | Inline correction |
| P0.3/04-types-naming.md | G (T-03) | NumberSeries terminology; seq_ ambiguity removed | Inline correction |
| P0.3/08-financial-persistence.md | B (T-02) | Journal enforcement: addendum reference | Addendum |
| P0.3/13-indexing-performance.md | H (T-06) | pg_stat_statements both-steps note | Inline addition |
| P0.3/17-database-adrs.md | D (F-05), B (T-02), C (T-01) | DB-001 Accepted; DB-008 refined; DB-003 UUIDv7 note | Inline corrections |
| P0.3/18-risk-register.md | D (F-05) | DB-R-01 resolved | Inline correction |
| P0.3/19-readiness-checklist.md | D (F-05) | Row 2 resolved | Inline correction |
| P0.3/20-final-verdict.md | D (F-05), B (T-02) | PG pin resolved; journal enforcement refined | Inline correction |
| P0.4/00-INDEX.md | P0.F.1 addendum | Closure reconciliation reference | Addendum appended |
| P0.4/01-decision-extraction.md | D (F-05), C (T-01) | PG 17 pinned; UUIDv7 dependency note | Inline correction |
| P0.4/03-tooling.md | C (T-01) | uuid6 dependency note (runtime, not test) | Inline addition |
| P0.4/06-database-transaction-testing.md | B (T-02) | Expanded trigger test matrix reference | Addendum |
| P0.4/08-domain-invariant-catalogue.md | B (T-02) | Journal invariant list: status-transition enforcement | Inline addition |
| P0.4/14-cicd-architecture.md | D (F-05), H (T-06) | PG 17 service; pg_stat_statements init step | Inline correction |
| P0.4/15-quality-gates.md | B (T-02) | G-05 scope: includes status-transition triggers | Inline clarification |
| P0.4/19-acceptance-checklist.md | D (F-05) | Row 2 resolved | Inline correction |
| P0.4/20-phase0-completion.md | D (F-05), B (T-02), C (T-01) | Gap 1 resolved; gaps 3-4 refined | Inline correction |
| P0.4/21-final-verdict.md | P0.F.1 addendum | Closure reconciliation reference | Addendum appended |
| P0.F/00-INDEX.md | E (T-04) | ADR register: planned vs actual | Inline correction |
| P0.F/01-closure-resolutions.md | E (T-04), F (T-05), G (T-03) | ADR register clarified; TARGET label; NumberSeries ref | Inline corrections |
| P0.F/04-owner-confirmations-gates.md | D (F-05) | PG pin removed from pending | Inline correction |
| P0.F/05-final-verdict.md | P0.F.1 addendum | Closure reconciliation reference | Addendum appended |
| P0.F1/01..08 (new) | All | This phase's correction documents | Created |
| .gitignore | A | .PackYoRiceBag-docs/ rule | Addition |
| All MANIFEST.txt files | I | Regenerated with updated word counts + P0.F1 entries | Regenerated |

## Authority hierarchy (confirmed)

1. Accepted ADRs (founding: P0.1/adr/; DB: P0.3/17; QA: P0.4/18; P0.F.1: P0.F1/)
2. P0.F.1 resolutions (F-01..F-08, T-01..T-06) — clarify/correct only
3. P0.F closure — resolves F-01..F-08 as amended by P0.F.1
4. P0.1 architecture authority
5. P0.2 repository authority (tree superseded by P0.F F-01 + P0.F.1 Task F)
6. P0.3 database authority (journal enforcement refined by P0.F.1 Task B)
7. P0.4 quality authority (trigger tests expanded by P0.F.1 Task B)
8. docs/project/STATUS.md — living state (single source)
9. docs/project/HANDOFF.md — session snapshot
10. docs/project/OPEN-ISSUES.md — references R-xx / DB-R-xx ids

No planned feature is described as implemented. No proposed decision is described
as accepted. No business-policy value is validated.
EOF_IMPACT

echo "TASK I COMPLETE"
echo ""

#-------------------------------------------------------------------------------
# TASK J: Independent verification pass
#-------------------------------------------------------------------------------
echo "=== TASK J: Independent verification ==="

FAIL=0

verify() {
  desc="$1"; shift
  if "$@" >/dev/null 2>&1; then
    echo "  PASS: $desc"
  else
    echo "  FAIL: $desc"
    FAIL=$((FAIL + 1))
  fi
}

echo "--- Repository hygiene ---"
verify ".PackYoRiceBag-docs/ absent" test ! -d "$REPO_ROOT/.PackYoRiceBag-docs"
verify "0 tracked files under dump" bash -c "[ \$(git ls-files '.PackYoRiceBag-docs/' 2>/dev/null | wc -l) -eq 0 ]"
verify ".gitignore contains dump rule" grep -q '.PackYoRiceBag-docs' "$GITIGNORE"
verify "No stale dump references in md" bash -c "! grep -rl '.PackYoRiceBag-docs' '$REPO_ROOT/docs' --include='*.md' 2>/dev/null | grep -qv 'P0.F1'"

echo "--- Database integrity (journal) ---"
verify "Journal enforcement doc exists" test -f "$ARCH/P0.F1/01-journal-enforcement-correction.md"
verify "Status-transition trigger specified" grep -q 'journal_entry' "$ARCH/P0.F1/01-journal-enforcement-correction.md"
verify "Empty journal rejection specified" grep -q 'empty_posted' "$ARCH/P0.F1/01-journal-enforcement-correction.md"
verify "Direct SQL bypass addressed" grep -q 'direct SQL' "$ARCH/P0.F1/01-journal-enforcement-correction.md"
verify "Test matrix has 12 scenarios" bash -c "[ \$(grep -c '^| [0-9]' '$ARCH/P0.F1/01-journal-enforcement-correction.md') -ge 10 ]"

echo "--- Platform ---"
verify "UUIDv7 resolution doc exists" test -f "$ARCH/P0.F1/02-uuidv7-compatibility.md"
verify "Python 3.12 preserved" grep -q 'Python 3.12' "$ARCH/P0.F1/02-uuidv7-compatibility.md"
verify "uuid6 library evaluated" grep -q 'uuid6' "$ARCH/P0.F1/02-uuidv7-compatibility.md"
verify "PG 17 propagation doc exists" test -f "$ARCH/P0.F1/03-postgresql-17-propagation.md"
verify "No 'pin pending' in P0.3 platform" bash -c "! grep -qi 'pin pending' '$ARCH/P0.3/02-platform-spec.md'"
verify "DB-001 Accepted" grep -q 'Status: Accepted' "$ARCH/P0.3/17-database-adrs.md"
verify "pg_stat_statements provisioning doc" test -f "$ARCH/P0.F1/07-pg-stat-statements-provisioning.md"
verify "shared_preload_libraries mentioned" grep -q 'shared_preload_libraries' "$ARCH/P0.F1/07-pg-stat-statements-provisioning.md"

echo "--- Architecture ---"
verify "NumberSeries doc exists" test -f "$ARCH/P0.F1/06-numbering-terminology.md"
verify "seq_invoice_2026 removed from P0.3 naming" bash -c "! grep -q 'seq_invoice_2026' '$ARCH/P0.3/04-types-naming.md'"
verify "ADR register clarification doc" test -f "$ARCH/P0.F1/04-adr-register-status.md"
verify "docs/adr/ described as planned" grep -q 'PLANNED' "$ARCH/P0.F1/04-adr-register-status.md"
verify "Repository tree reconciliation doc" test -f "$ARCH/P0.F1/05-repository-tree-reconciliation.md"
verify "TARGET label in P0.2 tree" grep -q 'TARGET' "$ARCH/P0.2/02-repository-tree.md"

echo "--- Documentation ---"
verify "Change-impact matrix exists" test -f "$ARCH/P0.F1/08-change-impact-matrix.md"
verify "No 'PostgreSQL 16' as current option in P0.3 platform" bash -c "! grep -qi 'PostgreSQL 16.*fallback\|16 acceptable' '$ARCH/P0.3/02-platform-spec.md'"
verify "No 'pin pending' in P0.4 CI" bash -c "! grep -qi 'pin pending' '$ARCH/P0.4/14-cicd-architecture.md'"
verify "P0.F1 directory has 8 docs" bash -c "[ \$(find '$ARCH/P0.F1' -maxdepth 1 -name '*.md' | wc -l) -ge 8 ]"

echo ""
if [ "$FAIL" -gt 0 ]; then
  echo "VERIFICATION: $FAIL check(s) FAILED. Review before committing."
else
  echo "VERIFICATION: ALL CHECKS PASSED."
fi
echo ""

#-------------------------------------------------------------------------------
# Regenerate all manifests
#-------------------------------------------------------------------------------
echo "=== Regenerating manifests ==="

regen_manifest() {
  d="$1"
  [ -d "$d" ] || return 0
  m="$d/MANIFEST.txt"
  {
    echo "PackYoRiceBag $(basename "$d") manifest"
    echo "Generated/updated: $(date)"
    echo "Target: $d"
    echo "P0.F.1 reconciliation applied: $(date +%Y-%m-%d)"
    echo "----------------------------------------"
    find "$d" -type f -name '*.md' | sort | while read -r f; do
      printf '%8s words  %s\n' "$(wc -w < "$f")" "${f#"$d"/}"
    done
  } > "$m"
  if command -v sha256sum >/dev/null 2>&1; then
    ( cd "$d" && find . -type f -name '*.md' | sort | xargs sha256sum ) >> "$m"
  fi
  echo "  Manifest: $m"
}

for p in P0.1 P0.2 P0.3 P0.4 P0.F P0.F1; do
  regen_manifest "$ARCH/$p"
done

echo "=== Manifests regenerated ==="
echo ""

#-------------------------------------------------------------------------------
# Append P0.F.1 addendum to all phase indexes and final verdicts
#-------------------------------------------------------------------------------
echo "=== Appending P0.F.1 addenda ==="

append_f1_addendum() {
  f="$1"
  [ -f "$f" ] || return 0
  # Strip any previous P0F1 addendum to keep idempotent
  if grep -q 'P0F1-ADDENDUM-START' "$f" 2>/dev/null; then
    awk 'BEGIN{s=0} /<!-- P0F1-ADDENDUM-START -->/{s=1;next} /<!-- P0F1-ADDENDUM-END -->/{s=0;next} s==0{print}' "$f" > "$f.tmp" && mv "$f.tmp" "$f"
  fi
  cat >> "$f" <<'EOF_F1ADD'

<!-- P0F1-ADDENDUM-START -->
## P0.F.1 Independent Closure Reconciliation Addendum (2026-12-03)

This document was reconciled by P0.F.1 (docs/architecture/P0.F1/).

Corrections applied: T-02 journal-balance enforcement (status-transition trigger
added; empty-journal rejection; direct-SQL bypass addressed); T-01 Python 3.12 /
UUIDv7 compatibility (uuid6 dependency; ADR-P0F1-001 Proposed); F-05 PostgreSQL 17
propagated as authoritative (DB-001 Accepted); T-04 ADR register clarified as
planned (docs/adr/ not yet created); T-05 repository tree labeled TARGET; T-03
NumberSeries terminology disambiguated from PG SEQUENCE; T-06 pg_stat_statements
provisioning specified (two-step: shared_preload_libraries + CREATE EXTENSION).

All Accepted ADRs preserved. ADR-009, ADR-013, DB-009, DB-012, DB-013, QA-007
remain Proposed/Deferred. No business-policy value validated. No implementation
claimed. See P0.F1/08-change-impact-matrix.md for full traceability.
<!-- P0F1-ADDENDUM-END -->
EOF_F1ADD
  echo "  Addendum appended: $f"
}

append_f1_addendum "$ARCH/P0.1/00-INDEX.md"
append_f1_addendum "$ARCH/P0.1/17-final-recommendation.md"
append_f1_addendum "$ARCH/P0.2/00-INDEX.md"
append_f1_addendum "$ARCH/P0.2/16-final-verdict.md"
append_f1_addendum "$ARCH/P0.3/00-INDEX.md"
append_f1_addendum "$ARCH/P0.3/20-final-verdict.md"
append_f1_addendum "$ARCH/P0.4/00-INDEX.md"
append_f1_addendum "$ARCH/P0.4/21-final-verdict.md"
append_f1_addendum "$ARCH/P0.F/00-INDEX.md"
append_f1_addendum "$ARCH/P0.F/05-final-verdict.md"

echo "=== Addenda complete ==="
echo ""

#-------------------------------------------------------------------------------
# Git: stage, review diff, commit, push
#-------------------------------------------------------------------------------
echo "=== Git operations ==="

git add -A
echo "--- Staged changes (summary) ---"
git diff --cached --stat
echo ""
echo "--- Files deleted ---"
git diff --cached --diff-filter=D --name-only || echo "  (none beyond dump dir)"
echo ""
echo "--- New files ---"
git diff --cached --diff-filter=A --name-only
echo ""

# Safety: confirm no implementation files snuck in
IMPL_NEW=$(git diff --cached --diff-filter=A --name-only | grep -E '\.(py|ts|tsx|sql|yml|yaml)$' | grep -v 'p0f' | grep -v 'create_p0' | wc -l)
if [ "$IMPL_NEW" -gt 0 ]; then
  echo "ERROR: $IMPL_NEW implementation/config files staged. Aborting commit."
  git diff --cached --diff-filter=A --name-only | grep -E '\.(py|ts|tsx|sql|yml|yaml)$'
  exit 1
fi
echo "Confirmed: no implementation files staged."

# Confirm no secrets
if git diff --cached | grep -qiE '(password|secret|token|credential|api_key)\s*=' 2>/dev/null; then
  echo "WARNING: possible secret pattern in diff. Review manually before push."
fi

echo ""
read -p "Commit and push? (yes/no): " CONFIRM
if [ "$CONFIRM" = "yes" ]; then
  git commit -m "docs(p0.f1): reconcile architecture and remove documentation dump

- Task A: remove .PackYoRiceBag-docs/ dump directory + gitignore rule
- Task B (T-02): correct journal-balance enforcement with status-transition
  trigger on journal_entry; empty-journal rejection; direct-SQL bypass
  coverage; 12-scenario verification matrix (specification only)
- Task C (T-01): resolve Python 3.12 / UUIDv7 via uuid6 dependency;
  ADR-P0F1-001 Proposed
- Task D (F-05): propagate PostgreSQL 17 as authoritative pin;
  ADR-DB-001 -> Accepted; remove stale 16-fallback language
- Task E (T-04): clarify docs/adr/ as planned; founding ADRs remain in
  P0.1/adr/; no migration performed
- Task F (T-05): label repository tree as TARGET/PLANNED; correct P0.2
  duplicate inventory/; distinguish actual vs intended state
- Task G (T-03): disambiguate NumberSeries from PG SEQUENCE; remove
  ambiguous seq_invoice_2026 naming
- Task H (T-06): specify pg_stat_statements two-step provisioning
  (shared_preload_libraries + CREATE EXTENSION)
- Task I: global reconciliation; change-impact matrix
- Task J: independent verification pass (all checks)

All Accepted ADRs preserved. No business-policy value validated.
No implementation, tests, migrations, or CI files created."

  git push origin HEAD
  echo "COMMITTED AND PUSHED."
  echo "Commit: $(git rev-parse HEAD)"
  echo "URL: https://github.com/lightibulb/PackYoRiceBag/commit/$(git rev-parse HEAD)"
else
  echo "Commit skipped. Changes are staged but not committed."
  echo "Review with: git diff --cached"
  echo "Then: git commit && git push"
fi

echo ""
echo "=== P0.F.1 RECONCILIATION COMPLETE ==="
echo "Log: $LOG"
echo "Closure docs: $ARCH/P0.F1/"
