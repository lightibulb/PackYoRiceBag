# Open Issues

References P0.1 R-xx and P0.3 DB-R-xx by ID. Does not restate risk content.

## Inherited, canonical IDs

R-01 to R-22, P0.1, and DB-R-02 to DB-R-17, P0.3. All remain open unless noted.

## ADRs awaiting acceptance or proof

- ADR-016 Platform observability and web kernel, PROPOSED. Owner acceptance required.
- ADR-009 and DB-009 locking, Proposed, concurrency proof suite not executed.
- ADR-P0F1-001 uuid6 for UUIDv7, Proposed, dependency verification incomplete.
  Note: Python 3.14 provides stdlib uuid.uuid7, reconsider uuid6 once 3.14 is baseline.
- ADR-017 Supported Python runtime range, ACCEPTED on 2026-12-03.
  ADR-002 remains the historical 3.12 baseline, ADR-017 widens the supported range.

## Environment, new, from probe on 2026-12-03

- ENV-01 PostgreSQL not installed locally. DB tests cannot run until installed.
- ENV-02 libpq missing. Required by pure-Python psycopg. Provided by postgresql package.
- ENV-03 Rust missing. May be needed to build pydantic-core if no wheel matches.
- ENV-04 requirements.lock not generated. CI falls back to pyproject install until created.
- ENV-05 Termux PostgreSQL major version unknown. Must be 17 per DB-001.

## Documentation remediation register, DOC-xx

- DOC-01 .gitignore previously ignored *.sh, blocking approved scripts/*.sh. Fixed in P1.1.
- DOC-02 Stale PG 16 fallback or pin pending text in P0.3/19 row 2, P0.3/17 line 6,
  P0.4/01 row 4, P0.2/01. Patch to PostgreSQL 17 mandatory, DB-001 Accepted.
- DOC-03 P0.3/17 ADR-DB-001 status language and fallback 16 risk line. Replace with
  PG17-mandatory wording, remove 16 fallback.
- DOC-04 P0.F.2/MANIFEST.txt missing 07 and 09 entries, numbering gap, no 00-INDEX.
  Regenerate manifest and add index.
- DOC-05 P0.F.3 has no MANIFEST.txt, no index, and is not linked from phase indexes or the
  authority chain, P0.F1/08. Add manifest and cross-references.
- DOC-06 P0.F.2/07 verification report lists Checks failed 3 with all checklist boxes
  unchecked and uses absolute machine paths. Make paths repo-relative, enumerate the 3
  failures, and mark verified boxes.
- DOC-07 remediate_packyoricebag.py is single-use, patch_pg_stat requires a heading that no
  longer exists, so re-running aborts. It also lives at repo root, should be scripts/, and is
  git-ignored. Guard to accept both headings, relocate to scripts/, or archive after closure.
- DOC-08 The packed snapshot shows broken string literals in remediate_packyoricebag.py.
  Verify the real file compiles with python -m py_compile.
- DOC-09 P0.2 D7 platform allowlist has no observability, web, health, or config entries.
  Addressed by ADR-016, Proposed. Amend D7 allowlist on acceptance.
- DOC-10 P0.2 D2 tree vs P0.F F-01 canonical tree differ. Add an explicit superseded by
  P0.F F-01 banner in P0.2 D2.
- DOC-11 P0.4 D4 lists tests/security, tests/perf, tests/vectors not present in P0.2 D2.
  Reconcile to the P0.F F-01 canonical tree.
- DOC-12 P0.F.2/05 inventory says P0.F.1 ABSENT and P0.F.2 1 md files, but the snapshot
  shows P0.F1 with 8 docs and P0.F.2 with 8. Regenerate the inventory.
- DOC-13 P0.F.2/02 Remaining occurrences is a stale scan snapshot that no longer matches
  the current files. Regenerate or mark as historical output.
- DOC-14 docs/adr founding ADRs not yet copied or promoted, G-02 partial. Only ADR-016 and
  ADR-017 live here. Complete the copy-with-supersession-note promotion from P0.1/adr.
- DOC-15 P0.1 index references file 14 as adr/ADR-001 to ADR-015 but there is no 14-*.md.
  Add a note explaining the intentional numbering gap.

## Packaging and supply chain

- PKG-01 Package and import name pyrb still unconfirmed, P0.2 D15 row 2, P0.F/04 item 1.
- PKG-02 uuid6 not added, platform/ids.py deferred until ADR-P0F1-001 accepted.
