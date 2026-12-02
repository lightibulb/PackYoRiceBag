# D6. Inventory Persistence Architecture

## Ledger vs balances (P0.1 ADR-007)
| Option | Pros | Cons | Verdict |
|---|---|---|---|
| movement ledger only | no drift; simple truth | hot sums slow; reservation checks need sums under lock | reject as sole |
| balances only | fast | history editable; auditability lost | REJECT |
| hybrid ledger + balances | fast reads; provable rebuild; lock target | drift risk if bypassed | ADOPT |

Authoritative historical record: inventory.stock_movement (append-only). Current quantity:
inventory.stock_balance, maintained in the SAME transaction as movement insert. Balance is a derived
aggregate; a nightly job recomputes from ledger into shadow comparison; drift tolerance ZERO.
Full rebuild procedure must exist and be tested. Corrections are compensating movements via
StockAdjustment documents; ledger rows never UPDATEd/DELETEd.

## Balance key (independent dimensions)
    (org_id, branch_id, location_id, variant_id, lot_id [nullable for commingled],
     owner_party_id [nullable = mill-owned], custody_class, stage_code, condition_code)

| Dimension | Persistence | Change mechanism |
|---|---|---|
| physical location | location_id FK -> inventory.location | movement lines |
| ownership | owner_party_id (NULL = org) | immutable on lot; correction via typed adjustment |
| custody class | custody_class TEXT+CHECK (owned/toll_in/amanat_in/consignment_in/customer_owned) | immutable on lot |
| process stage | stage_code (lookup/config) | production outputs / stage movements |
| quality condition | condition_code (unrestricted/quarantine/damaged/blocked) | QualityHold/release docs |
| reservation | stock_reservation rows + balance.reserved_qty | encumbrance; not physical state |
| financial valuation | costing.valuation_layer (owned stock only) | NEVER a quantity mutation |

No overloaded status column. Grade is a ProductVariant attribute, not a condition.

## Handling cases
Owned: owner NULL, valued. Amanat/toll/consignment/customer-owned: owner=Party, custody class set,
quantity tracked, NO balance-sheet valuation; memo/off-balance reporting. Commingled: balance lot_id
NULL; lot records still exist for genealogy (contributing-set); NEVER commingle across different
owner/custody/variant/stage/condition. Quarantine/damaged: condition dimension change via document.
WIP: dedicated WIP locations per stage. Finished goods: stage=packaged/graded; valued by costing.

## Movement integrity
- Duplicate movements: unique (source_module, source_doc_id, source_line_id, movement_kind) + idempotency key.
- Unbalanced transfers: stock_transaction header + paired lines; conservation per dimension checked
  by app + deferred constraint trigger at commit (internal transfers sum to zero per dimension).
- Unauthorized ownership changes: lot ownership/custody immutable via trigger; correction via adjustment doc.
- Negative available: CHECK on_hand >= 0; reserved_qty >= 0 and <= on_hand; availability re-checked
  under balance row lock after acquisition.
- Duplicate reservations: unique (demand_ref, balance_key) where policy requires; otherwise lock + sum check.
- Issues exceeding reserved: reservation consume validates against reservation row under lock.
- Invalid lot/warehouse: FKs + composite org FKs.

## Transfer transaction boundary
Intra-warehouse: one transaction, paired out/in lines, conservation trigger, rollback on any failure.
Inter-branch: two documents (dispatch -> in-transit location -> receipt); in-transit aging report
detects stuck shipments; completion or approved reversal; never half-written pairs.

## Reconciliation
1. Movement history vs balances: nightly recompute; zero drift.
2. Physical vs recorded: StockCount -> variance -> approved adjustment.
3. Reserved vs reservation rows: SUM(active reservations) == balance.reserved_qty.
4. Valuation vs GL control: nightly costing/finance comparison.
5. Production inputs vs outputs: mass balance job (D7).
Discrepancies corrected by documents, never silent UPDATE.
