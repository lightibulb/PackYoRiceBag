# PackYoRiceBag — Operator Console

The PackYoRiceBag frontend is a React + TypeScript + Vite single-page
application for the rice-mill ERP. It talks to the FastAPI backend under
`/api/v1` and covers authentication, organization/branch scoping, procurement
(contracts, purchase orders, gate entries, weighbridge, quality, receipts,
reconciliations, settlements), master data, organization/fiscal/config
administration, access control, audit, platform operations, and the Operations
assurance console (retention, backup, restore drill, D11 ingress, branch
posture).

Created by P. Aman.

## Stack

- React 19 + TypeScript + Vite 7
- TanStack Query and TanStack Table
- react-hook-form + Zod
- Tailwind CSS v4 with a custom design-token theme
- Radix UI primitives, cmdk command palette, Sonner toasts, Motion transitions,
  NumberFlow animated metrics
- Self-hosted `@fontsource-variable` fonts (Fraunces, Instrument Sans, JetBrains
  Mono) — no runtime font CDN requests

## Local development

1. Start the backend API on `http://127.0.0.1:8000` (see repository docs).
2. Install locked dependencies and start Vite:

```bash
cd frontend
npm ci
npm run dev
```

Vite proxies `/api`, `/healthz`, and `/readyz` to `http://127.0.0.1:8000`.
Override with `VITE_API_PROXY_TARGET` when the API runs elsewhere.

## Verification

```bash
npm run typecheck   # tsc --noEmit
npm run build       # typecheck + production bundle (dist/)
```

CI runs the same typecheck and production build in the `frontend` job.

## Production build and deployment

The SPA is compiled into static assets and served by Caddy; no Node runtime is
included in the production image.

- `deploy/Dockerfile.caddy` — multi-stage build (`node:24-alpine` build stage →
  `caddy:2-alpine` serving `/srv/frontend`)
- `deploy/Caddyfile` — HTTPS, 1 MiB request-body ceiling, SPA history fallback,
  `/api/*` + `/healthz` + `/readyz` reverse proxy to `app:8000`
- `docker-compose.yml` — `caddy` service builds the frontend image and is the
  only host-published ingress

Build and run the full stack from the repository root per
`docs/guides/deployment.md`.

## API contract

`openapi.json` is a snapshot of the backend OpenAPI document used to verify
route and schema alignment. The live development contract is exported by the
backend at `/openapi.json` (when docs are enabled in non-production).

## Conventions

- API calls go through `src/lib/api.ts`, which attaches the active
  organization, CSRF token, and idempotency key, and parses RFC 9457 problem
  responses into user-facing errors.
- Permission-gated UI uses `usePermissions().can(...)`; navigation and page
  actions mirror the backend permission codes.
- Status tokens, enum lists, and formatters live in `src/lib/{status,constants,format}.ts`.
- Shared UI primitives live in `src/components/ui/` and domain components in
  `src/components/common.tsx`.
