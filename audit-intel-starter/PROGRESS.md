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

