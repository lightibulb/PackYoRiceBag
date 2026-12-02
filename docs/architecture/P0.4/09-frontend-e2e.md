# D9. Frontend and End-to-End Testing

## Frontend (Vitest + RTL, co-located)
Cover: generic components (DataTable, MoneyInput, dialogs); forms (RHF+Zod shape validation, error
mapping by problem+json code); routing and guards; auth session context; permission-aware rendering
(<Can> hides actions); API error/loading/empty states; responsive layout smoke; accessibility
(axe-core) on core forms.
Backend-authoritative (NEVER asserted as frontend truth): money totals, deductions, availability,
costing, tax, permissions. Any client-side preview must be labelled estimated and re-validated
server-side; tests assert the label and the server round-trip, not a client-computed authority.
Generated API client is not unit-tested; hooks and forms are.

## E2E suite (Playwright, CI only) — six critical journeys
| ID | Workflow | Preconditions | Actions | Expected outcomes | DB assertions | Cleanup |
|---|---|---|---|---|---|---|
| A | Basic procurement | org, branch, supplier, product, policy fixtures | create supplier; record purchase; weighbridge gross/tare; quality inspection; complete receipt | receipt posted; net qty from typed deductions; supplier bill created | lot + movements + balances; balanced AP journal; outbox row | per-run org teardown |
| B | Inventory movement | received stock, two warehouses | transfer; reserve; issue; view balances | transfer atomic; reservation encumbers; issue reduces | balances == SUM(ledger); reserved <= on_hand; no negatives | truncate scenario rows |
| C | Rice production | paddy lot in WIP-capable warehouse | consume paddy; run stages; record multiple outputs + losses | outputs head/broken/bran/husk; loss classified; genealogy links | mass balance within configured tolerance; genealogy DAG; abnormal loss expensed | scenario rollback |
| D | Sales | finished goods owned stock, customer | order; reserve; dispatch; invoice; payment | partial/full delivery; invoice links delivery; payment allocates | COGS journal; AR journal; stock reduced once | scenario teardown |
| E | Financial accounting | posted operational docs | view journals; trial balance; reconcile inventory control | trial balance balances; control == subledger | SUM(debit)=SUM(credit); valuation layers == control account | read-mostly; no cleanup needed |
| F | Ownership separation | customer-owned material received | toll-process through approved route; attempt valuation/report | mill does NOT recognize as owned inventory; processing revenue only | owner=party; custody class set; no owned-asset valuation layers; off-balance memo | scenario teardown |

Rules: E2E covers happy-path critical journeys plus one or two high-value guards (e.g., duplicate
submit, closed period). Edge cases belong in unit/integration, NOT browser automation. Each workflow
seeds via factories/API, asserts BOTH UI outcome and database state, and cleans up its own org/rows.
Traces/video retained on failure. E2E is blocking on release candidates; it is not runnable locally
in Termux [V] and must never be reported as locally executed.
