# ADR-008 — Financial ledger: immutable double-entry

**Status:** Accepted
**Date:** P0.1

## Context
Financial correctness is non-negotiable. Ledger must be auditable, reconcilable, correctable without history loss.

## Options considered
- Immutable double-entry with reversals (chosen).
- Mutable entries with an audit log.
- Event-sourced ledger (from operational events only).
- External accounting integration (for example QuickBooks).

## Decision
Immutable double-entry. No UPDATE on posted entries. Corrections are reversals plus new entries. Balance is enforced at commit via deferred constraint trigger. External accounting integration deferred.

## Rationale
- Standard, defensible accounting.
- Deterministic and reconcilable.
- Immutable supports auditors.
- Reversals keep the audit trail intact.

## Consequences
- Positive: report-and-reconcile friendly; auditors accept.
- Negative: users must learn reversal semantics.
- Neutral: UI must present reversals clearly, not as edit.

## Risks
- A rogue operator could post a large balanced entry to hide money. Mitigation: separation of duties, approval thresholds, audit log, and — for real money operations — bank reconciliation.

## Revisit conditions
- If the organisation needs IFRS segment reporting, extend `cost_center` and add dimensions; do not relax immutability.
