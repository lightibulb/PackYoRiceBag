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
