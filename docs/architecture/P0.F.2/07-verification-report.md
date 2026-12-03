# P0.F.2 Verification Report

Generated: Thu Dec  3 09:29:16 PKT 2026
Checks failed: 3

## Second-pass review checklist
- [ ] journal trigger cases complete (INSERT/UPDATE/DELETE/status/DELETE entry/TRUNCATE/moves)
- [ ] PostgreSQL semantics cited and defensible
- [ ] decision statuses consistent (DB-001 Accepted; UUIDv7 Proposed; ADR-009/013 Proposed)
- [ ] no planned feature described as implemented
- [ ] no business-policy value validated
- [ ] relative links/filenames correct
- [ ] manifests match files

## Remaining stale-term scan

/storage/emulated/0/projects/pyrb/docs/architecture/P0.1/02-technology-matrix.md:14:| Database | PostgreSQL 16 or 17 | MySQL/MariaDB; SQLite | Deferrable constraint triggers (journal balance), row locks + SKIP LOCKED (queue, reservations), partial/expression indexes, NUMERIC, mature JSONB. MySQL lacks deferrable constraints; SQLite single-writer is unfit for concurrent ERP. | Heavier than SQLite; needs backup discipline. | 1 instance; 1–2 GB RAM budget [A]; runs natively in Termux | Pin 16 vs 17 to match production host; identical major version dev/CI/prod |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.1/02-technology-matrix.md:27:Python 3.12 + FastAPI (sync) + SQLAlchemy 2.0 + Alembic + PostgreSQL 16/17 +
/storage/emulated/0/projects/pyrb/docs/architecture/P0.1/adr/ADR-004-database.md:5:Options: PostgreSQL 16/17; MySQL/MariaDB; SQLite.
/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/20-final-verdict.md:15:| DB-001 | PG version + extensions | Proposed (pin pending) |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/17-database-adrs.md:6:Status: Accepted (pin pending host confirmation).
/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/01-decision-extraction.md:7:| P0.1 ADR-004 | PostgreSQL 16 or 17 | Accepted | pin one major before P0.4; dev/CI/prod match |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.4/01-decision-extraction.md:7:| P0.1 ADR-004 / P0.3 DB-001 | PostgreSQL 17 target, 16 fallback; pin pending | RESOLVED: PG 17 (P0.F.1) | CI PG service MUST match pinned major exactly |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.F/01-closure-resolutions.md:112:PostgreSQL 16 is a fallback ONLY via an explicit superseding ADR if the chosen host cannot provide 17.
/storage/emulated/0/projects/pyrb/docs/architecture/P0.F/02-traceability-matrix.md:16:and P0.4 QA-001..006, QA-008 remain unchanged. DB-001 moves from Proposed to Accepted strictly
/storage/emulated/0/projects/pyrb/docs/architecture/P0.F1/03-postgresql-17-propagation.md:4:range. ADR-DB-001 moves Proposed -> Accepted. Host profile ADR-013 stays Proposed
/storage/emulated/0/projects/pyrb/docs/architecture/P0.F1/03-postgresql-17-propagation.md:7:Stale "16 fallback / pin pending / DB-001 Proposed" language corrected in:
/storage/emulated/0/projects/pyrb/docs/architecture/P0.F1/06-numbering-terminology.md:11:Naming corrected: seq_invoice_2026 -> ns_default_sales_invoice_2026. seq_ prefix
/storage/emulated/0/projects/pyrb/docs/architecture/P0.F.2/02-postgresql-17-consistency.md:9:/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/20-final-verdict.md:15:| DB-001 | PG version + extensions | Proposed (pin pending) |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.F.2/02-postgresql-17-consistency.md:10:/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/17-database-adrs.md:6:Status: Accepted (pin pending host confirmation).
/storage/emulated/0/projects/pyrb/docs/architecture/P0.F.2/02-postgresql-17-consistency.md:11:/storage/emulated/0/projects/pyrb/docs/architecture/P0.3/01-decision-extraction.md:7:| P0.1 ADR-004 | PostgreSQL 16 or 17 | Accepted | pin one major before P0.4; dev/CI/prod match |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.F.2/02-postgresql-17-consistency.md:13:/storage/emulated/0/projects/pyrb/docs/architecture/P0.4/01-decision-extraction.md:7:| P0.1 ADR-004 / P0.3 DB-001 | PostgreSQL 17 target, 16 fallback; pin pending | RESOLVED: PG 17 (P0.F.1) | CI PG service MUST match pinned major exactly |
/storage/emulated/0/projects/pyrb/docs/architecture/P0.2/01-p01-decision-extraction.md:11:| Database | PostgreSQL 16 or 17 (pin pending) | 004 Accepted | single Alembic history; schema-per-module; real-PG tests |
    none
