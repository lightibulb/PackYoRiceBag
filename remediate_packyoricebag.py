#!/usr/bin/env python3
"""
PackYoRiceBag repository remediation + hygiene script.

Run from anywhere:
    python3 scripts/remediate_repo.py --repo /path/to/PackYoRiceBag
Preview only:
    python3 scripts/remediate_repo.py --repo . --dry-run
Apply guarded documentation repairs:
    python3 scripts/remediate_repo.py --repo . --apply

This script is deliberately fail-closed:
- It edits only known documentation files and only when expected source text exists.
- It never deletes arbitrary files, rewrites migrations, or invents database schema.
- It emits a blocker report for journal invariants that require schema-aware SQL and
  real PostgreSQL concurrency tests. A documentation edit is not proof of enforcement.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable


@dataclass
class Change:
    path: str
    description: str
    before_sha256: str
    after_sha256: str
    changed: bool


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def git_root(path: Path) -> Path:
    p = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
        capture_output=True, text=True
    )
    if p.returncode:
        raise RuntimeError(f"{path} is not inside a Git repository")
    return Path(p.stdout.strip()).resolve()


def read_text(root: Path, rel: str) -> str:
    p = root / rel
    if not p.is_file():
        raise FileNotFoundError(f"Required file missing: {rel}")
    return p.read_text(encoding="utf-8")


def replace_exact(text: str, old: str, new: str, label: str) -> tuple[str, bool]:
    count = text.count(old)
    if count == 0:
        if new in text:
            return text, False  # already repaired
        raise ValueError(f"Expected text not found for '{label}'. Refusing fuzzy edit.")
    if count != 1:
        raise ValueError(f"Expected one occurrence for '{label}', found {count}.")
    return text.replace(old, new, 1), True


def transform_file(root: Path, rel: str, transform: Callable[[str], tuple[str, list[str]]],
                   apply: bool, changes: list[Change]) -> None:
    original = read_text(root, rel)
    updated, descriptions = transform(original)
    if original != updated:
        changes.append(Change(rel, "; ".join(descriptions), sha(original), sha(updated), True))
        if apply:
            (root / rel).write_text(updated, encoding="utf-8", newline="\n")
    else:
        changes.append(Change(rel, "already compliant", sha(original), sha(original), False))


def patch_journal(text: str) -> tuple[str, list[str]]:
    edits = []
    old = "T3 journal_line BEFORE UPDATE OR DELETE immediate."
    new = ("T3 journal_line BEFORE INSERT OR UPDATE OR DELETE immediate. For INSERT, "
           "inspect NEW.entry_id; for UPDATE/DELETE inspect OLD and NEW parent entries. "
           "Reject any operation that would add, alter, move, or remove a line belonging "
           "to a posted/reversed entry. The database-side serialization protocol must "
           "be implemented and proven independently of application conventions.")
    text, did = replace_exact(text, old, new, "T3 must include INSERT")
    if did:
        edits.append("T3 now explicitly covers INSERT")
    old = ("## Lock resource\njournal_entry row is the authoritative lock target. Any line mutation or status\n"
           "change requires SELECT FOR UPDATE on the parent entry first (application rule).\n"
           "DB deferred validation is the backstop, not the primary serialization mechanism.")
    new = ("## Lock resource and database-side serialization (proof required)\n"
           "The journal_entry row is the logical serialization key, but an application-only "
           "SELECT FOR UPDATE convention is NOT a database guarantee. Every trigger/function "
           "path that mutates journal_line, changes journal_entry status, creates a reversal, "
           "or closes a fiscal period must acquire the required parent/period locks itself "
           "using one documented global lock order. For a line moved between entries, lock "
           "both parent rows in deterministic key order before validating either. Posting "
           "and period close must use a compatible period-row lock protocol. The exact SQL "
           "must be implemented against the actual schema and tested with overlapping "
           "transactions; do not mark this design accepted until those tests pass.")
    text, did = replace_exact(text, old, new, "remove app-only locking guarantee")
    if did:
        edits.append("lock section now distinguishes app convention from DB guarantee")
    old = ("- Line mutation racing with posting: entry-row FOR UPDATE serializes; deferred\n"
           "  validation sees final committed state.\n"
           "- Period close racing posting: poster FOR SHARE / closer FOR UPDATE on period row;\n"
           "  TRANSITION check re-verifies at COMMIT.")
    new = ("- Line mutation racing with posting: must be serialized by database-owned trigger/"
           "function locking, not by caller discipline; prove both transaction orders.\n"
           "- Period close racing posting: define and implement a single period-row lock order "
           "for both operations; prove both transaction orders and rollback behaviour.")
    text, did = replace_exact(text, old, new, "concurrency claims")
    if did:
        edits.append("removed unproven concurrency guarantees")
    old = ("At COMMIT drain pending set and run STRUCTURAL\n   validation for each distinct entry whose final status IN ('posted','reversed').")
    new = ("Deferred constraint triggers are row-level and are queued per affected row. "
           "Deferral changes execution time, not event cardinality. If a transaction-local "
           "pending-ID table is used to deduplicate work, its enqueue/drain lifecycle, "
           "transaction isolation behaviour, rollback semantics, and trigger ordering must "
           "be implemented and tested. Otherwise explicitly accept per-row revalidation "
           "and benchmark it; do not claim one validation per distinct entry without proof.")
    text, did = replace_exact(text, old, new, "deferred trigger cardinality")
    if did:
        edits.append("corrected deferred-trigger cardinality claim")
    # Replace optimistic matrix expectation that the database evaluates only once.
    text = text.replace(
        "| 14 | multi-mutation txn (del 3, ins 2, post) | evaluated once on final state |",
        "| 14 | multi-mutation txn (del 3, ins 2, post) | final state validated correctly; "
        "deduplication only if separately implemented and proven |"
    )
    if "reversal contra-entry must itself satisfy STRUCTURAL + TRANSITION." in text:
        text = text.replace(
            "  - reversal contra-entry must itself satisfy STRUCTURAL + TRANSITION.",
            "  - reversal linkage must be enforced transactionally: referenced reversal exists, "
            "is posted and balanced, is a true contra-entry for the original, matches org/"
            "branch/currency, is linked exactly once, and cannot be reused to reverse another "
            "original. Implement with schema constraints plus a DB-owned transactional "
            "validation path; a status whitelist alone is insufficient."
        )
        edits.append("specified reversal-linkage invariants")
    return text, edits


def patch_pg17(text: str) -> tuple[str, list[str]]:
    edits = []
    pairs = [
        ("Recommendation [R]: PostgreSQL 17 pinned (ADR-DB-001 Accepted via P0.F) if host\n"
         "requires it. PostgreSQL 18 exists but is NOT chosen initially (newer major, less soak time for a\n"
         "solo-dev ERP). Final pin recorded in STATUS before P0.4. Dev, CI, and production MUST run the same\n"
         "major version. Minor versions patched promptly.",
         "PostgreSQL 17 is the mandatory initial major version (ADR-DB-001). PostgreSQL 16 is "
         "not a fallback unless a superseding ADR explicitly approves it and the full proof "
         "suite is rerun. PostgreSQL 18 is not selected initially. Development, CI, and "
         "production MUST use the same major version; minor releases are patched promptly."),
        ("CI: PostgreSQL service container at the PINNED major (17 target, 16 fallback per P0.3 DB-001).",
         "CI: PostgreSQL 17 service container. No implicit PostgreSQL 16 fallback; changing "
         "the major requires a superseding ADR and a full proof-suite run."),
        ("One PostgreSQL 17 (fallback 16) database per installation;",
         "One PostgreSQL 17 database per installation;"),
        ("PG major pin confirmed (17 target, 16 fallback)", 
         "PostgreSQL 17 mandatory pin confirmed")
    ]
    for old, new in pairs:
        if old in text:
            text = text.replace(old, new, 1)
            edits.append(f"normalized PostgreSQL 17 policy: {old[:48]}...")
    # Repair the contradictory DB-001 table row.
    text = text.replace(
        "| DB-001 | PG version + extensions | Proposed (pin pending) |",
        "| DB-001 | PG version + extensions | Accepted (PostgreSQL 17 mandatory) |"
    )
    # Remove false pending pin language in ADR consequences.
    text = text.replace(
        "Consequences: pin recorded in STATUS before P0.4; minor patches prompt.",
        "Consequences: PostgreSQL 17 is the shared dev/CI/production major; minor patches prompt."
    )
    return text, edits


def patch_pg_stat(text: str) -> tuple[str, list[str]]:
    corrected = """# pg_stat_statements Provisioning (authoritative procedure)

