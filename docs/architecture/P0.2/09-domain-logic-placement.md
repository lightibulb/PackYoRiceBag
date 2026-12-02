# D9. Domain Logic Placement, Money and Precision

## Authoritative ownership (single implementation; no reimplementation elsewhere)
| Operation | Owner | Location | Consumers (facade only) |
|---|---|---|---|
| Moisture normalization | procurement | domain/rules.py + PriceBasis/DeductionPolicy | finance posts; inventory qty effects |
| Impurity deduction (typed) | procurement | domain/rules.py | inventory physical effect |
| Katoti calculation | procurement | domain/policies.py [O R-02] | finance value effect |
| Unit conversion | platform arithmetic + mdm factors DATA | platform/quantity.py + mdm catalog | ALL; never local tables |
| Inventory availability | inventory | domain/rules.py + locked balance | sales, production |
| Stock reservation | inventory | domain/aggregates.py + commands | sales, production |
| Production mass balance | production | domain/rules.py (in=out+loss +/- tol) | costing facts |
| Yield calculation | production physical | domain/rules.py; reporting reads | reports display |
| Joint-product allocation | costing | domain/policies.py [O R-08] | production completion txn |
| Byproduct NRV | costing | domain/policies.py [O] | same |
| Overhead absorption | costing | domain/policies.py [O R-08] | same |
| Journal generation | finance | PostingRule engine ONLY | all via finance.post(DTO) |
| Tax determination | tax | domain/policies.py; trigger config [O R-04/05] | finance posts |
| Rounding mechanics | platform | money.py/quantity.py | all; commercial VALUES config [O R-21] |

Frontend: NONE of the above; display formatting only.

## Immutable invariants (code) vs configurable policies (data, effective-dated, versioned)
Immutable: debit=credit; transfer conservation; no silent negative; ownership/custody immutable;
posted immutable; mass balance within tolerance; custody never commingled with owned.
Configurable: deduction rates/thresholds, katoti, price basis, loss bands, costing method, byproduct
method, overhead rates/normal capacity, tax rates/classifications/trigger points, rounding mode/scale.
Every financial/valuation record stores policy-version reference. Agents facing [O] build the seam
and STOP (P0.1 rule 26).

## Precision ladder
| Layer | Convention | Status |
|---|---|---|
| Internal calc | Python Decimal (context 28); no intermediate quantize except defined boundaries | [R] |
| Stored quantities | NUMERIC(18,3) kg base; other UoM via mdm factors | [A] |
| Stored rates/prices | NUMERIC(18,6) | [A] |
| Stored/posted money | NUMERIC(18,2) PKR; journal lines always 2dp | [R] |
| Percentages | Decimal fractions scale 6; never float | [R] |
| Exchange rates | NUMERIC(18,6) reserved; FX engine deferred [O R-22] | [R] |
| Display | frontend lib/format.ts; presentation rounding only | [R] |

Rounding boundaries: line totals quantized at document line computation; journal lines at posting;
allocation remainders assigned deterministically (largest-remainder to a defined line) so totals
reconcile. Rounding DIFFERENCES post to a dedicated rounding account via finance PostingRule, never
hidden in totals. Commercial rounding VALUES remain [O]; mechanics code, values config. Audit:
pre-round value retained in document computation trace (not journal) for explainability.
