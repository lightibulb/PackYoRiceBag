# ADR-008: Financial Ledger — Double-Entry with Deferred DB Balance Enforcement
Status: Accepted
Context: real accounting required; cross-row balance cannot be a plain CHECK; posted immutability.
Options: app-only validation; deferred constraint trigger; per-entry serialization + app check;
event-sourced ledger.
Decision: layered enforcement (D9): aggregate validation + DEFERRABLE INITIALLY DEFERRED constraint
trigger at COMMIT + posted-row mutation rejection; reversals for corrections; unique
(source, document, posting kind) against duplicates.
Rationale: documented PG mechanism [V]; defense-in-depth against AI-code errors; event sourcing
rejected as unnecessary infrastructure.
Consequences: trigger overhead per line [A] → benchmark in proof tests; migrations for triggers
must ship with tests.
Risks: trigger misimplementation silently disabled → proof tests are a release gate.
Revisit: measured trigger overhead at volume → statement-level redesign (new ADR).

<!-- P0F2-JOURNAL -->
## P0.F.2 journal-enforcement correction
Authoritative design: docs/architecture/P0.F.2/01-journal-enforcement-v2.md.
Prior line-only / four-trigger descriptions are superseded. Required coverage:
INSERT-as-posted, draft->posted without line mutation, empty journals, line
INSERT/UPDATE/DELETE, entry_id moves, entry DELETE, TRUNCATE, posted-column edits,
reversed immutability, historical closed-period entries, partial unique source
index, ENABLE ALWAYS triggers, entry-row FOR UPDATE lock, deferred COMMIT
validation, and the 26-scenario acceptance matrix. Tests are specified, not executed.
<!-- /P0F2-JOURNAL -->
