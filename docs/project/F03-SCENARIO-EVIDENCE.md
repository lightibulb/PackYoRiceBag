# F03 scenario evidence mapping

Honest mapping. Sequential tests are **not** described as races.

| Scenario | Actual test | Concurrency exercised | Ordering |
|---|---|---|---|
| A — purge vs approval | `test_retention_race_scenarios.py::test_purge_racing_approval_never_yields_executable_expired_job` | barrier race | both |
| B — approval first, purge skips | `test_retention_race_scenarios.py::test_scenario_b_approval_first_then_purge_skips` | **sequential** | approval → purge |
| C — purge vs **approval** | `test_retention_race_scenarios.py::test_scenario_c_purge_and_approval_contend` | barrier race | both |
| C′ — purge vs **execution** | `test_retention_execution_race.py::test_race_purge_and_execution_barrier` | barrier race | both |
| C′ ordering 1 | `test_retention_execution_race.py::test_ordering_purge_first_then_execution_is_refused` | **sequential** | purge → execute |
| C′ ordering 2 | `test_retention_execution_race.py::test_ordering_execution_first_then_purge_spares_created_rows` | **sequential** | execute → purge |
| D — two purge workers | `test_retention_concurrency.py::test_two_simultaneous_purges_are_serialized` | barrier race | both |
| E — becomes ineligible under lock | `test_retention_race_scenarios.py::test_scenario_e_job_becomes_ineligible_while_purge_waits` | lock-wait observed via `pg_stat_activity` | holder → purger |

## Why purge and execution genuinely contend

`failed` and `completed_with_errors` are members of **both**
`PURGEABLE_JOB_STATUSES` and `EXECUTABLE_FROM`. A retryable job is therefore
simultaneously purge-eligible and executable.

- **Execution wins:** it sets `processing`, which is not purge-eligible; purge
  re-reads under the parent lock and skips.
- **Purge wins:** rows are marked `mdm.import_payload_expired`; execution's
  expired-row guard then refuses the job.

The previous `test_scenario_c_purge_and_execution_contend` called
`handle_approve_import`. It was renamed, not deleted, and the real execution race
was added separately.

## Lock order (unchanged)

`org.organization FOR SHARE` → advisory lock (execution only, pinned physical
connection) → `mdm.import_job FOR UPDATE` → `mdm.import_row`.
