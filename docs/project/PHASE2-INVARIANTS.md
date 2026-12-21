# ImportRow / ImportJob invariant enforcement matrix

| Invariant | Enforced by |
|---|---|
| organization / job / row_number immutable | **DB trigger** (0029, 0030, 0031) |
| status vocabulary | **DB CHECK** (0029, 0035) |
| legal status transitions | **DB trigger** (0030, 0035) |
| `entity_id` immutable once set | **DB trigger** (0031) |
| `created` requires `entity_id` | **DB CHECK** (0029) |
| `blocked` / `failed` require `error_code` | **DB CHECK** (0029) |
| row_number >= 1, unique per job | **DB CHECK + UNIQUE** (0029) |
| child row in same organization as job | **DB composite FK** (0029) |
| job status transitions | **DB trigger** (0029, 0035) |
| abandonment expiration only from uploaded/preview_ready | **DB trigger** (0035) + application lock/recheck |
| preview before approval/execution | **DB CHECK** (0029) |
| `entity_id` exists in the right org and table | **Application only** — see below |
| `already_exists` may lack `entity_id` | **Application semantics** — the execution conflict path detects a duplicate without learning its id |
| expired job cannot become executable | **DB trigger** (terminal) + **Application** (approve/execute refuse) |
| purge eligibility re-checked under lock | **Application** (`SELECT … FOR UPDATE`) |

## Why there is no polymorphic foreign key

`entity_id` references one of seven tables depending on `job.entity_type`. A
conventional FK cannot express that. Simulating one with a seven-branch trigger
would couple the import table to every master-data table and still not provide
referential integrity on delete. The reference is therefore validated in the
application, inside the same transaction that creates the record, and made
immutable afterwards by migration 0031.

## Connection capacity (P2RES §10)

Import execution requires **two simultaneous connections**: the work Session
holds one after organization authorization, and the advisory lock owns a
dedicated physical connection. Minimum for one concurrent import is
`pool_size >= 2`; size for `2 x concurrent_imports + ordinary traffic`.
`pool_size=1, max_overflow=0` is **unsupported** and fails with a controlled
SQLAlchemy pool timeout, verified by `test_import_lock_capacity.py`.
