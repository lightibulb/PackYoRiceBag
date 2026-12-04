# ADR-018: UUIDv7 Generation Without a Third-Party Dependency

Status: Accepted (owner approved decision D-04 on 2026-12-03)
Date: 2026-12-04
Relates to: P0.3 ADR-DB-003 (Accepted, UUIDv7 PKs), ADR-017 (Accepted, Python range),
ADR-P0F1-001 (Proposed, uuid6).

## Context
DB-003 requires application-generated UUIDv7. ADR-P0F1-001 proposed the uuid6 library but
remains Proposed with nine unmet verification items (P0.F.2/03). ADR-017 accepted a
Python range of >=3.12,<3.15; Python 3.14 provides stdlib uuid.uuid7(), Python 3.12 does not.

## Decision
platform/ids.py exposes uuid7() and is the ONLY identifier generator.
- Use stdlib uuid.uuid7() when available.
- Otherwise use a project-owned RFC 9562 version-7 fallback (48-bit millisecond timestamp,
  version nibble 7, random payload, variant bits 10).
- No uuid6 dependency is added.

## Consequences
- ADR-P0F1-001 Option C is realised; that ADR stays Proposed and is NOT marked Accepted.
- The fallback is not monotonic within a millisecond. Ordering inside one millisecond is
  not guaranteed and MUST NOT be relied on for correctness.
- Only platform/ids.py may generate identifiers.

## Verification still required
Unit tests assert version 7 and uniqueness. Cross-interpreter behaviour (3.12 and 3.14)
must be proven in CI before release.
