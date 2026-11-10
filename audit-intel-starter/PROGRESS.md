# Progress Log

Claude Code appends one entry per iteration: date, task ID, result (DONE / attempt failed / BLOCKED), what changed, and what is next.

---

## 2026-11-10 - T1.1 Project scaffold and reproducible environment - DONE

**What changed:**
- `pyproject.toml`: `auditintel` package, `src/` layout, pinned dependency
  ranges (pandas, pyarrow, pydantic v2, pyyaml, typer, click, faker, duckdb,
  jsonschema), `[dev]` extras (pytest, ruff), `auditintel` CLI entry point,
  ruff config, pytest config.
- `requirements.lock`: exact pinned versions from the real install in
  `.venv` (34 packages, no ranges).
- `.gitignore`: extended with packaging/build artifacts
  (`*.egg-info/`, `.eggs/`, `build/`, `dist/`, `*.egg`) and editor/OS cruft.
- Folder layout from `CLAUDE.md`, created with purpose-stating docstrings
  or READMEs:
  - `src/auditintel/{__init__.py,cli.py}`
  - `src/auditintel/{model,connectors,evidence,engine,rules,review,synthetic,reperform}/__init__.py`
  - `config/{controls,mappings,reference}/README.md`
  - `data/synthetic/README.md`
  - `tests/__init__.py`, `tests/test_smoke.py`, `tests/fixtures/faults/README.md`
  - `docs/learning/00-index.md`, `docs/learning/01-project-structure.md`
- `src/auditintel/cli.py`: Typer CLI with `generate`, `run`, `review`,
  `verify`, `package` stub commands, each raising `NotImplementedError`
  (fail closed rather than silently succeeding).
- `tests/test_smoke.py`: package import, `--help` lists all five commands,
  a stub command raises `NotImplementedError`.
- `PLAN.md`: T1.1 status TODO -> DONE, Attempts 0 -> 1.

**Environment note:** no Python 3.12 interpreter was present on this
machine (only 3.13 via the Windows Store alias). `.venv` was created as a
`conda` environment pinned to `python=3.12` (via the Anaconda3 install
already on the machine) rather than `py -3.12 -m venv .venv`, since no
3.12 base interpreter existed to create a stdlib venv from. Functionally
equivalent: `.venv\python.exe` reports `Python 3.12.16` and `pip install
-e ".[dev]"` and the CLI work from it exactly as `GETTING_STARTED.md`
describes. Recorded under "Assumptions made" in `HUMAN_TASKS.md`.

**Tests:** `pytest -q` - 3 passed. `ruff check .` - all checks passed.
`pip install -e ".[dev]"` succeeds. `auditintel --help` lists `generate`,
`run`, `review`, `verify`, `package`.

**Next:** T1.2 Audit design documents (audit-first).

---

## 2026-11-10 - T1.2 Audit design documents (audit-first) - DONE

**What changed:**
- `docs/audit/control-narrative.md`: the synthetic control UAR-Q -
  objective, control owner, in-scope systems and authoritative source
  (HRIS), review population (full population, flags as prioritization
  only), reviewer assignment (manager / application owner, self-review
  escalation), investigation criteria, review window / remediation SLA /
  non-response escalation, evidence retained.
- `docs/audit/risk-control-matrix.md`: 17 risks (R01-R17) to the tool
  itself, each with a mitigating design feature and mapped attribute
  ID(s), covering extraction, mapping, identity matching, rule logic,
  reference data, reviewer appropriateness, review completeness and
  rubber-stamping, remediation, change management, tamper evidence,
  reproducibility, timing/as-of drift, and AI-reliance risk.
- `docs/audit/attribute-matrix.md`: 17 control attributes (A01-A17), each
  with an evidence artifact, producing component, planned test reference,
  and status (`planned`).
- `docs/audit/test-program.md`: walkthrough, design assessment, IPE
  completeness/accuracy testing, re-performance testing, ITGC testing
  (change management, logical access, operations), and sample sizes
  (100% examination, since Phase 1's synthetic population and answer key
  are fully known).
- `docs/audit/limitations.md`: 9 items Phase 1 does not yet cover
  (enforced logical access, object-lock storage, real APIs, SoD
  enforcement, independent assurance, retention policy, credentials,
  the AI review layer, statistical sampling), each tied to the later
  phase expected to address it.
- `tests/test_audit_docs.py`: confirms every doc has its required
  sections, every RCM row is well-formed and maps to at least one
  *defined* attribute (not just non-empty - a reference to an undefined
  attribute ID fails the test), and every attribute row has a non-empty
  test reference.
- `docs/learning/02-sox-itgc-and-ipe-primer.md`, `docs/learning/00-index.md`
  updated.
