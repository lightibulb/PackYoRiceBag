# ADR-003 — Frontend: React plus Vite

**Status:** Proposed
**Date:** P0.1

## Context
Complex forms, data grids, printable documents (weighbridge slips, invoices), keyboard-driven workflows. Solo dev.

## Options considered
React plus Vite; Vue 3 plus Vite; SvelteKit; Angular; HTMX plus server-rendered.

## Decision
React 18 plus Vite plus TypeScript plus TanStack Query plus TanStack Table plus shadcn/ui plus React Hook Form plus Zod plus Tailwind CSS plus `react-pdf` for printable documents.

## Rationale
- Largest ecosystem for complex data grids (TanStack Table) and forms (RHF plus Zod) with shared schemas on backend.
- shadcn/ui gives a raw component surface (not a black-box component library), matching the no-generic-abstractions preference.
- Printable weighbridge slips and invoices benefit from React PDF primitives shared with server-side templates.

## Consequences
- Positive: shared Zod schemas between front and back prevent contract drift.
- Negative: bundle size larger than HTMX; must manage client state carefully.
- Neutral: no SSR (SPA served by Caddy); acceptable for internal ERP.

## Risks
- Frontend engineers over-fetching. Mitigation: TanStack Query with stale-while-revalidate defaults.

## Revisit conditions
- If a mobile weighbridge companion app is required, consider React Native (shared TS) rather than a second framework.
