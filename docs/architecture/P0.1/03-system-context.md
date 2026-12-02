# D3. System Context Diagram

Solid = in scope for initial phases. Dashed = future integration, interface reserved, NOT built now.
Weighbridge indicator hardware protocol and tax-portal integration are [O] items (file 15).

```mermaid
flowchart LR
  OWNER["Owner / Mill Manager"]
  ACC["Accountant"]
  WH["Storekeeper / Warehouse Keeper"]
  WB["Weighbridge Operator"]
  QC["Quality Inspector"]
  PRD["Production Supervisor"]
  SAL["Sales / Dispatch Officer"]
  SUP["Supplier - farmer, arhti, dealer"]
  CUS["Customer - broker, wholesaler, exporter"]
  BANK["Bank / Cash counter"]
  SYS["PackYoRiceBag ERP - modular monolith"]
  TAXP["Tax authority portal - future"]
  IND["Weighbridge indicator - serial bridge - future"]
  MSG["SMS / WhatsApp gateway - future"]
  BKP["Encrypted offsite backup storage"]

  OWNER --> SYS
  ACC --> SYS
  WH --> SYS
  WB --> SYS
  QC --> SYS
  PRD --> SYS
  SAL --> SYS
  SUP -. "delivery, contract, settlement" .-> SYS
  CUS -. "order, dispatch, receipt of goods" .-> SYS
  SYS -. "payment instructions, reconciliation" .-> BANK
  SYS -. "export filings" .-> TAXP
  IND -. "weight capture" .-> SYS
  SYS -. "alerts, documents" .-> MSG
  SYS --> BKP
```

Notes:
- Suppliers/customers have no portal in initial scope; staff enter documents on their behalf.
- Party-facing documents (weighbridge slips, invoices, settlement statements) are printed/PDF exports.
- All external integrations sit behind module-owned ports; none may write ledgers directly.
