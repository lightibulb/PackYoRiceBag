# D12. Alembic Migration Framework (approved P0.1 ADR-011)

## Framework
Single migration history (one DB). Revision ids hex; down_revision dependencies linear unless
explicit branch merge. Migration naming: <rev>_<slug>.py. Autogenerate ALWAYS hand-reviewed:
it misses triggers, functions, partial/expression indexes, constraint nuances, schema grants [V:
Alembic Autogenerate Limitations]. Triggers/functions/constraints ship with proof tests.

## Lifecycle
- Development: apply to local PG; test upgrade + downgrade (if reversible).
- CI: alembic upgrade head on empty DB; drift check; data migration tests on seeded clone.
- Staging: restore prod clone; apply; run invariant suite; verify.
- Production: backup immediately before migrate -> migrate -> app swap. NO application startup
  auto-migrate (especially not destructive). Migration role separate from runtime role.

## Downgrade policy
Schema-only additive changes may have tested downgrades. Data migrations generally irreversible;
no destructive downgrade in production. If a migration cannot be safely reversed, document it as
irreversible and require backup checkpoint. Do not assume every migration is reversible.

## Safe migration practices (expand-and-contract)
| Change | Strategy |
|---|---|
| add non-null column | add nullable -> backfill batches -> add CHECK NOT VALID -> VALIDATE -> SET NOT NULL (PG can skip scan using valid CHECK) |
| add FK to large table | ADD CONSTRAINT NOT VALID -> VALIDATE CONSTRAINT (shorter lock) [V: PG ALTER TABLE] |
| add index | CONCURRENTLY build (cannot run inside txn block; Alembic autocommit block) [V: PG CREATE INDEX] |
| rename column | expand: add new -> backfill -> dual-write -> switch reads -> contract drop old |
| split column | expand-contract; backfill; switch; drop |
| change type | add new column -> backfill -> switch -> drop old |
| replace enum values | TEXT+CHECK avoids ALTER TYPE; drop/recreate CHECK NOT VALID |
| backfill data | batched, idempotent, resumable; never one giant txn |
| remove obsolete field | contract phase after all readers/writers gone |

Old/new app coexistence: expand first; deploy app writing both; backfill; switch reads; contract later.
Non-transactional operations (CONCURRENTLY index) need documented manual cleanup if interrupted.
Cite: Alembic Transactional DDL / autocommit; PG ALTER TABLE NOT VALID/VALIDATE.

## Data migration vs seed
Schema migrations change structure. Historical data migrations transform existing data (batched,
idempotent). Reference data (COA template, UoM, categories) loaded by explicit command. Demo/dev
fixtures separate; never in prod. Production initialization is explicit, audited, never auto-run.
