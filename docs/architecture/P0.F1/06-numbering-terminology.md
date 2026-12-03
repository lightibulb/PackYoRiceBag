# P0.F.1 Task G - NumberSeries vs PostgreSQL SEQUENCE (T-03)

NumberSeries = application-level logical numbering config; transactional counter
allocation (advisory xact lock + UPDATE counter row + write doc number in ONE txn);
gapless-on-commit; rollback-safe. NOT a DB SEQUENCE object.

PostgreSQL SEQUENCE = non-transactional nextval(); gaps on rollback; UNSUITABLE for
official gapless-on-commit numbering. Acceptable only for internal non-business
counters (audit/outbox/job ids) where gaps are harmless.

Naming corrected: seq_invoice_2026 -> ns_default_sales_invoice_2026. seq_ prefix
reserved for internal PG SEQUENCE objects only. Business numbering policy unchanged.
Tax continuity rules remain [O R-05].
