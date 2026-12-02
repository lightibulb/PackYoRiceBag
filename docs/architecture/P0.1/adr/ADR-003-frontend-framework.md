# ADR-003: Frontend — TypeScript + React + Vite SPA
Status: Accepted
Context: internal ERP, data-dense grids/forms, no SEO, static hosting preferred, Termux dev.
Options: React+Vite; Next.js; Vue/Nuxt; SvelteKit.
Decision: React+Vite SPA; TanStack Query/Table; react-hook-form+Zod; Tailwind; OpenAPI-generated
TS client; static build served by Caddy.
Rationale: no SSR need ⇒ no Node runtime in production; user lean matches; strongest grid/form
ecosystem for ERP screens; i18n-ready for possible Urdu requirement [O].
Consequences: client bundle discipline (route splitting); contract drift caught in CI.
Risks: Urdu/RTL may demand component adjustments — validate before UI phase.
Revisit: requirement for SSR/public portal, or field demand for offline-first client.
