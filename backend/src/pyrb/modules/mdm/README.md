# mdm module charter (P2.1)

Profile: lean (application + infrastructure + api; no domain layer, P0.2 D4).
Schema: `mdm`. Owns: Party, PartyRole, PartyContact, PartyAddress.
Depends on: iam facade (authorization + require_active_organization, which wraps
the org locking read — ADR-026/028 practice, same as fiscal/config).
Must never modify: any ledger, stock, money, iam/org/fiscal/config rows.

## Public interface (ADR-026 lazy facade)
- `get_party(session, party_id, org_id) -> PartyView | None`
- `has_active_role(session, org_id, party_id, role_code) -> bool`
- DTOs: PartyView, PartyRoleView, PartyContactView, PartyAddressView, DuplicateWarning
- `ROLE_CODES`; errors PartyNotFoundError, PartyInactiveError
- HTTP wiring: `pyrb.modules.mdm.api.router`

## Identity vs type vs roles vs status
Separate models. party_type (individual|organization) is IMMUTABLE (trigger).
Business roles are a controlled catalogue (customer, supplier, farmer, broker
[= arthi], transporter, service_provider) — NOT authorization roles. No `other`:
extension = code catalogue change + new migration. One row per (party, role)
ever; assign = create-or-reactivate; deactivate = soft stamp; full transition
history lives in the append-only audit trail.

## Lifecycle
Party active <-> inactive, idempotent (no-op => no audit). No delete path.
Deactivation does NOT cascade; effective usability = party active AND child
active. Reactivation preserves deactivated_at (history). Child mutations
require an ACTIVE party (mdm.party_inactive). ALL mdm writes require an active
organization (ADR-028; no exemption invented — deactivation is not security
revocation). Reads allowed on inactive orgs.

## Contacts / addresses
At most one primary ACTIVE child per party: partial unique index + CHECK,
maintained under the party row lock with demote -> FLUSH -> promote ordering
(SQLAlchemy emits INSERTs before UPDATEs; staging alone would violate the
partial unique index). First active child auto-primary; deactivating a primary
clears the flag; reactivation does not restore it; no auto-promotion.
Phone: E.164-shaped after separator removal (no country assumption, no new
dependency). Email: pragmatic structural check, not full RFC 5322. Country:
ISO-3166-1 alpha-2 FORMAT only; registry membership NOT claimed. No uniqueness
on names/phones/emails — duplicate detection is ADVISORY warnings only.
Hard uniqueness: external_ref per org (partial unique; P2.5 import key).

## Concurrency (ADR-009 pattern)
org.organization FOR SHARE -> mdm.party FOR UPDATE (populate_existing) ->
child FOR UPDATE. Single-table keyed locks; post-lock re-checks; one commit
per command; audit staged in the same transaction (recorder never flushes).

## Error codes
| Code | HTTP |
|---|---|
| mdm.party_not_found / mdm.party_role_not_found / mdm.party_contact_not_found / mdm.party_address_not_found | 404 |
| mdm.party_invalid / mdm.contact_invalid / mdm.address_invalid | 422 |
| mdm.role_invalid | 400 |
| mdm.party_conflict / mdm.role_conflict / mdm.party_inactive | 409 |

## Audit
14 `mdm.*` actions, category `business`. Contact/address metadata carries
field NAMES + ids + structural flags only — never phone/email/name/address
values. Reads unaudited (P1.4 policy). `"phone"` added to platform redaction
substrings as defense in depth.

## Known gaps (recorded)
Offset pagination + org-bounded ILIKE substring search (no pg_trgm; P21-09).
Last-writer-wins party updates under row lock (no If-Match; P21-10).
Command handlers return ORM rows; routes convert via queries (P15-12 debt).
Existing deployments must re-run role provisioning + org-admin bootstrap
(P21-07); migration grants nothing.
