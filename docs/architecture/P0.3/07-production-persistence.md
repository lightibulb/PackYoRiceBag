# D7. Production Persistence Architecture

## Conceptual model (no final schema)
production.production_batch -> 1..n stage_run. stage_run -> n production_input, n production_output,
n production_loss. Inputs consume WIP locations; outputs create lots + movements; losses typed
normal/abnormal. Rework is an explicit stage_run on a rework route loop, not a hack. Byproducts are
outputs with byproduct flag; costing treats them per policy. Quality measurements link to weighqc
inspections (evidence), not production money fields.

Multi-input/multi-output is mandatory; never assume one input or one output. Stages: drying,
conditioning, parboiling, steaming, husking, whitening, polishing, grading, sortex, packaging,
reprocessing. Routes are configuration; stage order per route with explicit rework edges.

## Mass balance integrity
Invariant: SUM(input qty) = SUM(output qty) + SUM(loss qty) +/- configured tolerance.
- Domain/application validation is authoritative (policy-aware; reads NormalLossBand config).
- DB constraints enforce structural rules only: qty > 0, at least one input/output, loss classification
  present, valid FKs. DB does NOT hardcode universal yield percentages or tolerance values.
- Deferred trigger may check structural conservation presence; reconciliation job checks policy-aware
  mass balance with configured bands. Abnormal loss (outside band) flagged, requires approval, and is
  expensed by costing (never inventoried). Normal loss absorbed by good outputs.
- Moisture evaporation is a real typed process loss; bands are [O R-09], not invented constants.

## Lot genealogy
Dedicated many-to-many relation: production.lot_genealogy (stage_run_id, input_lot_id, output_lot_id,
contributed_qty). Direct parent_lot_id column is insufficient (splitting, merging, blending,
reprocessing). Recursive CTE queries traverse lineage [V: PG WITH RECURSIVE].

Cycle prevention: genealogy must be a DAG. Before insert, app checks for a path from output back to
input using recursive query; trigger optionally enforces. [T] Cycle-check cost on deep lineage must
be benchmarked. Invalid lineage (cross-org, wrong custody) rejected by composite FKs + app rules.
Commingled stock: lot records exist for lineage; balance lot_id may be NULL (P0.3 refinement 2).
Traceability degrades to contributing-set, honestly documented.

## WIP balances
Stage start issues inputs to a WIP location (committed document). Stage completion consumes WIP and
generates outputs in one transaction. Failure between start and completion leaves valued stock in WIP;
recovery by completing, or approved WIP reversal/scrap document. Value never vanishes.
