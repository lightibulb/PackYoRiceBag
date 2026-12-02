# D15 — Risks and Unresolved Decisions

Each item: description, category, evidence status, mitigation and validation path.

## R-01 — Commercial moisture and katoti policies are not yet documented
- Category: business rules
- Status: **FIELD-VALIDATION**
- Impact: affects procurement calculations, revenue recognition, and inventory valuation.
- Mitigation: `MoisturePolicy` and `DeductionPolicy` are configuration tables. Implementation must not hard-code any formula. A **field trip is mandatory before procurement module finalisation**.

## R-02 — Paddy purchase-price basis (wet, dry, contract-specific) unresolved
- Category: business rules
- Status: **OPEN**
- Impact: changes the economic meaning of `PurchaseContract.price`.
- Mitigation: model `price_basis` as a configurable enum (`wet_weight`, `dry_equivalent`, `contract_specific`). Each basis has a strategy implementation; the choice is data.

## R-03 — Withholding tax classification and timing for paddy
- Category: tax and compliance
- Status: **FIELD-VALIDATION**
- Impact: postings to AP and tax accounts.
- Mitigation: `WithholdingRule` table, effective-dated. **Do not** present Pakistani tax law in code comments or documentation as fact. Confirm with a local accountant before activating any withholding rule.

## R-04 — Withholding on supplier advances
- Category: tax and compliance
- Status: **OPEN**
- Impact: advance postings.
- Mitigation: `Advance` document supports a `withholding_applied` flag; default off until validated.

## R-05 — Fixed vs variable production overhead absorption
- Category: costing policy
- Status: **OPEN** (assumption: output-tonnage basis in v1)
- Impact: WIP and finished-goods valuation.
- Mitigation: `OverheadAbsorptionRule` is configurable; v1 ships with a simple rule and a documented migration to more advanced rules.

## R-06 — Inventory ownership and commingling practice
- Category: operations
- Status: **FIELD-VALIDATION**
- Impact: does physical commingling of customer-owned and mill-owned paddy happen? How is the split tracked?
- Mitigation: model supports **separate lots** and **owned slices** within one physical warehouse. Operational procedure must be defined by the mill.

## R-07 — Toll milling and amanat accounting
- Category: business and accounting
- Status: **OPEN** (assumption: modelled but feature-flagged in v1)
- Impact: separate revenue recognition, separate stock ownership. Full accounting for toll is non-trivial.
- Mitigation: `ownership = customer_owned | toll_processing` is modelled; the accounting workflows for toll are built behind a feature flag and tested with the accountant before enabling.

## R-08 — Export blending and landed-cost treatment
- Category: accounting and costing
- Status: **OPEN**
- Impact: valuation of blended export lots and costing of landed cost (freight, insurance, duty).
- Mitigation: v1 does not automate export landed cost; feature flagged. Model supports `CostLayer` with `cost_basis=landed` if added.

## R-09 — PostgreSQL deferred constraint trigger performance
- Category: technical
- Status: **ASSUMPTION**
- Impact: journal posting throughput.
- Mitigation: benchmark with 10 k entries before go-live; if slow, fall back to application-level plus summary column check (option 3 in D9).

## R-10 — Lock-ordering deadlocks in multi-balance transactions
- Category: technical
- Status: **ASSUMPTION**
- Impact: rare rollbacks on production or multi-output batches.
- Mitigation: enforce lot-id ascending lock order in a shared helper; run a load test scenario with 20 concurrent 8-output batches before go-live.

## R-11 — Voucher-number gap-free requirement
- Category: accounting and compliance
- Status: **FIELD-VALIDATION**
- Impact: whether the accountant demands gap-free numbering (implies locking, slower) or accepts gaps with nextval (fast).
- Mitigation: `VoucherSeries` config; both strategies implemented; default is gap-free with row lock until confirmed.

## R-12 — Single-VPS single-point-of-failure
- Category: operations
- Status: **ACCEPTED** for v1
- Impact: system down until VPS restored.
- Mitigation: 30-min restore rehearsal, nightly encrypted backups, documented runbook. Revisit if mill demands HA.

## R-13 — Node.js float arithmetic on monetary values
- Category: technical
- Status: **MITIGATED**
- Impact: silent rounding errors.
- Mitigation: money typed as Decimal (decimal.js) everywhere; lint rule forbidding `toNumber()` on money fields; `numeric(20,6)` columns.

## R-14 — Admin-only multi-org setup
- Category: scope
- Status: **ASSUMPTION**
- Impact: no multi-tenant self-service in v1.
- Mitigation: schema carries `organisation_id` from day one; tenant isolation tested. Self-service multi-tenancy deferred.

## R-15 — Sendability of purchase receipts without a weighbridge ticket
- Category: business rule
- Status: **FIELD-VALIDATION**
- Impact: whether all paddy must be weighed.
- Mitigation: `PurchaseReceipt.requires_weighbridge_ticket` is configurable per receipt type. Default true.

## R-16 — Backups untested until rehearsal
- Category: operations
- Status: **PENDING**
- Impact: if a restore has never been rehearsed, backup integrity is not proven.
- Mitigation: mandatory rehearsal before P1 (implementation) begins in prod; recorded in the runbook.
