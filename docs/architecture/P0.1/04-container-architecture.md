# D4. Container / Component Architecture

One deployable app, one worker, one database. Module dependencies are listed in D5;
arrows here are deployment-level data flows, not module coupling.

```mermaid
flowchart TB
  SPA["React SPA - static build served by Caddy"]
  CADDY["Caddy - TLS termination, static files, reverse proxy"]
  subgraph APP["FastAPI application - modular monolith"]
    IAM["iam"]
    ORG["org"]
    MDM["mdm - master data"]
    PROC["procurement"]
    WQC["weighqc - weighbridge and quality"]
    INV["inventory"]
    PRD["production"]
    CST["costing"]
    SAL["sales"]
    FIN["finance"]
    TAX["tax"]
    DOC["documents"]
    WFL["workflow - approvals and notifications"]
    RPT["reporting - read only"]
    PLAT["platform kernel - audit, outbox, jobs, idempotency, numbering"]
  end
  WORKER["Worker process - outbox dispatcher, job runner, scheduler"]
  PG[("PostgreSQL - schema per module, ledgers, balances, outbox, jobs, sessions")]
  FS[("File volume - content-addressed attachments")]
  OBS["Error tracking / uptime monitor - external"]

  SPA --> CADDY
  CADDY --> APP
  APP --> PG
  APP --> FS
  WORKER --> PG
  WORKER --> FS
  APP -. "errors, health" .-> OBS
  WORKER -. "errors" .-> OBS
```

Rules [R]:
- The worker imports the SAME codebase and module services; it never bypasses module APIs.
- `reporting` reads via designated read-only views/query services; it owns no operational tables.
- Platform kernel provides: audit writer, outbox, job queue, idempotency store, number series,
  settings mechanism, shared value objects (Money, Quantity, UoM). It contains no business rules.
- Every module maps to its own PostgreSQL schema namespace (logical fence; writes only by owner).
