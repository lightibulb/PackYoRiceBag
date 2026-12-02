# D8. Production and Costing Architecture

## Physical model [R]
ProductionBatch (identity, route, branch, dates) → 1..n StageRun. Supported stages: drying,
conditioning, parboiling, steaming, husking, whitening, polishing, grading, sortex, packaging,
reprocessing. Routes are configuration (mdm/production), not code paths; rework loops are explicit
route edges, not hacks.

StageRun documents:
- **Stage start**: issues inputs (any number of lots/bulk keys) from store to a WIP location.
- **Stage completion**: consumes WIP (any number), generates outputs (any number: head rice,
  broken, bran, husk, further-grade streams), records typed losses. One input / one output is
  NEVER assumed.
- **Loss lines**: classified normal (within configured band per stage) vs abnormal (outside band);
  moisture evaporation is a real, typed process loss — bands are configuration [O: field validation],
  not invented constants.

Mass balance invariant: Σ input mass = Σ output mass + Σ loss mass (± configured tolerance).
Completion is rejected if outside tolerance unless an approved exception flag is attached.
LotGenealogy: edges input-lot → output-lot with contributed quantity; for commingled inputs,
genealogy records the contributing set with proportions. Genealogy is physical (production-owned);
costing traverses it but never edits it.

## Financial model — strictly separate [R]
Costing module consumes completion facts and produces ValuationLayers + cost records:
1. Gather input costs from consumed layers (owned stock only).
2. Add conversion costs: labour/energy via configured rates; overhead absorption split fixed vs
   variable, fixed absorbed on NORMAL capacity basis (IAS 2 intent) — rates and normal capacity
   are effective-dated configuration [O: values need accountant validation].
3. Credit byproducts: byproduct valuation policy (e.g., NRV deducted from joint cost pool) —
   policy object, per product family, configurable.
4. Allocate remaining joint cost to co-products: policy = relative sales value OR physical
   measure (configurable per family; no hardcoded method).
5. Normal loss cost is absorbed by good outputs (falls out of allocation naturally); ABNORMAL
   loss is expensed immediately via journal — never inventoried (IAS 2 intent).
6. Outputs receive ValuationLayers; WIP carries accumulated input+conversion cost between stages.

Every valuation record stores its CostingPolicy version reference ⇒ any historical number is
explainable. Costing runs SYNCHRONOUSLY inside the stage-completion transaction [R] so outputs
are never issuable without value; an async costing mode is explicitly rejected for now.

## IAS 2 mapping (mechanism, not hardcoded policy)
| Requirement intent | Mechanism | Status |
|---|---|---|
| Cost = purchase + conversion + other attributable | cost gather + conversion config | [R] |
| Fixed overhead on normal capacity; unabsorbed expensed | absorption policy + variance journal | [R], rates [O] |
| Joint/by-product treatment | byproduct NRV credit + allocation policy objects | [R], method choice [O] |
| Abnormal waste excluded from cost | abnormal loss → expense journal | [R] |
| Consistent cost formulas | policy per variant family (weighted average initial; FIFO option deferred) | [R], confirm with accountant [O] |

## Special cases
- **Packaging**: consumes bulk FG + packing material (bardana) stock; produces packaged variant
  lots; bag inventory is real stock (new/used types via mdm); bardana recovery/deposits are
  commercial deduction lines in procurement/sales, not production losses.
- **Reprocessing/rework**: new StageRun consuming downgraded stock; cost treatment (capitalize vs
  expense) is a policy flag [O — accountant validation]; physically always fully traced.
- **Toll/customer-owned production**: outputs inherit input ownership; mill recognizes processing
  revenue only; NO inventory value on owned-books; service invoice via sales/finance. Legal
  treatment specifics [O].
- **Export blending**: multi-input StageRun (blend) already supports physical side; landed-cost
  capitalization policy [O] — reserved as costing policy extension, not built on guesses.
