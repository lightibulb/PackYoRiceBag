# Phase 2 decision register

Every deferred Phase 2 decision, with a RECOMMENDED disposition. Nothing here is
ratified until the owner changes `Status` to `RATIFIED`. Recommendations are
engineering judgement, not approved business policy (P0.1 rule 26).

| ID | Decision | Recommendation | Status | Blocking impact |
|---|---|---|---|---|
| P2R-F5 | Import payload retention window | **30 days**, purge daily. Terminal rows already cleared at preview/finalize; only retryable rows age out. | PROPOSED | F5 cannot be called operationally complete until a window is ratified and scheduled. |
| P2R-F6 | Ingress body limit | Deploy `deploy/Caddyfile.example` (1 MiB) and run `scripts/verify_ingress_limit.py`. | PROPOSED | Production body-size protection UNVERIFIED until the probe passes. |
| P25-01 | Import scope: warehouse, storage_location, product_variant, party_contact, party_address, party_role | Keep **out of scope** for Phase 2. Warehouse/location import needs org command-facade widening plus ADR-025 branch semantics. | PROPOSED | None for Phase 2; revisit in Phase 3. |
| P25-02 | Create-only, per-row transactions, preview-gated | **Keep.** All-or-nothing would require rewriting accepted handlers. | PROPOSED | None. |
| P25-03 | Advisory lock on a pinned connection | **Ratify the deviation.** Session-level locks were released by delegated commits; the pinned connection is the correct design. | PROPOSED | None. |
| P25-04 | CSV-only, raw `text/csv` body | **Keep.** No multipart dependency; ingress limit required. | PROPOSED | None. |
| P25-05 | No update/overwrite/merge | **Keep.** Conflicts are reported, never silently resolved. | PROPOSED | None. |
| P25-06 | XLSX deferred | **Keep.** No verified spreadsheet dependency. | PROPOSED | None. |
| P25-07 | Synchronous execution, no cancellation | **Keep.** Interrupted jobs stay resumable. | PROPOSED | None. |
| P25-21 | Export returns typed JSON carrying `csv_text` | **Keep.** Preserves the typed 2xx contract. | PROPOSED | None. |
| P25-33 | Dual capability: import capability AND entity create capability | **Ratify.** An import must never escalate privilege. | PROPOSED | Operators must grant both deliberately. |
| P24-01 | Storage locations live in `org`, not `mdm` | **Ratify.** `mdm -> org` already exists; the reverse would be a cycle. | PROPOSED | None. |
| P24-03 | Location capacity deferred | **Keep deferred.** A capacity-unit FK would create the same cycle. | PROPOSED | None. |
| P24-04 | Warehouse type classification deferred | **Keep deferred.** Operational meaning lives on location type/purpose. | PROPOSED | None. |
| P24-05 | Reparent only childless, active nodes | **Keep.** Subtree moves are a documented extension. | PROPOSED | None. |
| P24-06 | Location deactivation strict; warehouse deactivation permissive | **Keep**, now paired with derived `effective_status` (P2R-F10). | PROPOSED | None. |
| P24-07 | Leaf types cannot be parents | **Keep.** | PROPOSED | None. |
| P23-01 | Factors `NUMERIC(24,12)` | **Ratify the deviation** from the (18,6) rate ladder: the exact maund needs 8 dp. | PROPOSED | None. |
| P23-02 | Maund org-defined, never seeded | **Ratify.** Historical derivation documented, never a code constant. | PROPOSED | Each org must record its own factor. |
| P23-05 | Litre as volume canonical | **Keep.** m3 = 1000 L exactly either way. | PROPOSED | None. |
| P22-01 | Product base unit deferred to P2.3 | **Superseded** by P2.3 `product_unit`. | PROPOSED | None. |
| P21-02/03/05/06 | Party role history, no `other`, ADR-028 no exemption, audit minimisation | **Ratify as implemented.** | PROPOSED | None. |
| ADR-025 | Branch-level authorization | **Remains UNIMPLEMENTED.** Organization-level authorization is NOT branch-level security. | OPEN | **Hard Phase 3 gate** before procurement/inventory/production/sales/finance. |

## Owner action

1. Set the retention window and schedule `scripts/purge_import_payloads.py`.
2. Deploy the ingress limit and run `scripts/verify_ingress_limit.py`.
3. Change `PROPOSED` to `RATIFIED` (or record a different decision) per row.
4. Treat ADR-025 as the entry criterion for Phase 3.
