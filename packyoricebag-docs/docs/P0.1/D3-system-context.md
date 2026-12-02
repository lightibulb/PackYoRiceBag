# D3 — System Context Diagram

~~~mermaid
flowchart LR
  subgraph Actors["Actors"]
    Mill["Mill Operator (weighbridge, QC)"]
    Prod["Production Supervisor"]
    Acct["Accountant / Finance"]
    Sales["Sales / Dispatch"]
    Admin["Administrator"]
    Auditor["Auditor (read-only)"]
  end

  subgraph External["External Systems"]
    Bank["Bank (statements)"]
    Tax["FBR / Tax authority (integration TBD)"]
    SMS["SMS / Email provider"]
    Printer["Label / Thermal printers"]
    Storage["Object storage (off-box backups)"]
  end

  P["PackYoRiceBag ERP"]

  Mill -->|weighbridge tickets, QC results| P
  Prod -->|production batches| P
  Acct -->|journals, AP/AR, banking| P
  Sales -->|orders, deliveries| P
  Admin -->|configuration, users| P
  Auditor -->|read-only reporting| P

  P -->|emails, SMS| SMS
  P -->|weighbridge slips, invoices| Printer
  P -->|nightly backup| Storage
  P -.->|optional| Bank
  P -.->|optional, deferred| Tax
~~~

## Boundary rules

- Everything **inside** the box is owned by PackYoRiceBag. Everything outside is untrusted or optional.
- The system operates **offline-tolerant** for weighbridge and QC workflows (a ticket can be created before the network round-trip confirms; it is synchronously stored and reconciled on reconnect). All other workflows are online-first.
- No customer or supplier direct login in v1 — the system does not expose self-service portals yet.
