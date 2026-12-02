# D15. Backup and Recovery Specification

## Initial strategy (low-cost, realistic)
- Nightly pg_dump (custom format) of the whole DB + file-volume tar.
- Encrypt before leaving host (age/gpg); offsite via rclone to cheap object storage [A: $1-2/mo].
- Retention: 14 daily / 8 weekly / 12 monthly [A].
- Backup verification: automated restore to scratch instance + run invariant checks (journal balance,
  ledger/balance reconciliation, migration head check).
- WAL archiving: phase 2 if RPO target tightens; initial RPO <=24h [A]. PITR requires base backup +
  continuous WAL; cost/complexity higher. Cite: PG 17 Continuous Archiving and PITR.

## Targets (provisional)
| Metric | Phase 1 | Phase 2 target | Cost implication |
|---|---|---|---|
| RPO | <=24h (nightly dump) | <=15min (WAL) | phase 2 needs WAL storage + monitoring |
| RTO | <=4h single-host rebuild | <=1h | more automation/host spare |
| restore drill | quarterly | quarterly | time cost, mandatory |

A backup never restored is NOT a verified recovery strategy. Restore runbook lives in docs/guides/
backup-recovery.md (P0.2 D11). Failed migration recovery: backup before migrate; transactional DDL
rolls back on failure [V: PG DDL in transactions]; non-transactional ops (CONCURRENTLY index) need
documented manual cleanup. Corruption response: stop writes, preserve evidence, restore from verified
backup, run invariant suite before reopening.

## Operational safety
- Backup immediately before every production migration.
- Restore drill on scratch instance quarterly; record results in STATUS/HANDOFF.
- Offsite copies access-controlled; encryption keys stored separately from backups.
- Monitor backup success/failure; alert on missed nightly backup.