- `PLAN.md`: T1.2 status TODO -> DONE, Attempts 0 -> 1.

**Tests:** `pytest -q` - 8 passed (3 smoke + 5 new in
`test_audit_docs.py`). `ruff check .` - all checks passed.

**Reminder for Eddie:** `HUMAN_TASKS.md` already asks you to read
`control-narrative.md`, `risk-control-matrix.md` and `test-program.md`
now, before T1.3 continues - these set the bar for everything after them.

**Next:** T1.3 Common data model, config and reference-data schemas.

---

## 2026-11-10 - T1.3 Common data model, config and reference-data schemas - DONE

**What changed:**
- `src/auditintel/model/identity.py`: `Identity` (pydantic, frozen), with
  `IdentityStatus = Literal["active", "terminated", "leave_of_absence"]`
  and `WorkerType = Literal["employee", "contractor"]` so an unrecognized
  canonical value fails validation automatically.
- `src/auditintel/model/account.py`: `Account` (frozen), with
  `AccountStatus = Literal["active", "inactive"]` and
  `AccountType = Literal["standard", "service"]` (privilege lives on
  Entitlement, not Account).
- `src/auditintel/model/entitlement.py`: `Entitlement` (frozen):
  system, account_id, entitlement, privileged.
- `src/auditintel/model/control_config.py`: `ScopingFilter` (rationale
  required and non-blank), `PopulationConfig`, `ReferenceDataPaths`,
  `ControlConfig` (rule pack must be in `KNOWN_RULE_PACKS`; review window
  must not end before `as_of_date` or start after it ends), and
  `load_control_config()`.
- `src/auditintel/model/reference_data.py`: `ReferenceDataMetadata`
  (version, approved_by role, approved_on, effective_through),
  `load_reference_data_metadata()` (fails closed if the `<name>.meta.yaml`
  sidecar is missing), `ensure_reference_data_effective()` (fails closed
  if stale relative to `as_of_date`).
- `src/auditintel/model/__init__.py`: re-exports the above.
- `config/controls/uar_quarterly.yaml`: the sample control config (3
  populations - hris, directory, erp; `uar_core` rule pack; scoping
  filters with rationale).
- `config/reference/{service_account_register,privileged_entitlement_catalog,
  department_entitlement_map,application_owner_map}.csv` plus a
  `.meta.yaml` sidecar for each (illustrative content; full synthetic
  realism is T1.4's job).
- `tests/fixtures/reference_data/`: `stale_register.csv` + stale
  `.meta.yaml`, and `no_metadata_register.csv` with no sidecar, for the
  two reference-data rejection tests.
- `tests/test_model.py`: Identity/Account/Entitlement accept valid records,
  reject an unmapped canonical value, and (Identity) are frozen.
- `tests/test_config_schema.py`: the sample config is accepted; missing
  field, unknown rule pack, blank filter rationale, and review-window
  ending before `as_of_date` are each rejected; reference data with full
  approval metadata is accepted; missing metadata and past-effective-through
  reference data are each rejected. This is the test referenced by
  `docs/audit/attribute-matrix.md` A12.
- `config/controls/README.md`, `config/reference/README.md`: updated to
  describe what's actually there now instead of only forward-referencing.
- `docs/learning/03-common-data-model-and-reference-data.md`,
  `docs/learning/00-index.md` updated.
- `PLAN.md`: T1.3 status TODO -> DONE, Attempts 0 -> 1.

**Design note:** `ControlConfig` validation is pure (no file I/O); the
reference-data metadata/staleness check is a separate function called
explicitly, since it needs to open a sidecar file. `attribute-matrix.md`'s
statuses are left as `planned` -- PLAN.md explicitly assigns flipping them
to `built` to T1.12, once a full evidenced run exists, not just a passing
unit test.

**Tests:** `pytest -q` - 23 passed (8 prior + 7 model + 8 config-schema).
`ruff check .` - all checks passed.

**Next:** T1.4 Synthetic generator, answer key and fault fixtures.

---

## 2026-11-10 - T1.4 Synthetic generator, answer key and fault fixtures - DONE

**What changed:**
- `src/auditintel/synthetic/plan.py`: the single source of truth --
  `PlannedIdentity`/`PlannedAccount` dataclasses, every planted anomaly as
  explicit data (R001: 6 identities, 5 flag/1 not; R002: 5 accounts, 3
  flag/2 not; R003: 3 accounts, 2 flag/1 not; R004: 2 accounts, both flag;
  R005: 4 accounts, all flag; plus 5 noise identities), the org structure
  needed for the decision simulator (rubber-stamp manager with 45
  reports, two team managers, self-review/wrong-reviewer/late/non-response
  identities), and 180 filler identities (`filler_identities(seed)`,
  cosmetic department/hire-date variation only).
- `src/auditintel/synthetic/identity_timeline.py`: `resolve_identity_as_of`
  and `department_as_of` -- derive what an HRIS extract would have shown
  on a given snapshot date from one termination/rehire date pair, so P0/P1/P2
  never need hand-authored, independently-driftable rows.
- `src/auditintel/synthetic/generator.py`: builds HRIS/directory/ERP
  accounts+roles for P0/P1/P2, control totals (exact reconciliation, no
  injected fault), `expected_flags.json`, `expected_review_exceptions.json`,
  and the P1 decision file (`build_decisions`); `generate()` and
  `generate_decisions()` are the two public entry points.
- `src/auditintel/synthetic/writer.py`: deterministic CSV/JSON writers
  (stable sort, `\n` line endings, sorted JSON keys).
- `src/auditintel/cli.py`: `generate` is now a Typer sub-app -- a callback
  (`--seed`, population) plus a `decisions` subcommand, replacing the
  stub. Fixed a Click/Typer gotcha where a required option on the parent
  callback blocked dispatch to the subcommand (made it optional, enforced
  manually only when no subcommand was invoked).
- `tests/test_synthetic_generator.py`: same-seed byte-identical output
  (full `data/synthetic/` tree SHA-256), different-seed variation that
  still leaves the answer key untouched, exact flag/exception counts
  against the spec's numbers, P2 remediation resolution (2 removed, 1
  not), every email ending `@example.com` (decisions file + T1.3's
  reference data), and a static guard that `generator.py` never reads the
  system clock.
