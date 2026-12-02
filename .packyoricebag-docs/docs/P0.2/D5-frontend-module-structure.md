# D5 — Frontend Module Structure

Frontend code lives under `apps/web/src/`. The architecture separates
three concerns that must not blur:

1. **Reusable generic UI** — `components/` — knows nothing about rice,
   paddy, journals, or lots.
2. **Domain-aware feature modules** — `features/<name>/` — knows the
   domain data shapes and the workflows of that feature, uses generic
   UI from `components/`, and exposes a small public surface via
   `features/<name>/index.ts`.
3. **Page composition** — `routes/<name>/` — thin. Mounts one or more
   features into a page. Reads route params, fetches initial data,
   renders layout plus features, wires up navigation.

## Canonical layout

~~~text
apps/web/src/
├── app/
│   ├── App.tsx                        # top-level composition
│   ├── router.tsx                     # route tree
│   ├── providers.tsx                  # QueryClientProvider, AuthProvider, ThemeProvider
│   ├── error-boundary.tsx
│   └── layout.tsx                     # shell (sidebar, header, breadcrumbs)
├── routes/                            # page-level, thin
│   ├── login/
│   │   └── login-page.tsx
│   ├── dashboard/
│   │   └── dashboard-page.tsx
│   ├── weighbridge/
│   │   ├── weighbridge-ticket-page.tsx
│   │   └── weighbridge-list-page.tsx
│   ├── purchase-receipts/
│   │   ├── purchase-receipt-list-page.tsx
│   │   └── purchase-receipt-detail-page.tsx
│   ├── inventory/
│   │   ├── stock-balance-page.tsx
│   │   └── lot-detail-page.tsx
│   ├── production/
│   │   ├── batch-list-page.tsx
│   │   └── batch-detail-page.tsx
│   ├── sales/
│   ├── finance/
│   │   ├── trial-balance-page.tsx
│   │   └── journal-entry-page.tsx
│   └── admin/
├── features/                          # domain-aware feature modules
│   ├── auth/
│   │   ├── api/
│   │   │   └── auth-client.ts
│   │   ├── components/
│   │   │   ├── login-form.tsx
│   │   │   └── logout-button.tsx
│   │   ├── hooks/
│   │   │   └── use-auth.ts
│   │   └── index.ts
│   ├── weighbridge/
│   │   ├── api/
│   │   ├── components/
│   │   ├── hooks/
│   │   ├── schemas/                    # Zod form schemas (re-use contracts where possible)
│   │   └── index.ts
│   ├── purchase-receipt/
│   ├── inventory/
│   ├── production/
│   ├── sales/
│   ├── finance/
│   └── admin/
├── components/                        # generic, domain-agnostic
│   ├── ui/                            # shadcn primitives (copied in, not imported from vendor)
│   │   ├── button.tsx
│   │   ├── dialog.tsx
│   │   └── ...
│   ├── common/                        # shared composite components
│   │   ├── data-table.tsx
│   │   ├── form-field.tsx
│   │   ├── empty-state.tsx
│   │   ├── confirm-dialog.tsx
│   │   ├── money-input.tsx
│   │   └── quantity-input.tsx
│   └── layout/
│       ├── page-header.tsx
│       └── breadcrumbs.tsx
├── lib/
│   ├── api-client.ts                  # fetch wrapper, base URL, error unwrap
│   ├── auth-context.tsx               # AuthProvider and useAuth
│   ├── query-client.ts
│   ├── permissions.ts                 # client-side permission checks (UX only)
│   ├── money.ts                       # display-side Money helpers (uses packages/primitives)
│   ├── format.ts                      # date, number, currency formatting
│   └── env.ts                         # vite env access (typed)
├── styles/
│   └── globals.css
├── main.tsx
└── vite-env.d.ts
~~~

## Rules

### For `components/`

- Must not import from `features/`, `routes/`, or call any API.
- Accepts primitive props (strings, numbers, Money, Qty, callbacks).
- No business rules.
- Reusable across any feature.

If a component needs to know about a purchase receipt, it does not belong
in `components/` — it belongs in `features/purchase-receipt/components/`.

### For `features/<name>/`

- Owns its API client functions, its feature components, its hooks, and
  its form schemas.
- May import from `components/`, `lib/`, `packages/contracts`,
  `packages/primitives`.
- **May not** import from another feature directly. If two features need
  to share a component, that component promotes to `components/common/`
  or to a small shared feature in `features/shared/` (create only after
  the second use, not preemptively).
- Exposes exactly what `routes/` needs via `index.ts`.

### For `routes/<name>/`

- No business logic.
- May fetch initial data (`useQuery` inside a route is acceptable for
  page-level bootstrap, but heavy state belongs in features).
- One page component per file. Group related pages in a folder.
- Page filenames end with `-page.tsx`.

### For `lib/`

- Only cross-cutting infrastructure that is not tied to a single feature.
- `api-client.ts` is the single place that knows the base URL, session
  cookie transport, CSRF header injection, and error unwrapping.
- `permissions.ts` mirrors backend permission strings. Frontend permission
  checks gate **rendering only**; the backend is authoritative.

## What must never appear in the frontend

- Business calculations that affect stored values: moisture, katoti,
  cost allocation, journal line generation, mass balance. The frontend
  displays numbers the backend sends.
- Money arithmetic using JS `number`. Any arithmetic on monetary values
  uses `packages/primitives`' `Money`.
- Business rules in form validation. Form schemas may check presence,
  range, and cross-field consistency of the *user's input*, but must not
  re-implement a rule the backend already enforces (for example "katoti
  must be within 3 percent"). That rule lives on the backend and is
  returned as a domain error, which the UI surfaces.
- Direct `fetch` outside `lib/api-client.ts`.

## State management

- Server state: **TanStack Query**. No Redux, no Zustand for server
  state.
- UI state (dialogs, filters): local `useState` in the feature.
- Only introduce a global store (Zustand, Jotai) for genuinely
  cross-feature ephemeral state (for example an active organisation
  switcher). Add an ADR entry before doing so.
