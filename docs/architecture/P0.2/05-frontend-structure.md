# D5. Frontend Module Structure

Stack fixed by ADR-003. Client tooling [R, consistent with ADR-003/006]: openapi-typescript
(types) + openapi-fetch (light client). Heavier generators rejected (runtime weight, no need).

## Three component classes
| Class | Location | May import | Never contains |
|---|---|---|---|
| Generic UI | src/components | React, lib, styles | domain types, API calls, business formulas, permission strings |
| Feature component | features/<f>/components | own hooks, api types, generic UI | authoritative calculations; cross-feature internals |
| Page | features/<f>/pages | feature components, hooks, layouts | any business logic; direct fetch |

Pages compose; features display/collect; BACKEND decides money, stock, costing, permissions.
Client previews must be labeled estimated and re-validated server-side; never authoritative.

## State
Server state: TanStack Query only. UI state: useState/useReducer local. Session/permissions:
src/auth context (from session endpoint, never inferred). No Redux/Zustand initially (no need).

## Forms/validation
RHF+Zod mirror API request SHAPES only; never encode business policy. Mutations go through
api/client.ts (Idempotency-Key for stock/money commands; uniform problem+json handling).

## Authorization-aware UI
<Can permission="finance:post" branch={b}> hides actions; backend re-checks ALWAYS. Hiding a
button is UX, not security. Negative-auth tests live in backend.

## Errors
app/error-boundary.tsx catches render crashes -> friendly screen + tracker. API problem+json ->
typed error -> toast/inline by code namespace. Never render raw server detail; map by code.

## Display
lib/format.ts: Money/Quantity DISPLAY formatting (locale-aware, PKR default). Display rounding
is presentation only; posted values shown as-is. i18n: copy in-feature initially; Urdu/RTL is
[O R-17]; no i18n library until validated.

## Testing
Co-located *.test.tsx (Vitest+RTL); setup frontend/tests. Generated client not unit-tested;
hooks/forms tested. E2E at root e2e/, CI only (Playwright browsers unavailable in Termux [V]).
