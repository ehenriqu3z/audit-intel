# tests/fixtures/faults

Fault-injection fixtures (PLAN.md T1.4, T1.7) that the connector,
matching, reconciliation and reference-data layers must fail closed
against, never silently default or guess:

- `unmapped_status.csv`: HRIS row with `emp_status: Suspended`, a value
  no synonym map in this repo resolves. Strict-mode connectors fail the
  run, naming the value and row, not default it to active or inactive.
  Proven by `tests/test_connectors.py::test_unmapped_status_fixture_fails_closed`.
- `ambiguous_identity.csv`: two HRIS rows sharing `emp_id: E5002`. Identity
  matching fails closed on the ambiguity rather than picking either
  arbitrarily. Proven by
  `tests/test_matching.py::test_ambiguous_identity_fixture_fails_closed`.
- `control_total_mismatch/`: a 2-row ERP extract (`p1.csv`) against a
  `control_totals.json` independently reporting `5`. Reconciliation fails
  at the `control_total_vs_raw_count` hop. Proven by
  `tests/test_reconcile.py::test_control_total_mismatch_fixture_fails_closed`.
- `dropped_row/raw.csv`: a normal, valid 5-row HRIS extract. "Dropping" a
  row is simulated in the reconciliation test (a snapshot of only 4 of
  its 5 records), which fails at the `raw_count_vs_snapshot_rows` hop.
  Proven by `tests/test_reconcile.py::test_dropped_row_fixture_fails_closed`.
- `stale_register.csv` + `.meta.yaml`: approval metadata whose
  `effective_through` (2025-01-14) is before a 2026 `as_of_date`. Also
  covered directly by `tests/test_config_schema.py` via the copy at
  `tests/fixtures/reference_data/`; this copy exists so every fault type
  PLAN.md T1.4 names has one file living under this folder too.
- `malformed_date.csv`: HRIS row with `hire_dt: 06/01/2020` (not ISO
  8601). Date parsing fails the run rather than guessing a format.
  Proven by `tests/test_connectors.py::test_malformed_date_fixture_fails_closed`.

`tests/test_fault_fixtures.py` only checks each fixture is present and
contains the poison value (or row count) it's named for; the "fails
closed" proof itself lives next to the component each fixture targets, as
noted above.