Two distinct steps are mandatory.

1. **Server preload configuration**
   Add `pg_stat_statements` to `shared_preload_libraries`, preserving any existing
   entries. A full PostgreSQL server restart is required. Reload/SIGHUP is not enough.
   Verify with `SHOW shared_preload_libraries;`.

2. **Database extension installation**
   In each database where statistics are required, run
   `CREATE EXTENSION IF NOT EXISTS pg_stat_statements;`.
   Treat this as a privileged provisioning/migration operation. Do not assume that
   granting ordinary `CREATE` on a database is sufficient: `pg_stat_statements` is
   an untrusted extension and installation requires a superuser (or an explicitly
   authorized provisioning mechanism supported by the deployed PostgreSQL version).

3. **Query identifier support**
   Verify `compute_query_id` is enabled (`auto` or `on`) for the deployment.
   `pg_stat_statements` needs query identifiers to aggregate statements. Record the
   effective setting with the deployment evidence.

4. **Configuration reload/restart**
   `pg_stat_statements.max` is a postmaster-start setting and requires a full restart.
   `pg_stat_statements.track` and `pg_stat_statements.track_planning` are reloadable
   configuration settings. Do not group all extension GUCs under one reload rule.

Verification:
```sql
SHOW shared_preload_libraries;
SHOW compute_query_id;
SHOW pg_stat_statements.max;
SELECT extname FROM pg_extension WHERE extname = 'pg_stat_statements';
SELECT count(*) FROM pg_stat_statements;
```

