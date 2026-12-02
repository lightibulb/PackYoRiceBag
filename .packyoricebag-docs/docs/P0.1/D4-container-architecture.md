# D4 — Container and Component Architecture

~~~mermaid
flowchart TB
  subgraph Browser["Browser"]
    SPA["React SPA (Vite build, static)"]
  end

  subgraph Server["Application host (single VPS or container host)"]
    Caddy["Caddy (TLS, reverse proxy, static)"]
    API["API process (Fastify + TS, modular monolith)"]
    Worker["Worker process (pg-boss drain, scheduled recon, exports)"]
    PG["PostgreSQL 16 (ledgers, balances, outbox, sessions, pg-boss jobs)"]
    FS["Local FS (uploads, generated PDFs)"]
  end

  subgraph Modules["API process — bounded contexts (in-proc)"]
    M1["IAM"]
    M2["Org & Admin"]
    M3["Master Data"]
    M4["Procurement"]
    M5["Weighbridge & QC"]
    M6["Inventory & Warehousing"]
    M7["Production & Processing"]
    M8["Cost Accounting"]
    M9["Sales & Distribution"]
    M10["Financial Accounting"]
    M11["Tax & Compliance"]
    M12["Reporting & Analytics"]
    M13["Document Mgmt"]
    M14["Notifications & Workflow"]
  end

  SPA -->|HTTPS| Caddy
  Caddy -->|/api/*| API
  Caddy -->|/*| SPA
  API --> PG
  API --> FS
  Worker --> PG
  Worker --> FS

  API --- M1
  API --- M2
  API --- M3
  API --- M4
  API --- M5
  API --- M6
  API --- M7
  API --- M8
  API --- M9
  API --- M10
  API --- M11
  API --- M12
  API --- M13
  API --- M14
~~~

## Process responsibilities

- **API process** — synchronous request handling. Owns domain logic, application services, and transactional boundaries. Enqueues outbox messages for side-effects.
- **Worker process** — drains outbox, dispatches to local handlers (email, PDF generation, scheduled reconciliation, period-close helpers). Same container image, different entrypoint: `node dist/worker.js`.
- **PostgreSQL** — single instance, single logical database. Transactional outbox and pg-boss share the instance. Not partitioned in v1.
- **Local FS** — content-addressed blob store behind the `BlobStore` port.

## Rules

1. The SPA has **no direct DB access**. All access goes through the API.
2. Bounded contexts **do not share tables** except through explicitly-owned read models (materialised views) managed by Reporting.
3. The worker **never** performs writes that violate an invariant enforced only inside the API process. Any invariant the worker might violate must be enforced inside the same database (constraints, deferred triggers) or by an idempotent transactional handler.
