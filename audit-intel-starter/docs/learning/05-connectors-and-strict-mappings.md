# 05 - Connectors and Strict Mappings

## What we built

A `Connector` base class (`pull(request) -> PullResult`) and its first
implementation, `CsvConnector`. A `PullResult` carries the normalized
common-model records plus a `SourceDescriptor` (system, connector type,
file path, source-file SHA-256, the configured scoping filters) and pull
timing. The real work is in `mapping.py`: a `Mapping` loaded from YAML
declares column renames, a synonym table per enumerated field, and which
fields get ID normalization (stripped, lower-cased, for cross-system
matching). `apply_mapping` turns one raw CSV row into a validated
`Identity`, `Account` or `Entitlement` -- and raises a clear
`MappingError`, naming the file, row and value, the moment a raw value
isn't in its field's synonym table. Three mapping files
(`config/mappings/{hris,directory,erp}.yaml`) cover all of T1.4's
synthetic data, each with its own column names and status vocabulary, and
`build_coverage_report` gives a deterministic per-field tally of every raw
value seen and what it resolved to.

## Why it matters for audit

This is where **IPE accuracy** stops being "the numbers look right" and
becomes a structural guarantee: a value this layer doesn't recognize
cannot quietly become a default. The classic version of this failure is a
status code like ERP's `L` (locked) being coded as `elif status == "A":
active else: active` somewhere -- works by accident until a genuinely
different status shows up and gets swallowed. `test_unmapped_status_fixture_fails_closed`
proves the opposite: an unrecognized `Suspended` value stops the run,
named explicitly, rather than becoming whatever the code's fallback
happened to be. The coverage report answers a walkthrough question
directly -- "show me every value your systems actually produced, and
confirm you've accounted for each one" -- without anyone having to read
mapping code to answer it.

## Key concepts

- **The adapter pattern.** `Connector` only promises `pull(request) ->
  PullResult`. `CsvConnector` is one implementation; a future Microsoft
  Graph connector (Phase 4) is another, with the same contract. Nothing
  downstream of `pull()` needs to know or care which one ran.
- **Mapping is config, not code.** A brand-new system -- `contractor_portal`
  in this task's test, with made-up column names and values -- loads
  correctly using only a new YAML file, with zero changes to
  `connectors/` or `mapping.py`. That is CLAUDE.md rule 8 made concrete:
  "system-specific detail lives in config, not code."
- **Strict mode is per-field, not per-row.** Only fields declared under
  `synonyms` in a mapping are subject to strict-mode enforcement (status,
  account/worker type -- small, enumerable vocabularies). Free-text fields
  like `department` pass through unchanged; there is no finite vocabulary
  to be strict about.
- **ID normalization happens once, consistently, everywhere.** Every
  mapping normalizes its identity-bearing fields (`identity_id`,
  `identity_key`, `manager`) the same way: strip whitespace, lower case.
  `E9062`'s HRIS record and `e9062`-cased noise both resolve to the same
  key, which is exactly what cross-system matching (T1.7) will depend on.
- **Enrichment vs. extraction.** `Entitlement.privileged` now defaults to
  `False` rather than being a required mapped field, because no real
  source system reports "is this privileged" on its own roles export --
  that comes from cross-referencing the privileged-entitlement catalog
  (governed reference data, T1.3), a later engine step, not something a
  connector can honestly claim to know.

## Try it yourself

```powershell
.\.venv\python.exe -m pytest -q tests\test_connectors.py -v
```

Then open `config/mappings/erp.yaml` and change `L: inactive` to `L: active`
-- nothing in this codebase currently generates an `L` status, so no test
catches this particular mistake today, which is itself worth noticing:
strict mode only protects against values it has *never seen*, not against
a mapping that is simply wrong for a value it has. Then revert the
change, and instead try deleting the `Suspended` line from nowhere (it was
never there) -- rerun
`tests/test_connectors.py::test_unmapped_status_fixture_fails_closed` and
watch it still pass, because the fixture's value was never mapped in the
first place.

## What an auditor would ask

- *"What happens when a system sends a status value you've never seen?"*
  Answered: it fails the run, naming the exact value, field, row and
  file (`tests/fixtures/faults/unmapped_status.csv` and the test against
  it).
- *"How do you know every status value your systems produce is actually
  covered?"* Answered for this snapshot: `build_coverage_report` lists
  every raw value, its canonical mapping, and its count, deterministically
  sorted. It does not yet run automatically as part of a scheduled
  control cycle -- that wiring is part of T1.6's run pipeline.
- *"If a new source system needs onboarding, does someone have to modify
  the engine?"* Answered: no. `test_fourth_system_loads_with_only_a_new_mapping_file`
  demonstrates a complete new system loading with only a new YAML file.
- *"Is 'privileged' on an Entitlement something the source system
  reported, or something this tool decided?"* Answered: it defaults to
  `False` at the connector layer and is not authoritative until enriched
  against the privileged-entitlement catalog -- a deliberate scope
  boundary, not an oversight, recorded in the model's own docstring.