- `tests/fixtures/faults/`: `unmapped_status.csv`, `ambiguous_identity.csv`,
  `control_total_mismatch/` (extract + mismatched control total),
  `stale_register.csv`/`.meta.yaml`, `malformed_date.csv`.
  `tests/test_fault_fixtures.py` checks each contains its named poison
  value (not yet "fails closed" -- that needs T1.5/T1.7).
- `tests/test_smoke.py`: `generate` is real now, dropped from the
  stub-command check; `run`/`review`/`verify`/`package` still covered.
- `data/synthetic/README.md`: full documentation of every planted case,
  by rule and by review exception.
- `docs/learning/04-synthetic-data-answer-keys-and-negative-tests.md`,
  `docs/learning/00-index.md` updated.
- `PLAN.md`: T1.4 status TODO -> DONE, Attempts 0 -> 1.

**Verified counts (seed-independent, any seed):** flags = 16 (R001:5,
R002:3, R003:2, R004:2, R005:4); review exceptions = 9 (self_review:1,
late:2, non_response:3, rubber_stamp:1, unremediated_revoke:1,
wrong_reviewer:1). Population sizes land in the "about" ranges PLAN.md
specifies: HRIS ~201, directory ~217, ERP ~78-79.

**Tests:** `pytest -q` - 37 passed (23 prior + 9 synthetic-generator + 5
fault-fixture). `ruff check .` - all checks passed. Manually verified
`auditintel generate --seed 42` and `auditintel generate decisions --seed 42`
via the installed console script.

**Next:** T1.5 Connectors and strict mappings.

---

## 2026-11-10 - T1.5 Connectors and strict mappings - DONE

