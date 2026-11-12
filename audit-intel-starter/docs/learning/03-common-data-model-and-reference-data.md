# 03 - Common Data Model and Reference Data

## What we built

Four pydantic v2 models — `Identity`, `Account`, `Entitlement`, and the
larger `ControlConfig` — plus a small reference-data governance module.
`Identity` and `Account` use `Literal` types for their canonical status
fields (`"active" | "terminated" | "leave_of_absence"`,
`"active" | "inactive"`), so an unrecognized value raises automatically
rather than needing a hand-written check. `ControlConfig` composes
`PopulationConfig` (one per source system, with `ScopingFilter`s that must
each carry a non-blank rationale) and `ReferenceDataPaths`, and validates
that the rule pack is known and the review window doesn't end before
`as_of_date`. Separately, `model/reference_data.py` loads a
`<name>.meta.yaml` sidecar for each reference-data CSV and checks it's
still in force (`effective_through >= as_of_date`). We also wrote the
sample `config/controls/uar_quarterly.yaml`, four illustrative reference
files with real approval sidecars, and `tests/test_config_schema.py` /
`tests/test_model.py` proving all of the above, including five rejection
cases.

## Why it matters for audit

This is the schema that makes **IPE completeness and accuracy** testable
instead of aspirational. A `Literal["active", "terminated", ...]` field
isn't just type safety — it's a structural guarantee that CLAUDE.md rule 8
("system-specific detail lives in config, not code") actually holds: the
model only speaks in canonical values, so a new HRIS's status codes get
resolved in a mapping file (T1.5), never in a conditional buried in engine
code. `ReferenceDataMetadata` makes "reference data governance" (control
narrative's closing bullet) a real, tested check rather than a policy
statement: a service-account register whose approval lapsed last quarter
*cannot* be loaded for this quarter's run without raising.

## Key concepts

- **Literal types as fail-closed validation**: pydantic rejects any value
  outside a `Literal`'s set automatically. This is CLAUDE.md rule 6 ("fail
  closed... never fall back silently to a default") implemented at the
  schema layer, before a single line of rule logic exists.
- **Config schema vs. reference-data governance are different kinds of
  check.** `ControlConfig` validation is pure — no file I/O, just "is this
  YAML shaped correctly." Reference-data governance needs to open a
  sidecar file and compare a date to `as_of_date`, so it's a separate
  function (`load_reference_data_metadata` + `ensure_reference_data_effective`)
  called explicitly, not a pydantic validator hidden inside model
  construction. Keeping I/O out of model validators keeps the model
  testable without a filesystem.
- **A sidecar metadata file, not a header row in the CSV.** `<name>.csv` +
  `<name>.meta.yaml` keeps the approval record intact even when T1.4
  regenerates the data file itself — you don't want to re-type or risk
  losing a governance record every time a CSV is regenerated.
- **`approved_by` is a role, not a name.** "IT Security Manager", not a
  person. Reference-data approval is a control responsibility tied to a
  role; it also keeps every file in this repo free of anything that could
  look like a real person's identity, per CLAUDE.md rule 3.

## Try it yourself

```powershell
.\.venv\python.exe -m pytest -q tests\test_model.py tests\test_config_schema.py -v
```

Then deliberately break something: open
`config/reference/service_account_register.meta.yaml`, set
`effective_through: "2025-01-01"`, and re-run
`test_reference_data_with_full_approval_metadata_is_accepted` — watch it
fail with "reference data is stale," then put the date back. Also try
`python -c "from auditintel.model import Identity; Identity(identity_id='X', status='bogus', hire_date='2020-01-01', department='IT', worker_type='employee')"`
from `.venv\python.exe` and read the pydantic error.

## What an auditor would ask

- *"What stops someone from using last year's service-account register
  without anyone noticing?"* Answered: `ensure_reference_data_effective`
  raises if `effective_through` is before the control's `as_of_date`, and
  `test_reference_data_past_effective_through_is_rejected` proves it.
- *"Is this actually wired into a real run, or just a standalone check?"*
  Not yet fully answered: today it's a library function with a passing
  unit test; `auditintel run` (T1.6) doesn't exist yet to call it as part
  of an actual pipeline, and `manifest.json` doesn't yet record that the
  check ran. That wiring is explicitly deferred to T1.6/T1.7.
- *"Why is 'uar_core' hard-coded as the only known rule pack?"*
  Answered, with a caveat: `KNOWN_RULE_PACKS` is a forward-declared
  allow-list so "unknown rule pack" can fail config validation *now*,
  before the real rule registry exists. T1.8 builds that registry; at
  that point this allow-list should be replaced by querying it directly,
  not kept as a second, hand-maintained list.
  *Update (T2.2):* done. `KNOWN_RULE_PACKS` now lives in
  `rules/registry.py` as a live view of the registry, and
  `ReferenceDataPaths` became a name-to-path map checked against the
  keys the rule pack declares. See `17-rule-packs-as-plugins.md`.
