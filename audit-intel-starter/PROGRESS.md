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

## 2026-11-10 - T1.7 Normalize, match, reconcile and exclusions - DONE

**What changed:**
- `src/auditintel/io_utils.py`: deterministic `write_csv`/`write_json`,
  relocated out of `synthetic/writer.py` (deleted) so `engine/` doesn't
  depend on the test-data-generation module to write its own CSVs.
  `synthetic/generator.py` updated to import from the new location.
- `src/auditintel/engine/scoping.py`: `apply_scoping_filters` (splits
  normalized records into in-scope/excluded per a control's
  `ScopingFilter`s, applying `in`/`not_in`; an unsupported operator fails
  closed), `write_exclusions_csv`.
- `src/auditintel/engine/matching.py`: `build_identity_index`,
  `ensure_no_duplicate_identities` (fails closed on a duplicate key in
  the authoritative HRIS source itself, before any account matching),
  `match_accounts` (matched/unmatched/ambiguous, never raises --
  always produces a full report), `ensure_no_ambiguous_matches` (a second,
  independent guard), `write_match_report_csv`.
- `src/auditintel/engine/reconcile.py`: `reconcile` (the four hops --
  control total vs. raw count, raw count vs. snapshot rows, snapshot rows
  vs. in-scope + excluded, in-scope vs. normalized), `ensure_reconciled`
  (fails closed naming the first failing hop), `write_reconciliation_csv`.
- `tests/fixtures/faults/dropped_row/raw.csv`: a new fixture (5 valid
  HRIS rows) -- T1.7's own "Done when" calls for a dropped-row fixture
  that wasn't built in T1.4. "Dropping" a row is simulated in the test
  (a snapshot of only 4 of its 5 records), not baked into the file.
- `tests/test_scoping.py`, `tests/test_matching.py`,
  `tests/test_reconcile.py`: full coverage including all three "Done
  when" fault scenarios failing closed with the correct hop/error named,
  and a clean run against real synthetic data reconciling for all three
  systems (hris, directory, erp).
- `tests/test_fault_fixtures.py`, `tests/fixtures/faults/README.md`:
  updated to point at where each fixture's "fails closed" proof now
  actually lives, and added the new dropped-row fixture's sanity check.
- `docs/learning/07-completeness-reconciliation-and-exclusions.md`,
  `docs/learning/00-index.md` updated.
- `PLAN.md`: T1.7 status TODO -> DONE, Attempts 0 -> 1.

