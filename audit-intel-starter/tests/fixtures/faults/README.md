# tests/fixtures/faults

Fault-injection fixtures (PLAN.md T1.4) that the connector, reconciliation
and reference-data layers (T1.5-T1.7) must fail closed against, never
silently default or guess:

- `unmapped_status.csv`: HRIS row with `emp_status: Suspended`, a value
  no synonym map in this repo resolves. Strict-mode connectors must fail
  the run, naming the value and row, not default it to active or inactive.
- `ambiguous_identity.csv`: two HRIS rows sharing `emp_id: E5002`. Identity
  matching must fail closed on the ambiguity rather than picking either
  arbitrarily.
- `control_total_mismatch/`: a 2-row ERP extract (`p1.csv`) against a
  `control_totals.json` independently reporting `5`. Reconciliation must
  fail, naming the mismatch, not silently proceed with the extract count.
- `stale_register.csv` + `.meta.yaml`: approval metadata whose
  `effective_through` (2025-01-14) is before a 2026 `as_of_date`. Also
  covered directly by `tests/test_config_schema.py` via the copy at
  `tests/fixtures/reference_data/`; this copy exists so every fault type
  PLAN.md T1.4 names has one file living under this folder too.
- `malformed_date.csv`: HRIS row with `hire_dt: 06/01/2020` (not ISO
  8601). Date parsing must fail the run rather than guessing a format.

None of this is wired to an assertion of "fails closed" yet -- that
requires the connector (T1.5) and reconciliation (T1.7) components these
fixtures are written against. `tests/test_fault_fixtures.py` only checks
the fixtures themselves are present and contain the poison value each is
named for; `docs/audit/test-program.md` steps 9, 10 and 18 are where
"fails closed" actually gets tested, once those components exist.