**What changed:**
- `src/auditintel/connectors/base.py`: `Connector` ABC
  (`pull(request) -> PullResult`), `PullRequest`, `PullResult`,
  `SourceDescriptor` (system, connector type, file path, source SHA-256,
  configured scoping filters -- recorded for provenance only; applying
  filters and logging exclusions stays T1.7's job).
- `src/auditintel/connectors/mapping.py`: `Mapping` (pydantic: system,
  target identity/account/entitlement, column map, `id_fields`,
  `synonyms`), `load_mapping`, `apply_mapping` (fails closed with
  `MappingError` naming the file/row/field/value on any unmapped synonym,
  missing column, or non-ISO-8601 date), `build_coverage_report`
  (deterministic, lenient -- marks truly unmapped values instead of
  raising, for diagnosis).
- `src/auditintel/connectors/csv_connector.py`: `CsvConnector`, the first
  `Connector` implementation.
- `config/mappings/{hris,directory,erp}.yaml`: column maps, synonym
  tables (HRIS: Active/Terminated/LOA incl. the ACTIVE case-synonym;
  directory: Enabled/Disabled; ERP: A/I/L) and `id_fields` for all three
  synthetic systems.
- `src/auditintel/model/entitlement.py`: `privileged` now defaults to
  `False` -- a raw source export never carries this flag; it comes from
  cross-referencing the privileged-entitlement catalog (reference data,
  T1.3), a later engine step, not something a connector can know.
- `tests/test_connectors.py`: all three systems load into the right
  common-model type with the right counts; the status-synonym and
  id-normalization noise cases (PLAN.md T1.4) resolve correctly; a brand
  new `contractor_portal` system loads with only an inline mapping file,
  no code change; the unmapped-status and malformed-date fault fixtures
  fail closed with `MappingError`; the coverage report is deterministic
  and separately marks a truly unmapped value without raising; an
  `entitlement`-target mapping also dispatches correctly.

**Tests:** `pytest -q` - 48 passed (37 prior + 11 new). `ruff check .` -
all checks passed. Manually verified strict-mode failure messages for
both fault fixtures via the installed package.

**Scope note:** ERP's roles/entitlements export (`erp/*_roles.csv`) is
not yet wired to a population or connector call -- T1.5's own "Done when"
only requires identity/account loading for the three systems. Entitlement
target dispatch is proven to work (test above) but deferred to T1.7/T1.8
when rule logic actually needs entitlement data.

**Next:** T1.6 Snapshots, manifest, run log and code identity.

---

## 2026-11-10 - T1.6 Snapshots, manifest, run log and code identity - DONE

**What changed:**
- `src/auditintel/evidence/snapshot.py`: `write_snapshot` -- fixed column
  order and dtype from the pydantic model (not dict iteration order),
  rows sorted by full serialized content (not upstream order), Parquet
  via pyarrow with no embedded wall-clock difference (verified with a
  real 1.1s sleep between two writes).
- `src/auditintel/evidence/code_identity.py`: `compute_code_identity`
  (git HEAD, a dirty flag scoped to this directory via `git status --
  .`, a SHA-256 over all of `src/` independent of git) and
  `run_classification` (`production` only when clean *and* HEAD is
  exactly tagged).
- `src/auditintel/evidence/manifest.py`: `Manifest` pydantic model
  (config/mapping/reference-data hashes, code identity, requirements.lock
  hash + Python version, per-source evidence, status, run_classification)
  and `generate_manifest_schema()`. Committed
  `src/auditintel/evidence/manifest.schema.json`, generated from the
  model, with a test guarding it never silently drifts.
- `src/auditintel/evidence/run_log.py`: `RunLog`, append-only JSONL with
  wall-clock timestamps (explicitly permitted here per CLAUDE.md rule 4).
- `src/auditintel/evidence/run.py`: `RunContext` (`start`/`add_source`/`finalize`),
  `create_run_directory` (refuses to overwrite an existing run directory),
  `generate_run_id`.
- Fixed a latent bug from T1.5: `mapping.py`'s `_date_field_names` checked
  `get_origin(annotation) is Union`, which is `False` for Python's native
  `X | None` syntax (returns `types.UnionType`, not `typing.Union`) --
  meant optional date fields (`termination_date`, `rehire_date`,
  `last_login`) silently skipped explicit ISO-8601 validation and relied
  on pydantic's own date coercion instead. Fixed in both `mapping.py` and
  the new `snapshot.py` (same pattern, caught while writing it there).
- `tests/test_snapshot.py`, `tests/test_code_identity.py`,
  `tests/test_run.py`: identical-input byte-identical hashes, row-order
  independence, fixed dtypes, no wall-clock difference; code identity
  tested against isolated temporary git repos (this repo is always dirty
  mid-development, so the "clean + tagged = production" path can't be
  tested reliably against it); directory-overwrite refusal; a successful
  run's manifest validates against the independently-loaded JSON Schema
  via `jsonschema`; a failed run keeps its partial snapshots and still
  produces a schema-valid `FAILED` manifest; two fresh runs from
  identical inputs produce identical content hashes.
- `docs/learning/06-evidence-hashes-manifests-and-code-identity.md`,
  `docs/learning/00-index.md` updated.
- `PLAN.md`: T1.6 status TODO -> DONE, Attempts 0 -> 1.

**Tests:** `pytest -q` - 63 passed (48 prior + 15 new). `ruff check .` -
all checks passed. Manually verified end-to-end (generate -> pull ->
snapshot -> manifest -> jsonschema validation -> overwrite refusal) via
the installed package before writing the formal test suite.

**Scope note:** `auditintel run` (the CLI command) is still a stub --
T1.6 only builds the evidence-writing infrastructure
(`RunContext`/`Manifest`/snapshots/log). Wiring it into a real pipeline
that pulls all populations, reconciles them, and evaluates rules is
T1.7/T1.8.

**Next:** T1.7 Normalize, match, reconcile and exclusions.

---