**Verified against real synthetic data:** HRIS identity uniqueness holds
(201 identities, no duplicates); directory matching produces exactly 3
legitimate "unmatched" accounts (2 true orphans + 1 registered service
account with no HRIS identity, which is expected, not an error); scoping
filters are currently vacuous for this dataset (0 exclusions -- both
sample filters' excluded values never occur in the synthetic population),
proven separately via unit tests with records that do trigger exclusion;
all four hops reconcile cleanly for hris, directory and erp.

**Tests:** `pytest -q` - 85 passed (63 prior + 22 new). `ruff check .` -
all checks passed.

**Scope note:** `auditintel run` is still a stub. These three modules are
proven correct in isolation and against real synthetic data, but are not
yet wired into the CLI as one pipeline -- that lands alongside T1.8's
rule pack.

**Next:** T1.8 Rule pack v1 with specifications.

---

## 2026-11-10 - T1.8 Rule pack v1 with specifications - DONE

**What changed:**
- `docs/audit/rule-specifications.md`: R001-R005, each with objective,
  risk addressed, logic, parameters, boundary behavior, data fields used,
  known limitations.
- `config/mappings/erp_roles.yaml`: new mapping (target: entitlement) for
  the ERP roles export, needed by R003-R005; `privileged` is deliberately
  not mapped (see Entitlement.privileged's T1.5 docstring).
- `src/auditintel/rules/flag.py`: `Flag` (rule_id, rule_version, system,
  account_id, identity_id, inputs), `write_flags_csv`/`write_flags_parquet`
  (sorted by rule_id/system/account_id, deterministic).
- `src/auditintel/rules/context.py`: `RuleContext`, reference-data loaders
  (service register, privileged catalog, department-entitlement map),
  `enrich_privileged` (sets `Entitlement.privileged` from the catalog --
  never from the source system), `build_rule_context`.
- `src/auditintel/rules/uar_core.py`: `uar_core` v1.0.0, R001-R005 as pure
  functions over `RuleContext`, plus the rule registry and `evaluate_all`.
- `src/auditintel/rules/pipeline.py`: `evaluate_control` -- composes
  connectors (T1.5) + matching (T1.7) + rules into one callable; proven
  against real synthetic data to produce exactly the 16-flag answer key.
- `src/auditintel/evidence/manifest.py`, `run.py`: added `FlagsEvidence`
  (rule pack, version, flag count, CSV/Parquet hashes) to `Manifest`, and
  `RunContext.add_flags()`. Regenerated the committed
  `manifest.schema.json`. This closes the "hashes recorded in the
  manifest" requirement flagged as a scope note since T1.6.
- `tests/test_rules.py`: every rule's positive, negative and boundary
  cases from hand-built fixtures -- including all of T1.8's named
  boundaries (exactly `dormant_days`, never-logged-in, service-account
  exclusion) plus R001/R002/R004/R005's own negatives.
- `tests/test_rules_integration.py`: end-to-end flags == answer key (0
  missed, 0 extra); the specific named boundary accounts from
  `synthetic/plan.py` (same-day termination, rehire, ID-noise accounts)
  land exactly where the plan says; two worked examples of re-deriving a
  flag by hand from `inputs` alone; flags.csv/.parquet determinism.
- `tests/test_run.py`: `RunContext.add_flags` produces a schema-valid
  manifest with flag hashes recorded; a manifest without flags still
  validates (`flags: null`).
- `docs/learning/08-rules-specs-and-traceability.md`,
  `docs/learning/00-index.md` updated.
- `PLAN.md`: T1.8 status TODO -> DONE, Attempts 0 -> 1.

**Verified end to end:** `evaluate_control` against seed-42 synthetic data
produces 16 flags (R001:5, R002:3, R003:2, R004:2, R005:4) with zero
missed and zero extra relative to `expected_flags.json`.

**Tests:** `pytest -q` - 111 passed (85 prior + 26 new). `ruff check .` -
all checks passed.

**Open scope item (now three tasks running, worth a decision):** there is
still no single CLI command wiring extraction, scoping, matching,
reconciliation, rule evaluation and manifest finalization into one
`auditintel run`. Every individual piece (T1.6, T1.7, T1.8) is built and
proven correct in isolation and via `evaluate_control`/`RunContext`, but
nothing yet calls them all in sequence from `auditintel run <config>`.
Recommend either folding this into T1.9 (review population needs a real
run's flags as input anyway) or adding a dedicated task before T1.9.

**Next:** T1.9 Review population and reviewer assignment (pending a
decision on the CLI-wiring gap above).

---

## 2026-11-10 - T1.9 Review population and reviewer assignment - DONE

**What changed:**
- `src/auditintel/review/reviewer.py`: `assign_reviewer` -- application
  owner for service accounts and any privileged account (regardless of
  match status); otherwise the matched identity's manager of record.
  Escalates to a named fallback (`FALLBACK_REVIEWER_EMAIL`) and logs why
  (`escalation_reason`: `no_manager` or `self_review`) when no manager
  exists or the manager field is self-referential -- a degenerate HRIS
  record is the only way a normal org chart could ever produce self-review,
  since hierarchies are acyclic by construction.
- `src/auditintel/review/population.py`: `ReviewItem`,
  `build_review_population` (every in-scope account, flags attached as
  metadata only -- never as a filter), `write_review_population_csv`,
  `write_reviewer_packets` (one deterministic CSV per reviewer).
- `src/auditintel/review/pipeline.py`: `build_review_population_for_control`
  -- composes connectors + matching + `evaluate_control` (T1.8) +
  reviewer assignment for one control, end to end.
- `src/auditintel/evidence/manifest.py`, `run.py`: added
  `ReviewPopulationEvidence` to `Manifest` and
  `RunContext.add_review_population()`. Regenerated the committed
  `manifest.schema.json` (third change to it, after T1.6 and T1.8).
- `tests/test_reviewer.py`: standard/privileged/service/unmatched
  assignment, no-manager escalation, and self-referential-manager
  escalation (hand-built fixture, since no real synthetic identity is
  self-referential).
- `tests/test_review_population.py`: all four "Done when" criteria
  against real synthetic data -- population equals every in-scope account
  (296 = 217 directory + 79 erp), no reviewer assigned their own account,
  every privileged account routed to an app owner, assignment
  deterministic across independent builds -- plus flags-as-priority and
  packet-writing checks.
- `tests/test_run.py`: `RunContext.add_review_population` produces a
  schema-valid manifest with the review population hash recorded.
- `docs/learning/09-review-population-and-reviewer-appropriateness.md`,
  `docs/learning/00-index.md` updated.
- `PLAN.md`: T1.9 status TODO -> DONE, Attempts 0 -> 1.

**Verified against real synthetic data:** 296 review items, 0 self-reviewed,
0 escalations (expected -- the synthetic org structure has no
self-referential or missing-manager records; escalation is proven via a
hand-built fixture instead), every privileged account (ERP-9020, 9021,
9022, 9043, plus any R005 privileged grants) routed to the ERP app owner,
and identical assignment output across two independent builds.

**Tests:** `pytest -q` - 125 passed (111 prior + 14 new). `ruff check .` -
all checks passed.

**Open scope item (unchanged from T1.8):** `auditintel review prepare`
and `auditintel run` are both still CLI stubs. Every underlying piece
(T1.6-T1.9) is built, tested, and composable via direct function calls,
but no single CLI command runs a control end to end yet. Continuing to
flag this rather than deciding it myself, per CLAUDE.md rule 9 (phase
gates and structural task decisions are Eddie's call).

**Next:** T1.10 Decision ingestion, coverage, timeliness and remediation.

---

## 2026-11-10 - T1.10 Decision ingestion, coverage, timeliness and remediation - DONE

**What changed:**
- `src/auditintel/model/control_config.py`: added `review_thresholds:
  dict[str, Any]` to `ControlConfig` (rubber-stamp detection parameters --
  kept separate from `rule_params`, which is scoped to the rule pack).
  `config/controls/uar_quarterly.yaml` updated with
  `rubber_stamp_min_items: 40` / `rubber_stamp_max_median_seconds: 5`, and
  a pre-existing latent bug fixed: ERP's `current_path`/`prior_path`/
  `follow_up_path` pointed at `p1.csv` etc., which the generator never
  writes (it writes `p1_accounts.csv`) -- corrected.
- `src/auditintel/review/decisions.py`: `Decision`, `load_decisions`
  (fails closed on an unrecognized decision value or malformed
  timestamp), `normalize_reviewer_id` (same case/whitespace normalization
  as identity keys, so decision-file reviewer references compare
  correctly against T1.9's independently-computed assignments).
- `src/auditintel/review/coverage.py`: `build_review_coverage` -- one
  coverage row per population item (decided or `non_response`); detects
  `late`, `self_review` (decider == account holder, checked and reported
  before `wrong_reviewer` so the two are never double-counted for the
  same item), `wrong_reviewer` (decider != the independently-recomputed
  real assignment) and `rubber_stamp` (median inter-decision time below a
  config threshold, for reviewers at or above a config minimum item
  count).
- `src/auditintel/review/remediation.py`: `build_remediation` -- every
  `revoke` checked against the P2 extract: `remediated` / `late` / `open`
  depending on SLA deadline vs. an evaluation date (itself config-derived:
  review window end + SLA days + 1, never a wall-clock read, since
  `ControlConfig` doesn't yet track a follow-up extract date of its own).
- `src/auditintel/review/pipeline.py`: `ingest_decisions_for_control` --
  composes population, decisions, coverage and remediation; adds the
  `unremediated_revoke` exception type from remediation results.
- **Three real bugs found and fixed in the already-committed T1.4
  synthetic generator**, surfaced only by demanding an *exact* match
  against the answer key (0 missed, 0 extra) rather than a rough one:
  1. `assigned_reviewer_for` didn't account for privilege, so 6 privileged
     ERP accounts were "decided" by their manager instead of the app
     owner, producing false `wrong_reviewer` exceptions. Fixed by adding
     `plan.PRIVILEGED_ENTITLEMENTS` and `_is_privileged_account`
     (mirrors the real engine's privileged-catalog check).
  2. It looked up identities by the *raw* (non-normalized) identity key,
     so the two ID-noise accounts (`DIR-9060`, `ERP-9061`, planted
     specifically to test normalization) broke the simulator's own
     assignment. Fixed by normalizing the lookup the same way the real
     connector mapping does.
  3. The self-review/late/wrong-reviewer overrides matched by identity,
     not by a specific account, so identities holding both a directory
     and an ERP account got the planted exception doubled (and the
     rubber-stamp block similarly included both, diluting the per-reviewer
     pattern in a different way). Fixed by scoping those three overrides
     to the directory account specifically, and by computing
     `rubber_stamp`'s expected `item_count` dynamically (90, not a
     hardcoded 45) rather than assuming only the directory side counted.
- `src/auditintel/evidence/manifest.py`, `run.py`: added
  `ReviewIngestionEvidence` to `Manifest` and
  `RunContext.add_review_ingestion()`. Regenerated `manifest.schema.json`
  (fourth change, after T1.6, T1.8, T1.9).
- `tests/test_decisions.py`, `tests/test_coverage.py`,
  `tests/test_remediation.py`: schema validation and every exception type
  from hand-built fixtures.
- `tests/test_review_ingestion.py`: end-to-end against real synthetic
  data -- exceptions exactly equal the answer key (9, 0 missed, 0 extra),
  coverage reconciles to the review population (296 = 296), remediation
  statuses match the plan exactly.
- `tests/test_run.py`: `RunContext.add_review_ingestion` produces a
  schema-valid manifest with coverage/exception/remediation hashes.
- `docs/learning/10-evidence-of-review-and-closed-loop-remediation.md`,
  `docs/learning/00-index.md`, `data/synthetic/README.md` (corrected
  rubber-stamp item count) updated.
- `PLAN.md`: T1.10 status TODO -> DONE, Attempts 0 -> 1.

**Tests:** `pytest -q` - 148 passed (125 prior + 23 new). `ruff check .` -
all checks passed.

**Open scope item (unchanged, now spans T1.8-T1.10):** no single CLI
command wires a full control run end to end. Every piece through decision
ingestion is now built and tested; this is worth a decision before T1.11
(`auditintel verify`) needs an actual run directory to verify against.

**Next:** T1.11 Verify and independent re-performance (pending a decision
on the CLI-wiring gap above -- T1.11 explicitly needs a real run to
verify, so this can likely be deferred no further).

---


## 2026-11-11 - T1.11 Verify and independent re-performance - DONE

**What changed:**
- `src/auditintel/reperform/sql/`: eight standalone DuckDB queries written
  from `docs/audit/rule-specifications.md` and `control-narrative.md`, not
  translated from the Python -- `r001`-`r005` (one per rule),
  `review_coverage.sql`, `review_exceptions.sql`, `remediation.sql`. Each
  cites the spec it implements and can be read beside it.
- `src/auditintel/reperform/workspace.py`: loads one run directory into
  in-memory DuckDB (snapshots, copied inputs, review population, decisions,
  follow-up snapshots). Applies scoping filters itself from the raw YAML
  config; identity vs. account sources are decided from snapshot shape,
  never a system name. Imports nothing from `engine`/`rules`/`review`/
  `connectors`/`model` (enforced by test). Fails closed on duplicate
  identity keys, duplicate decisions, unknown scoping operators, missing
  inputs and unknown parameter overrides.
- `src/auditintel/reperform/__init__.py`: `reperform_rules`,
  `reperform_review`; DuckDB errors (e.g. a corrupt Parquet) are re-raised
  as `ReperformanceError`.
- `src/auditintel/evidence/verify.py`: `verify_run` -- manifest schema
  (`jsonschema`), run status, every artifact hash plus unrecorded/missing
  files plus cross-check of every named manifest hash, reconciliation
  re-check against snapshots and `exclusions.csv`, reference-data approval
  effective on `as_of_date`, and re-performance comparison of flags,
  exclusions, review-population completeness, coverage, exceptions and
  remediation. All checks run; every failure is listed.
- `src/auditintel/evidence/run.py`, `manifest.py`, `manifest.schema.json`:
  `Manifest.artifacts` (SHA-256 of every run file except `manifest.json`
  and `run_log.jsonl`); runs now copy config, mappings, reference data +
  sidecars and the decision file into `inputs/` byte for byte, and snapshot
  the P2 follow-up extract (`add_input_file`, `add_follow_up_snapshot`), so
  a run directory is self-contained for re-performance. Fifth change to the
  schema file.
- `src/auditintel/engine/run_control.py`: records the decision file and
  follow-up snapshots in the run.
- `src/auditintel/cli.py`: `auditintel verify <run_dir>` prints the report,
  exits 1 on FAIL. `evidence/__init__.py` docstring notes why `verify_run`
  is not re-exported (keeps DuckDB off the run-writing path).
- `pyproject.toml`: package data for `reperform/sql/*.sql` and
  `evidence/*.json`, so an installed (non-editable) package can verify.
- `tests/test_reperform.py` (8 tests), `tests/test_verify.py` (20 tests).
- `tests/test_run.py`: line-length reformatting only.
- `tests/test_smoke.py`: **test corrected, not weakened** -- it asserted
  `verify` still raises `NotImplementedError`, which became false the
  moment T1.11 implemented it. `verify` was removed from the stub list
  exactly as `generate` and `run` were before it; `review` and `package`
  are still checked, and `verify`'s real behavior (including non-zero exit
  on FAIL and on a missing directory) is now covered in `test_verify.py`.
- `docs/learning/11-reperformance-and-tamper-evidence.md`,
  `docs/learning/00-index.md`, `HUMAN_TASKS.md` (two assumptions).
- `PLAN.md`: T1.11 status IN_PROGRESS -> DONE, Attempts 1.

**Done when, each verified by test:**
- One-byte tamper -> `FAIL` naming the file
  (`test_verify.py::test_tamper_detected`, 6 files incl. Parquet and
  copied inputs).
- Altered rule threshold in a test copy -> re-performance mismatch
  (`test_altered_threshold_in_test_copy_causes_reperformance_mismatch`;
  `dormant_days` 89/91 moves exactly the planted R003 boundary accounts
  ERP-9022/ERP-9020).
- Two fresh runs -> identical content hashes, all 29 artifacts
  (`test_two_fresh_runs_have_identical_content_hashes`).
- Re-performance matches on the clean run: 16 flags, 296 coverage rows,
  9 exceptions, 3 remediations (`test_clean_run_passes`,
  `test_reperform_matches_flags`).

**Bug found and fixed during this task:** a corrupted Parquet snapshot made
DuckDB raise `duckdb.Error`, which `verify`'s per-check guard did not catch,
so verify crashed with a traceback instead of reporting FAIL with every
reason. Fixed both by wrapping DuckDB errors in `ReperformanceError` and by
making the guard record *any* exception as a FAIL reason (still never a
pass). Regression test: `test_corrupted_snapshot_is_reported_not_raised`.

**Trade-off (auditability over convenience):** runs written before T1.11
have no `artifacts` map and now fail verify rather than being partially
verified. Remediation SLA is applied in calendar days in both engine and
SQL (narrative says "illustratively 5 business days"); calendar days is
the conservative reading. Both recorded in `HUMAN_TASKS.md`.

**Not re-performed (stated in the learning doc):** source-to-model mapping
(re-performance starts from mapped snapshots; mapping accuracy is T1.5's
strict mode + coverage report). Hashing cannot detect a fully consistent
rewrite of files *and* manifest without object lock (`limitations.md`).

**Attribute matrix:** left as `planned` -- PLAN.md assigns the status flip
to T1.12. A05's and A13's planned test references now exist under exactly
those names (`test_reperform.py::test_reperform_matches_flags`,
`test_verify.py::test_tamper_detected`).

**Tests:** `pytest -q` - 180 passed (152 prior, 1 of them corrected, + 28 new).
`ruff check .` - all checks passed.

**Next:** T1.12 Evidence package and attribute mapping.

---

## 2026-11-11 - T1.12 Evidence package and attribute mapping - DONE

**What changed:**
- `src/auditintel/evidence/package.py` (new): `build_package` verifies the
  run (refuses on FAIL), then writes `<out>/<run_id>/evidence/`:
  `EVIDENCE_INDEX.md` (every artifact + SHA-256 + attribute IDs + how to
  re-perform, from `ARTIFACT_ATTRIBUTES`), `completeness_accuracy_memo.md`
  (generated from manifest, `reconciliation.csv`, `exclusions.csv` and the
  copied approval sidecars), `reports/*.csv` byte-for-byte copies,
  `verify_report.txt`, `PACKAGE_HASHES.json`. Never writes into the run
  directory, refuses to overwrite, deterministic.
- `src/auditintel/cli.py`: `auditintel package <run_dir> [--out]`.
- `.gitignore`: `packages/`.
- **Fix: stale reference data never failed a run.** `RunContext.check_reference_data`
  (`evidence/run.py`) is now the first step of `run_control`
  (`engine/run_control.py`), logging each file's version/approver/dates
  to `run_log.jsonl`. `model/reference_data.py::ensure_reference_data_effective`
  now also rejects `approved_on` after `as_of_date` (verify already did;
  engine and verify now agree).
- **Fix: a decision with a blank reviewer/item/timestamp was accepted**
  (it became a `wrong_reviewer` exception). `review/decisions.py`:
  `REQUIRED_DECISION_FIELDS`, fails closed.
- `docs/audit/attribute-matrix.md`: all 17 attributes `built`, each with
  real `tests/<file>.py::<test>` references (multiple, `;`-separated) and
  evidence artifacts updated to match what a run produces.
- Tests: `tests/test_package.py` (10), `tests/test_fault_injection.py`
  (7: six faults end to end -- unmapped status, malformed date, ambiguous
  identity, control-total mismatch, stale reference data, blank reviewer --
  each raising, keeping the run, writing a FAILED manifest naming the
  cause, and failing verify; plus a clean control), `tests/test_architecture.py`
  (3: no LLM/network imports, no eval/exec/__import__, scan coverage),
  `tests/test_decisions.py::test_decision_schema_complete` (4 cases),
  `tests/test_config_schema.py::test_reference_data_approved_after_as_of_date_is_rejected`,
  `tests/test_audit_docs.py` (2: every `built` row cites tests that exist;
  every attribute is built or in `limitations.md`).
- `tests/test_smoke.py`: `package` removed from the stub list (same
  correction as `verify` in T1.11); only `review` remains a stub.
- `docs/learning/12-the-evidence-package.md`, `docs/learning/00-index.md`,
  `HUMAN_TASKS.md` (two assumptions), `PLAN.md` (T1.12 DONE).

**Done when:** every attribute is `built` with a passing test and an
evidence artifact; enforced by `test_every_attribute_is_built_or_listed_as_a_limitation`
and `test_every_built_attribute_cites_tests_that_exist`.

**Noted for T1.13 (not fixed here, deliberately -- the audit should
record them):** (1) `control_totals.json`, the independent completeness
source, is not copied or hashed into the run, only its value; (2) a
*missing* reference-data sidecar fails inside `RunContext.start`, before
any manifest exists, so that failed run leaves no FAILED manifest;
(3) `run_control.py` names systems (`hris`, `erp`) and fixed file layouts
in engine code (CLAUDE.md rule 8); (4) `auditintel review` is still a stub.

**Tests:** `pytest -q` - 207 passed. `ruff check .` - all checks passed.

**Next:** T1.13 System audit (readiness review).

---

## 2026-11-11 - T1.13 System audit (readiness review) - DONE

**What changed:**
- `docs/audit/AUDIT_REVIEW.md` (new): all 19 `test-program.md` steps
  executed against the built system, each with procedure, command output
  and result. The walkthrough used the installed CLI
  (`runs/UAR-Q_20261111T155348932979Z`, verify PASS, packaged). Fault steps
  ran on scratch copies; `runs/` was not edited. The review states plainly
  that it is a builder self-assessment, not independent assurance.
- Findings: **H-01** review prepare/ingest not built, no reviewer packets,
  decisions not bound to the population they were made against; **H-02**
  engine ignores config extraction/control-total paths and names systems
  in code (CLAUDE.md rule 8); **M-01** a failure inside `RunContext.start`
  (missing approval sidecar) leaves no manifest and a log ending `PASSED`;
  **M-02** control-total source file not retained; **M-03** self-review
  escalation differs from the narrative, fallback reviewer hard-coded;
  **L-01..L-05** SLA basis, exclusions never exercised end to end, stale
  narrative package location, absolute local paths in evidence, rules and
  review re-reading sources after snapshotting.
- `PLAN.md`: T1.14.1-T1.14.5 remediation subtasks (one per High/Medium);
  T1.13 DONE.
- `tests/test_audit_docs.py::test_audit_review_is_complete_and_traceable`:
  every program step has a result section, the independence statement is
  present, every H/M finding has a T1.14.x task.
- `docs/learning/13-auditing-the-auditor-tool.md`, `docs/learning/00-index.md`.

**Nothing in the engine was changed** (per PLAN.md T1.13). Generated
locally, all gitignored: `data/synthetic/`, `runs/UAR-Q_20261111T155348932979Z`,
`packages/UAR-Q_20261111T155348932979Z`. A pre-T1.11 run,
`runs/UAR-Q_20261110T223829104205Z`, was already present and fails verify
on schema, as the T1.11 assumption says it should.

**Tests:** `pytest -q` - 208 passed. `ruff check .` - all checks passed.

**Next:** T1.14 Remediate findings and re-test.

---

## 2026-11-11 - T1.14 Remediate findings and re-test - DONE

**What changed, by subtask:**
- **T1.14.1 (H-01) Bound review.** `cli.py`: `review prepare <config>` and
  `review ingest <config> <decisions.csv>` (sub-app), `run` no longer
  ingests, `--data-dir` on all three, `generate decisions --review-run`
  (required) stamps the prepared population hash. `engine/run_control.py`:
  `decisions_path` parameter, nothing implicit; the decision file is copied
  to `inputs/decisions.csv` *before* `review/decisions.py::ensure_decisions_bound`
  checks every row cites the rebuilt population's SHA-256
  (`DecisionBindingError` otherwise). `evidence/run.py::add_review_population`
  writes `review_packets/<reviewer>.csv`, each row citing the hash
  (`review/population.py::write_reviewer_packets`). `manifest.py`:
  `packet_count`, `decisions_bound_to`. `evidence/verify.py`: packet
  completeness and decision-binding re-checks. `synthetic/generator.py`:
  `review_population_sha256` column. *As built, binding is by population
  content hash, not prepared-run ID* (stronger; PLAN.md text updated).
- **T1.14.2 (H-02) Config-driven extraction.** New `engine/populations.py`
  (`load_populations`, `assemble_control_data`, `load_control_data`,
  `load_follow_up_accounts`): every path from `PopulationConfig` relative
  to the data root; identity vs. account from the mapping target; one
  identity source required; entitlement exports declared in config.
  `model/control_config.py`: `control_total_key` (required),
  `EntitlementSourceConfig`. `config/controls/uar_quarterly.yaml`
  rewritten accordingly. `rules/pipeline.py` (`evaluate_rules`) and
  `review/pipeline.py` (`build_review_population_from`, `ingest_decisions`)
  consume the snapshotted records (closes L-05); this also fixed rules and
  review previously running on *all* records rather than in-scope ones
  (invisible only because no record is ever excluded, see L-02).
  `rules/context.py`, `rules/uar_core.py`: R003-R005 scope from
  `RuleContext.entitlement_systems` (config), replacing three `"erp"`
  literals the original audit missed. Manifest: per-system
  `entitlement_snapshots_sha256` replaces `erp_entitlements_*`; source
  `file_path` is data-root-relative (part of L-04).
- **T1.14.3 (M-01).** `RunContext.start` finalizes a FAILED manifest if
  input copying fails; `finalize` tolerates unreadable inputs (nullable
  hashes, only in FAILED manifests).
- **T1.14.4 (M-02).** Control-total files copied to
  `inputs/control_totals/...`; `SourceEvidence.control_total_file/_key`;
  verify `check_control_totals`.
- **T1.14.5 (M-03).** `ControlConfig.escalation_reviewer` (required,
  validated) replaces `FALLBACK_REVIEWER_EMAIL`; `review/reviewer.py`
  and `review/population.py` take it as a parameter.
- Docs: `control-narrative.md` (self-review escalation, evidence retained,
  SLA basis), `rule-specifications.md` (R003 scope), `limitations.md`
  (L-01, L-02, L-04 accepted with rationale), `AUDIT_REVIEW.md` (re-test
  section and finding statuses), `attribute-matrix.md` (new test refs,
  `decisions.csv`), `PLAN.md` (as-built notes on T1.14.1/T1.14.5, T1.14
  DONE), `data/synthetic/README.md` and learning doc 11 (commands that
  changed), `docs/learning/14-remediation-and-retest.md`, index.
- `manifest.schema.json` regenerated (sixth change).

**Tests changed, and why (CLAUDE.md rule 7: none weakened):**
- New `tests/conftest.py::prepare_and_ingest`; `test_verify.py`,
  `test_reperform.py`, `test_package.py`, `test_fault_injection.py` build
  reviewed evidence through it, because decisions are no longer ingested
  implicitly (that implicit pickup *was* finding H-01).
  `test_two_fresh_runs_have_identical_content_hashes` compares two
  prepare+ingest pairs for the same reason. Tamper cases added for
  `inputs/control_totals/...` and a review packet.
- `test_run_control.py`: replaced `test_clean_run_passes_with_full_evidence`
  and `test_clean_run_without_decisions_still_passes` with
  `test_prepare_then_ingest_produces_full_bound_evidence` and
  `test_run_never_picks_up_a_decision_file_implicitly` (the old pair
  asserted the H-01 behavior); added the control-total retention,
  no-system-names and renamed-system tests.
- `test_fault_injection.py`: three new faults (unbound decisions,
  decisions for another population, missing approval sidecar).
- `test_rules.py`: `_context` passes `entitlement_systems={"erp"}`;
  `test_r003_is_scoped_to_erp_only` unchanged and passing; new
  `test_r003_scope_follows_the_configured_entitlement_systems`.
- `test_reviewer.py`: escalation reviewer passed in rather than imported.
- `test_run.py`: `add_flags` per-system entitlement API.
- `test_smoke.py`: the stub check had no stubs left to check; replaced by
  `test_no_cli_command_is_a_stub` (no `NotImplementedError` in `cli.py`,
  `review` subcommands respond).

**Re-test:** full CLI cycle (`review prepare` → `generate decisions
--review-run` → `review ingest` → `verify` PASS on both runs → `package`),
plus the negative re-tests, recorded in `AUDIT_REVIEW.md` "Re-test
Results". No open High findings; all Mediums remediated.

**Trade-off recorded:** L-02 accepted rather than fixed. Making a filter
able to exclude anything needs a common-model change (a new worker or
account type) or a different filter field; that is a design decision for
Eddie, not a remediation.

**Tests:** `pytest -q` - 217 passed. `ruff check .` - all checks passed.

**Next:** T1.15 Phase 1 wrap-up.

---

## 2026-11-11 - T1.15 Phase 1 wrap-up - DONE

**What changed:**
- `README.md` (new): purpose, quickstart (prepare → decisions → ingest →
  verify → package), what to read, layout.
- `PHASE1_REPORT.md` (new): what was built, all 8 exit-test criteria with
  command output, open limitations, assumptions, five decisions needed
  from Eddie, recommendations for Phase 2.
- **Finding L-06, found and fixed here:** running the quickstart in a fresh
  copy produced byte-identical evidence (38/38 artifacts) but a different
  `src_sha256`. `evidence/code_identity.py::hash_source_tree` hashed
  `src/auditintel.egg-info/` (install output) and raw bytes (CRLF vs LF
  checkouts differ). It now excludes `*.egg-info/` and `__pycache__/` and
  normalizes CRLF to LF. Tests:
  `test_code_identity.py::test_src_hash_ignores_install_metadata_and_bytecode`,
  `::test_src_hash_is_line_ending_independent`. Recorded in
  `AUDIT_REVIEW.md` (L-06) and `attribute-matrix.md` (A15).
- `docs/learning/15-phase-1-recap.md` (Mermaid run and evidence flow),
  `docs/learning/00-index.md`, `HUMAN_TASKS.md` (four assumptions, and the
  decisions checklist), `PLAN.md` (T1.15 DONE).

**Done when:**
- The quickstart ran end to end in a fresh temporary copy of the working
  tree (files from `git ls-files -co --exclude-standard`, new venv,
  `pip install -e ".[dev]"`), and `pytest -q` passed there too.
- Every exit-test criterion holds (`PHASE1_REPORT.md`). Criterion 3's
  exclusion half holds only vacuously (L-02), stated in the report.

**Tests:** `pytest -q` - 219 passed. `ruff check .` - all checks passed.

**Phase 1 complete.** `.loop/status` = `PHASE_COMPLETE`. The Phase 2 gate
is Eddie's to open.

---

## 2026-11-11 - T2.1 Manifest schema version - ATTEMPT 1 (not done: tests could not run)

**What was built (complete, untested):**
- `src/auditintel/evidence/manifest.py`: `Manifest.schema_version`
  (required, `Literal["2"]`); `MANIFEST_SCHEMA_VERSION = "2"`,
  `PRE_VERSIONING_SCHEMA_VERSION = "1"`, `PUBLISHED_SCHEMA_VERSIONS`;
  `manifest_schema_path(version)` (refuses unpublished versions);
  `declared_schema_version(manifest)` (no key → `"1"`; anything not a
  published version string → reason to FAIL).
- `src/auditintel/evidence/manifest_schemas/manifest.v1.schema.json`:
  the Phase 1 `manifest.schema.json`, moved byte for byte (`cmp`
  identical). `manifest.v2.schema.json`: v1 plus `schema_version`.
  Checked equal to `Manifest.model_json_schema()` under base Python's
  pydantic 2.12.5 (the lock pins 2.14.3; the drift test re-checks it
  under the lock).
- `src/auditintel/evidence/manifest.schema.json`: deleted (moved, above).
- `src/auditintel/evidence/verify.py`: validates against the run's own
  schema version; an unknown version is a single clear FAIL. The checks
  line now reads `manifest schema (version N)`.
- `src/auditintel/evidence/run.py`: writes `schema_version`.
- `src/auditintel/evidence/__init__.py`: exports the new names.
- `src/auditintel/evidence/package.py`: the evidence index shows the
  manifest schema version, and the re-perform text names the versioned file.
- `pyproject.toml`: package-data now `evidence/manifest_schemas/*.json`.
- `.gitattributes` (new): `tests/fixtures/legacy_runs/** -text`.
- `tests/fixtures/legacy_runs/UAR-Q_20261111T161605190441Z/` (new): a
  frozen pre-Phase-2 ingest run, copied unchanged from `runs/`. The T1.15
  handoff records that it verified PASS on the final Phase 1 code.
  Synthetic data only; checked that no email domain other than
  `@example.com` is present.
- `tests/test_manifest_versions.py` (new): the v1 schema hash is pinned
  (LF-normalized); the current schema matches the model; constants agree
  with the `Literal`; exit test 5 (the legacy run verifies as v1, and a
  new run declares and verifies as v2); unknown `"3"` and `2` fail with an
  exact message; a declared `"1"` and a v1 manifest missing a field
  both fail strictly.
- `docs/learning/06-...md`, `docs/learning/11-...md`: schema path references updated.
- `PLAN.md` (T2.1 IN_PROGRESS, Attempts 1), `HUMAN_TASKS.md` (blocking
  escalation, three assumptions).

**What failed:** `pytest -q` could not run. On PATH, `pytest` is the base
Python 3.13: `No module named 'auditintel'`, then with `-o pythonpath=src`,
`No module named 'duckdb'`. `.venv\python.exe` needs approval, which the
non-interactive loop cannot give. `ruff check .` passed, but with the ruff
on PATH, not the locked one.

**Next approach:** once the loop runs inside `.venv` (see `HUMAN_TASKS.md`),
run `pytest -q` and `ruff check .`. Fix anything that fails, then write
`docs/learning/16-versioned-evidence.md` and update the attribute matrix
(A13/A14 verify rows) and the `00-index.md`.

**Trade-off recorded:** I chose a committed copy of a real Phase 1 run
over stripping `schema_version` from a freshly written run. The copy
costs ~270 KB in the repo, but it is the only honest proof that evidence
written by *older code* still verifies. A stripped new run would prove
only that the new code reads its own output.

---

## 2026-11-11 - T2.1 Manifest schema version - ATTEMPT 2 (not done: tests still could not run)

**What failed:** the same environment block as attempt 1. On PATH,
`python`, `pytest` and `ruff` are still the Windows Store Python 3.13
(`import auditintel` fails), so the venv was not active when the loop
started. Calling `.venv/python.exe -m pytest -q` directly still needs an
approval that the non-interactive loop can't give. `ruff check .` passes
(PATH ruff, not the locked one).

**What I did not do:** change any code. Attempt 1's T2.1 code is
unchanged and still untested. I also did not install anything into the
base Python (see the attempt 1 reasoning).

**Files modified:** `PLAN.md` (T2.1 Attempts 2), `PROGRESS.md`,
`HUMAN_TASKS.md` (escalation updated).

**Next approach:** unchanged. Once `pytest` resolves to `.venv` (or
`Bash(.venv/python.exe *)` is allowed), run the suite, fix any failures,
then write `docs/learning/16-versioned-evidence.md` and update the
attribute matrix and `00-index.md`. Note: if a third attempt also fails
on environment, T2.1 becomes `BLOCKED` under the 3-attempt rule, even
though the code itself has never been shown to fail.

---

## 2026-11-12 - T2.1 Manifest schema version - DONE (attempt 3)

**Result:** done. The loop now runs inside `.venv` (Eddie's `run_loop`
PATH fix and preflight; see the resolved escalation in `HUMAN_TASKS.md`).
`python`, `pytest` and `ruff` resolve to `.venv` (Python 3.12.16).
`pytest -q`: 240 passed. `ruff check .`: clean. No code changed in this
attempt. Attempt 1's code passed as written.

**Done-when checks:**
- Exit test 5: `auditintel verify tests/fixtures/legacy_runs/UAR-Q_20261111T161605190441Z`
  prints `PASS` and `checked: manifest schema (version 1)`.
  `test_run_written_before_this_phase_verifies` and
  `test_run_written_now_declares_and_verifies_current_version` pass.
- Unknown version: `test_unknown_schema_version_fails_verify_with_a_clear_reason`
  (`"3"` and the number `2`) passes with the exact message.
- Extra check: `manifest.v1.schema.json`, LF-normalized, hashes to
  `107e0ef6...6e60`. That equals `manifest.schema.json` at commit
  `780acc6` and the pinned value in the test, so the v1 schema really is
  the Phase 1 one.

**Files created or modified (this attempt):**
- `docs/learning/16-versioned-evidence.md` (new).
- `docs/learning/00-index.md`: row 16.
- `docs/audit/attribute-matrix.md`: A13 now also claims a run stays
  verifiable against its own schema version and that an unknown version
  fails, and it cites four `tests/test_manifest_versions.py` tests.
- `PLAN.md`: T2.1 DONE, Attempts 3.
- `PROGRESS.md`: this entry.

**Note on attempts:** attempts 1 and 2 failed only because the loop ran
outside `.venv`, not because of a code failure. The count stays at 3
because the rule counts attempts, not causes.

---

## 2026-11-12 - T2.2 Pluggable rule packs - DONE (attempt 1)

**Result:** done. `pytest -q`: 261 passed (240 before, 21 new).
`ruff check .`: clean. Both inside `.venv` (Python 3.12.16).

**What changed:**
- New `RulePack` contract (`rules/pack.py`): name, version, a pydantic
  settings model (must be `extra="forbid"`), declared reference-data keys,
  rule registry, and a context builder. `evaluate` runs rules in rule-ID
  order and fails closed if a flag names another rule or version.
- New registry (`rules/registry.py`): `KNOWN_RULE_PACKS` is a live view
  of it; duplicate names are refused; `uar_core` registers at import.
- `uar_core` ported with no logic change: `UarCoreSettings`
  (`dormant_days`, strict int >= 1), `UAR_CORE_REFERENCE_DATA`,
  `build_uar_core_context`, `UAR_CORE`. The R001-R005 functions are
  untouched.
- `rules/pipeline.py` looks the pack up by name; it no longer imports
  `uar_core` or reads `dormant_days`. `engine/run_control.py` takes the
  pack name and version for the manifest from the registry.
- `ControlConfig`: `rule_pack` checked against the registry;
  `rule_pack_version` must match; `rule_params` validated by the pack's
  settings model; `reference_data` is now `dict[str, str]` whose keys must
  equal pack keys plus `REVIEW_REFERENCE_DATA`; file names must be unique.
- `evidence/run.py` and `review/pipeline.py` read reference data by key
  instead of fixed attributes. No manifest shape change (the manifest
  already stored reference data as a name-keyed map).

**Done-when checks:**
- `uar_core` flags unchanged and equal to the answer key:
  `test_uar_core_via_the_contract_equals_the_phase_1_evaluation` (pack
  path == direct `evaluate_all` path, including `inputs`), plus the
  existing `test_end_to_end_flags_exactly_equal_the_answer_key` and the
  prepare/ingest run test (16 flags, verify PASS, DuckDB re-performance
  agrees).
- Misspelled setting fails config validation:
  `test_misspelled_setting_fails_loading_the_config_file` and the
  parametrized `test_invalid_uar_core_settings_fail_config_validation`.
- Tiny test-only pack end to end with no edits to `engine/`, `evidence/`
  or `review/`: `test_a_test_only_pack_runs_end_to_end` (pack defined
  only in the test file; run PASSED; verify FAILs naming the missing
  re-performance, by design; see "Assumptions made").

**Test change explained (rule 7):** `tests/test_config_schema.py::
test_reference_data_with_full_approval_metadata_is_accepted` used
attribute access on the removed `ReferenceDataPaths`. It now asserts the
four keys are present and checks every configured file, which covers the
same four files and any added later. Not weakened.

**Files created or modified:**
- `src/auditintel/rules/pack.py` (new)
- `src/auditintel/rules/registry.py` (new)
- `src/auditintel/rules/uar_core.py`
- `src/auditintel/rules/pipeline.py`
- `src/auditintel/rules/__init__.py`
- `src/auditintel/model/control_config.py`
- `src/auditintel/model/__init__.py`
- `src/auditintel/engine/run_control.py`
- `src/auditintel/evidence/run.py` (also changed by uncommitted T2.1)
- `src/auditintel/review/pipeline.py`
- `tests/test_rule_packs.py` (new)
- `tests/test_config_schema.py`
- `docs/audit/attribute-matrix.md` (A04 widened, five new test refs)
- `docs/audit/rule-specifications.md` (pack contract and `dormant_days`
  validation)
- `docs/learning/17-rule-packs-as-plugins.md` (new)
- `docs/learning/00-index.md` (row 17)
- `docs/learning/03-common-data-model-and-reference-data.md` (update
  note answering its own open `KNOWN_RULE_PACKS` question)
- `PLAN.md` (T2.2 DONE), `HUMAN_TASKS.md` (four assumptions),
  `PROGRESS.md` (this entry)

**Trade-off recorded:** the config validator imports the rule registry
lazily (inside the validator), because rule packs import the common
model and a top-level import would be circular. Auditability won over
layering purity: config validation must consult the same registry the
run uses, or the two could disagree.

---
