# Sample master data

All data in this directory is synthetic demo data. Names, references, and
registration numbers are fictional and are intended only for local or staging
demonstrations.

## `parties.csv`

A 40-row party import file (20 organizations and 20 individual growers) built
for the MDM CSV import workflow.

1. Open **Master data -> Imports & data exchange -> Upload CSV**.
2. Choose entity type **Parties** and upload `parties.csv`.
3. Preview, approve, and execute the import.

The file is idempotent on `external_ref`; re-importing reports existing records
instead of creating duplicates. Party roles, contacts, and addresses are not
part of this import template and can be added in the UI after import.
