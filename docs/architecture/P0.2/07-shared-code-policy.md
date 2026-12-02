# D7. Shared Code Policy

## Platform kernel allowlist (exhaustive; anything else needs an ADR)
| Item | Location | Pure? | Notes |
|---|---|---|---|
| UUIDv7 | platform/ids.py | pure | app-generated |
| Money | platform/money.py | pure | Decimal; currency; rounding mechanics not policy |
| Quantity | platform/quantity.py | pure | Decimal + unit token; NO conversion factors, NO rice semantics |
| Error base | platform/errors.py | pure | D10 |
| Pagination | platform/pagination.py | pure | keyset cursor types |
| Clock | platform/clock.py | pure | UTC now; business-date via injected org timezone |
| DateRange | platform | pure | generic |
| DB plumbing | platform/db | runtime | engine, session, Base, naming conventions |
| Audit writer | platform/audit | runtime | append-only; in-txn; no business meaning |
| Outbox | platform/outbox | runtime | emit + dispatcher |
| Jobs | platform/jobs | runtime | queue, runner, scheduler, advisory singletons |
| Idempotency | platform/idempotency | runtime | key + hash + response snapshot |
| Number series | platform/numbering | runtime | advisory-lock allocation at posting |
| Settings mechanism | platform/settings | runtime | effective-dated plumbing; module owns policy types |

## Forbidden in platform
DeductionLine (procurement), Ownership/StockDimensionTuple/CustodyClass (inventory), UoM conversion
FACTORS (mdm data), any tax/deduction/costing rule, any module import, any rice-mill helper.
A generic helper must never become a shadow domain layer.

## Extraction rule [R]
Default: code lives in owning module. Extract to platform ONLY when (a) >=2 modules need identical
semantics, (b) zero domain-specific meaning, (c) no module->platform->module cycle. Used-twice alone
is insufficient; small pure duplication is acceptable until semantics stabilize. Record extractions
in CHANGELOG.

## Frontend shared
components/ generic UI only (ESLint boundary rule); lib/ pure display utils (no API/policy);
api/generated single contract source (no hand edits); feature-to-feature imports forbidden (share
via components or lift to page composition).

## Auth primitives
Session/CSRF/Argon2 plumbing in iam infrastructure + platform runtime glue. Permission STRING format
module:action is a platform contract; permission VALUES owned by each module (declared in README,
registered by iam).
