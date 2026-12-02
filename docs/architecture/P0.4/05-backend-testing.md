# D5. Backend Testing Specification

## Domain unit tests (no DB)
Target: value objects (Money, Quantity, Ownership, DeductionLine), aggregates (JournalEntry,
StockTransaction, StageRun, PurchaseReceipt, Payment...), pure rules, state transitions, policy
evaluation with EXPLICIT policy inputs.
- Assert invariants and outcomes, not private attributes.
- Decimal-exact assertions (no float tolerance). Assert scale and rounding mode explicitly.
- Parametrize boundary sets: zero, negative, tiny, huge, repeating decimals, missing measurement,
  invalid unit (D10).
- State machine tests: every legal transition and every illegal transition rejected with the
  documented error code.
- Policy-driven calculations tested against supplied policy fixtures; NEVER against an assumed
  local moisture/katoti practice [O].

## Application service tests (real PG)
Target: command handlers (transaction owners), query services, authorization guards, orchestration
across facades, outbox emission, idempotency behaviour.
- Use real repositories and real PG; mock ONLY external ports (storage, notification transport).
- Assert cross-module effects: e.g. receipt posting produces lot + movements + balances + valuation
  + balanced journal + outbox row, all committed together.
- Assert rollback: inject a failure in a late step; verify NO partial inventory or accounting state.
- Assert authorization: permitted actor succeeds; forbidden actor rejected before any write.
- Assert SoD: creator cannot approve/post where policy forbids.
- Mocking rule: never mock the module under test, never mock PG semantics, never mock the ledger.
  Over-mocking that would hide a constraint/trigger failure is prohibited.

## API tests (real PG behind TestClient)
| Area | Assertions |
|---|---|
| authentication | login/logout, session cookie flags, expiry, revocation, CSRF required on mutations |
| authorization | 403 on missing permission; branch/org scoping; IDOR attempts rejected |
| validation | 422 problem+json with field errors; shape only |
| status codes | 200/201/404/409/422/403/401 per contract (P0.2 D10) |
| schemas | response matches OpenAPI; snake_case fields |
| error contracts | problem+json fields type/title/status/detail/code/instance; no stack/internal leakage |
| pagination | keyset cursor stability; no duplicates/gaps across pages |
| filtering/sorting | whitelisted params only; unknown param rejected/ignored per contract |
| idempotency | same key+payload returns first result; different payload -> 409 |
| rate limiting | auth endpoints throttle per configured policy |
| concurrency headers | If-Match/version conflict -> 409 on stale draft update |

API tests assert the HTTP contract and observable persisted effects, not internal call graphs.
OpenAPI drift check (export + regenerate client) is a separate blocking CI gate.
