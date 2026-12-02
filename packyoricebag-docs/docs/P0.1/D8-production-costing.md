# D8 — Production and Costing Architecture

## Physical vs financial

**Physical production records** (owned by BC-07) answer: *what quantity of which lot was consumed, and what quantity of which new lot was produced, at which stage, with what genealogy.*

**Financial valuation records** (owned by BC-08) answer: *what is the cost of each produced lot, what is WIP valued at, what overhead was absorbed, and how are joint costs allocated.*

They are linked by `lot_id` and `production_batch_id` but stored in different tables. Costing runs may be re-executed for a closed batch; physical movements may not.

## Multi-stage model

A `ProductionBatch` is a sequence of `ProductionStage` records. Each stage has:

- `stage_type` in `{drying, conditioning, parboiling, steaming, husking, whitening, polishing, grading, sortex, packaging, reprocessing}`.
- `StageInput[]` — each references a lot and quantity.
- `StageOutput[]` — each creates a new lot (via Inventory port) with declared `stage`, `condition`, and `ownership`.
- `expected_mass_balance` — configured yield band per product variant (paddy produces head rice, broken, bran, husk; each expected at a configurable ratio).
- `mass_balance_variance` — computed at stage completion.

A batch is `in_progress` until all stages are completed, then `completed`. Reversal of a completed batch is a compensating reversal batch (physicals) plus reversal journals (financials) — never an in-place mutation.

## Joint-product and byproduct costing

At batch completion, Cost Accounting receives `production_output.emitted` events per output and:

1. **Direct input cost** = sum of consumed lot valuations (from Cost Layer for those lots).
2. **Byproduct credit:** outputs declared with a `byproduct_ratio` (for example bran at 3 to 5 percent of input cost, husk at 1 to 2 percent, broken rice at milled-rice market rate) are credited against the main product’s cost.
3. **Remaining cost** allocated across **joint main products** (usually just head rice, but sella plus white can be joint in some configurations) via a configurable **allocation basis** (weighted by yield times market price, or simple yield proportion). This is a `CostModel` record per batch type — configurable, not hard-coded.
4. **Overhead absorption:** per `OverheadAbsorptionRule`, allocated by machine-hours, batch count, or output tonnes. **Working assumption (FIELD-VALIDATION):** mill will use simple output-tonnage allocation in v1.
5. **Abnormal loss:** mass shortfall beyond `expected_low_bound` is classified as `abnormal_loss`, valued separately, and posted to a dedicated loss account (not absorbed into inventory).

## WIP valuation

A batch with stages completed but not finished holds **WIP** inventory at:

- Sum of direct input cost plus any partial overhead absorbed.
- WIP lots are Inventory rows with `stage=wip:<current_stage>` — physically located in the wip area of a warehouse — and carry a `CostLayer` valuation.

## IAS 2 compliance implementation approach

IAS 2 requires: cost of purchase, cost of conversion, and other costs incurred in bringing inventory to its present location and condition; excludes abnormal waste; excludes storage costs not necessary in the process.

We implement this by:

- Keeping **direct material cost, direct labour cost, and overhead absorption** as separate fields on the `CostLayer`. Each `CostLayer` carries a `cost_basis` tag.
- A configurable `CostPolicy` per organisation determines whether storage costs or certain labour are capitalised. Default is **do not capitalise** (conservative).
- Abnormal losses are isolated to a distinct account, so they never inflate inventory.
- **No policy is hard-coded** — every feature of costing that IAS 2 leaves policy-dependent is a `CostPolicy` value.

The system cannot *certify* IAS 2 compliance on its own; the accountant’s configuration determines compliance. The architecture enables it.

## Mass balance and integrity

Each stage writes a `MassBalanceRecord`:

- `input_mass = SUM(stage_input.qty)`
- `output_mass = SUM(stage_output.qty)`
- `loss = input - output`
- `loss_normal` (from configured band), `loss_abnormal = loss - loss_normal`
- `variance_status in {within_band, above_band, critical}`

If `above_band`, the batch is flagged; a supervisor can approve it (with reason) or the batch can be re-tallied. Either way, the movements remain immutable; a subsequent `ADJUST` movement classifies the abnormal loss.

## Configuration over hard-coding

| Policy | Where stored | Default |
|---|---|---|
| Moisture deduction formula | `MoisturePolicy` (Master Data) | linear, per-product band |
| Katoti / impurity deduction | `DeductionPolicy` (Master Data) | per-product band |
| Expected yield bands | `ProductionBatch` template / `CostModel` | configured per variant |
| Byproduct credit ratio | `CostModel.byproduct_credits` | configurable |
| Overhead absorption basis | `OverheadAbsorptionRule` | output tonnage (assumption) |
| Loss classification tolerance | `CostPolicy.abnormal_loss_threshold` | per-variant |

No production or costing code path may contain a business rule that is not also represented in one of these tables.