Provisioning must be verified independently in CI, local development, and production.
Never claim the extension is enabled merely because the package or dependency is listed.
"""
    if text.strip() == corrected.strip():
        return text, []
    # Replace whole known legacy doc, but only if its identifying heading is present.
    if "# P0.F.1 Task H - pg_stat_statements Provisioning (T-06)" not in text:
        raise ValueError("pg_stat_statements document has unexpected structure; refusing replacement")
    return corrected, ["replaced obsolete pg_stat_statements provisioning guide"]


def patch_adrs(text: str) -> tuple[str, list[str]]:
    old = "Status: Accepted (inherits P0.1 ADR-009 gate)."
    new = "Status: Proposed (acceptance blocked on PostgreSQL proof suite and contention benchmarks)."
    text, did = replace_exact(text, old, new, "ADR-DB-009 must remain Proposed")
    edits = ["set ADR-DB-009 to Proposed pending proof"] if did else []
    # The decision may be a proposed design, not an accepted guarantee.
    text = text.replace(
        "Decision: READ COMMITTED + single-table key FOR UPDATE; post-lock predicate re-check; canonical sorted",
        "Proposed decision (not yet accepted): READ COMMITTED + single-table key FOR UPDATE; "
        "post-lock predicate re-check; canonical sorted"
    )
    text = text.replace(
        "Consequences: D10 scenario suite is release gate.",
        "Consequences: D10 scenario suite and contention benchmarks are mandatory acceptance gates."
    )
    return text, edits


def patch_readiness(text: str) -> tuple[str, list[str]]:
    text = text.replace(
        "| 3 | ADR-009/DB-009 proof suite planned (scenarios 1-8) | test plan in D16 | ready |",
        "| 3 | ADR-009/DB-009 proof suite and contention benchmarks | real-PG concurrent tests + benchmark evidence | blocked |"
    )
    text = text.replace(
        "| 4 | ADR-008/DB-008 trigger proof tests planned | test plan in D16 | ready |",
        "| 4 | ADR-008/DB-008 trigger proof tests | direct-SQL and real-PG concurrency proof suite | blocked |"
    )
    return text, ["marked journal and locking proof gates blocked"] if " | blocked |" in text else []


def write_blocker_report(root: Path, apply: bool) -> str:
    report = """# P0.F.3 Required Engineering Closure

**Status: BLOCKED.** Documentation reconciliation is not database enforcement.

The following work cannot be safely auto-generated without inspecting the actual
schema, migration history, trigger functions, role grants, and test harness.

## Required implementation work

1. **Posted journal line immutability**
   - T3 must cover INSERT, UPDATE, and DELETE.
   - Direct INSERT into a posted/reversed entry must be rejected.
   - A move between entries must validate and serialize both parents.
   - Protect against TRUNCATE and privilege-based bypasses.

2. **Database-owned concurrency**
   - Do not rely on application code remembering to lock parent rows.
   - Implement a database-owned lock protocol for line mutation, posting, reversal,
     period close, and moving lines between entries.
   - Define one deterministic lock order, including parent journal and fiscal period.
   - Prove both race orderings with two independent PostgreSQL connections.

