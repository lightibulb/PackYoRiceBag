# D4. Data Type and Naming Standards

## Identifiers
Internal PKs: UUID (app-generated UUIDv7) for all entities per P0.1 rule 7. UUIDv7 gives time-ordered
index locality and app-side generation; 16-byte overhead accepted. BIGINT identity rejected for
consistency (no distributed generation, no public exposure). Human document numbers are SEPARATE
from PKs: allocated by platform NumberSeries under advisory transaction lock at posting time, in the
same transaction as the posting. Committed postings are gapless within a series; failed postings do
not consume numbers. Tax invoice continuity rules [O R-05]. Document numbers are NEVER auth credentials.

## Canonical types
| Concept | Type | Notes |
|---|---|---|
| money (posted/stored) | NUMERIC(18,2) | PKR; never float4/float8 |
| unit prices/rates | NUMERIC(18,6) | intermediate precision |
| exchange rates | NUMERIC(18,6) | FX engine deferred [O R-22] |
| quantities/weights | NUMERIC(18,3) | kg base; explicit UoM column |
| percentages/ratios | NUMERIC(18,6) | Decimal fractions; never binary percent |
| date-only business | DATE | fiscal date, invoice date |
| timestamps | TIMESTAMPTZ | stored UTC; display Asia/Karachi |
| durations | BIGINT seconds | machine elapsed; INTERVAL only if business-needed |
| identifiers | UUID | app UUIDv7 |
| text | TEXT | CHECK length where validated; no arbitrary VARCHAR |
| boolean | BOOLEAN NOT NULL | no 0/1 integers |
| enums | TEXT + CHECK or lookup FK | no native PG ENUM initially (ALTER TYPE pain) |
| structured config | JSONB | policy payloads; not hot-path queried |

## Precision ladder (P0.2 D9)
1. Storage precision: as above.
2. Calculation precision: Python Decimal context 28; no intermediate quantize except defined boundaries.
3. Accounting posting precision: journal lines always NUMERIC(18,2); quantize at posting.
4. Display precision: frontend formatting only; never mutates posted values.

Rounding: mechanics in platform money/quantity (mode/scale params); commercial VALUES are config [O R-21].
Line totals quantized at document line computation; journal lines at posting; allocation remainders
assigned deterministically (largest-remainder to a defined line). Rounding differences post to a
dedicated rounding account via finance PostingRule; never hidden in totals. Pre-round values retained
in document computation trace for explainability (not in journal).

## Timezone conventions
- DATE: business date-only (fiscal date, invoice date) in org local calendar (Asia/Karachi default).
- TIMESTAMPTZ: actual event instant, stored UTC.
- Local operational timestamp: derived from UTC + org timezone for display/reports.
- User-facing display: frontend converts; never store naive local timestamps.
Cite: PG 17 date/time types and time zones.

## Naming conventions
| Object | Convention | Example |
|---|---|---|
| schema | module name | inventory |
| table | singular snake_case | stock_movement |
| column | snake_case | on_hand_qty |
| PK | id | id |
| FK column | <entity>_id | lot_id |
| FK constraint | fk_<table>_<ref> | fk_movement_lot |
| unique | uq_<table>_<cols> | uq_journal_source_kind |
| check | ck_<table>_<rule> | ck_journal_line_debit_credit |
| index | ix_<table>_<cols> | ix_movement_balance_key |
| number_series (logical) | ns_<org>_<branch>_<type>_<year> | ns_default_sales_invoice_2026 |
| view | vw_<purpose> | vw_stock_on_hand |
| materialized view | mvw_<purpose> | mvw_trial_balance |
| trigger | tg_<table>_<rule> | tg_journal_line_posted_immutable |
| function | fn_<purpose> | fn_check_journal_balance |
| migration | <rev>_<slug>.py | a1b2c3_add_stock_balance.py |
