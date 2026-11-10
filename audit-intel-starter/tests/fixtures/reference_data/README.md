# tests/fixtures/reference_data

Reference-data fixtures used by `tests/test_config_schema.py` to prove
reference-data governance fails closed:

- `stale_register.csv` + `.meta.yaml`: valid metadata, but
  `effective_through` is before the `as_of_date` the test uses.
- `no_metadata_register.csv`: no `.meta.yaml` sidecar at all.