3. **Reversal integrity**
   - Enforce existence and posted/valid status of the contra-entry.
   - Enforce same organization, branch, and currency.
   - Enforce exact one-to-one linkage and prevent re-use.
   - Validate true debit/credit contra amounts and transactional atomicity.

4. **Deferred trigger behaviour**
   - PostgreSQL deferred constraint triggers remain row-level.
   - Implement and prove a pending-ID deduplication mechanism, or accept and benchmark
     repeated validation. Do not describe per-row events as one event per entry.

5. **Real PostgreSQL proof suite**
   - Balanced/unbalanced/empty direct inserts as posted.
   - Direct line INSERT/UPDATE/DELETE against posted and reversed entries.
   - Entry DELETE, TRUNCATE, entry_id moves, posted metadata edits.
   - Reversal misuse cases and cross-org/branch/currency mismatch.
   - Concurrent post-vs-line-write, post-vs-period-close, and duplicate source posts.
   - Rollback, deadlock/retry, and trigger-disable privilege tests.

## Release rule

Do not mark ADR-DB-008 or ADR-DB-009 accepted for implementation release until
the integration tests pass against PostgreSQL 17 and the evidence is committed.
SQLite or sequential unit tests are not substitutes.
"""
    path = root / "docs/architecture/P0.F.3/00-required-engineering-closure.md"
    if apply:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(report, encoding="utf-8", newline="\n")
    return report


def repo_hygiene(root: Path) -> list[str]:
    """Report suspicious generated artifacts; intentionally never deletes them."""
    findings = []
    patterns = ("*.log", "*.dump", "*.sql.gz", "*.tmp", "*.bak")
    for pattern in patterns:
        for p in root.rglob(pattern):
            if ".git" in p.parts or "venv" in p.parts or ".venv" in p.parts:
                continue
            findings.append(str(p.relative_to(root)))
    return sorted(set(findings))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, default=Path.cwd())
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--apply", action="store_true")
    mode.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    root = git_root(args.repo.resolve())
    apply = args.apply
    changes: list[Change] = []
    jobs = [
        ("docs/architecture/P0.F.2/01-journal-enforcement-v2.md", patch_journal),
        ("docs/architecture/P0.3/02-platform-spec.md", patch_pg17),
        ("docs/architecture/P0.3/20-final-verdict.md", patch_pg17),
        ("docs/architecture/P0.4/03-tooling.md", patch_pg17),
        ("docs/architecture/P0.3/17-database-adrs.md", patch_adrs),
        ("docs/architecture/P0.3/19-readiness-checklist.md", patch_readiness),
        ("docs/architecture/P0.F1/07-pg-stat-statements-provisioning.md", patch_pg_stat),
    ]

    failures = []
    for rel, fn in jobs:
        try:
            transform_file(root, rel, fn, apply, changes)
        except Exception as exc:
            failures.append(f"{rel}: {exc}")

    if failures:
        print("ABORTED: one or more guarded transformations did not match.")
        for item in failures:
            print(f"  - {item}")
        print("No claim of complete remediation. Review file drift and rerun.")
        return 2

    blocker_path = "docs/architecture/P0.F.3/00-required-engineering-closure.md"
    write_blocker_report(root, apply)

    print(f"Repository: {root}")
    print(f"Mode: {'APPLY' if apply else 'DRY RUN'}")
    for item in changes:
        status = "CHANGED" if item.changed else "OK"
        print(f"[{status}] {item.path}: {item.description}")
    print(f"[{'WRITTEN' if apply else 'WOULD WRITE'}] {blocker_path}")

    artifacts = repo_hygiene(root)
    print("\nPotential generated artifacts (review manually; none are deleted):")
    if artifacts:
        for item in artifacts:
            print(f"  - {item}")
    else:
        print("  none found")

    if apply:
        manifest = {
            "generated_at_utc": datetime.now(timezone.utc).isoformat(),
            "repo": str(root),
            "changes": [c.__dict__ for c in changes],
            "note": "Documentation-only guarded edits; database proof work remains blocked."
        }
        out = root / "docs/architecture/P0.F.3/remediation-run.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        print(f"[WRITTEN] {out.relative_to(root)}")
        print("\nNext: inspect git diff, implement schema-aware SQL + PG17 integration tests, "
              "then regenerate manifests from the actual tree.")
    else:
        print("\nDry run only. Re-run with --apply to write the guarded documentation changes.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
