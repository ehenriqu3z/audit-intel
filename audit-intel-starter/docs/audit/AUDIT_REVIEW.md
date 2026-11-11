# Audit Review: Phase 1 Readiness (UAR-Q)

## Independence Statement

**This is a self-assessment by the system's builder. It is not
independent assurance.** The same process (Claude Code, under Eddie's
direction) that designed and built the engine executed this program
against it. A builder tests what they thought of and tends to miss what
they didn't. This review is evidence that the test program *can be run*
and of what it found. It does not replace testing by a party independent
of the build (see `limitations.md`, "Independent assurance").

## Scope and Approach

- **Program executed:** `docs/audit/test-program.md`, steps 1-19, in full.
- **Date performed:** 2026-11-11.
- **Code under review:** git HEAD `49b4386` plus uncommitted T1.11-T1.12
  changes. The working tree was dirty, so every run below is classified
  `development`. `src/` SHA-256 `e8e16c3c…080c`.
- **Walkthrough run:** `runs/UAR-Q_20261111T155348932979Z`, produced with
  the installed CLI from `auditintel generate --seed 42` data.
- **Fault testing:** performed on copies of the synthetic data and run in
  a scratch directory. `runs/` was never edited (CLAUDE.md rule 5).
- **Environment:** Python 3.12.16. `pip freeze` matched
  `requirements.lock` exactly (34 packages), SHA-256 `dd18ef3e…c7be`.
- **Evidence:** commands and output are quoted per step. Output is
  trimmed only where marked `…`.
- **Severity:**
  - **High:** the control or its evidence could be relied on and be wrong
    or unprovable.
  - **Medium:** a design or evidence gap an auditor would raise as an
    exception, but compensated or limited in effect.
  - **Low:** an improvement or documentation point.
- **Not fixed here:** per PLAN.md, findings are recorded only.
  Remediation is T1.14.

## Results by Test Step

| Step | Attribute(s) | Result |
| --- | --- | --- |
| 1 Narrative vs. engine | - | **Exception** (H-01, M-03, L-01, L-03) |
| 2 Full cycle via CLI | - | **Exception** (H-01) |
| 3 Run classification | A01, A14, A15 | Pass |
| 4 Filter rationale enforced | A02 | Pass |
| 5 Self-review prevented structurally | A07 | Pass with exception (M-03) |
| 6 Rubber-stamp threshold configurable | A10 | Pass |
| 7 Reconciliation hops | A01 | Pass with exception (M-02) |
| 8 Exclusions have rationale | A02 | Pass, limited (L-02) |
| 9 Duplicate identity fails closed | A03 | Pass |
| 10 Unmapped status fails closed | A16 | Pass (L-04) |
| 11 Rule re-performance | A04, A05 | Pass |
| 12 Coverage and remediation re-performance | A06, A11 | Pass |
| 13 One-byte tamper | A13 | Pass |
| 14 Identical runs, identical hashes | A14 | Pass |
| 15 Code change changes `src/` hash | A15 | Pass |
| 16 Dirty tree is `development` | A14, A15 | Pass |
| 17 Logical access | - | Consistent with `limitations.md` |
| 18 Failed run retained | A13, A16 | **Exception** (M-01) |
| 19 Environment recorded | - | Pass |

### Step 1: Narrative vs. engine

- **Procedure:** compared each section of `control-narrative.md` with
  what a run produces.
- **Evidence:**
  - *Population:* every in-scope Directory and ERP account (296 =
    217 + 79), flags attached as priority only. Agrees with the narrative.
  - *Reviewer assignment:* the narrative says self-review is "escalated
    to that reviewer's own manager". `src/auditintel/review/reviewer.py:23`
    instead escalates to `FALLBACK_REVIEWER_EMAIL = "control-owner@example.com"`,
    a constant in engine code (M-03).
  - *Remediation SLA:* the narrative says "5 business days". The engine
    and SQL apply `remediation_sla_days` as calendar days, measured on a
    derived evaluation date (`review_window_end + SLA + 1`), not the P2
    extract date (L-01).
  - *Evidence Retained:* the narrative lists "per-reviewer packets" and an
    `evidence/` package under `runs/<run_id>/`. No packets are produced
    (H-01). The package is written to `packages/<run_id>/evidence/` so the
    run stays immutable (L-03).
- **Result:** Exception.

### Step 2: One full cycle via the CLI

- **Procedure:** ran `generate`, `run`, `review prepare`, `review ingest`,
  `verify` and `package` with the installed `auditintel` command.
- **Evidence:**

  ```
  > auditintel generate --seed 42            -> expected flags: 16
  > auditintel generate decisions --seed 42  -> Generated 293 decisions … expected review exceptions: 9
  > auditintel run config/controls/uar_quarterly.yaml
  Run UAR-Q_20261111T155348932979Z: PASSED
  > auditintel review prepare   -> NotImplementedError … exit=1
  > auditintel review ingest    -> NotImplementedError … exit=1
  > auditintel verify runs/UAR-Q_20261111T155348932979Z   -> PASS (6 checks), exit=0
  > auditintel package runs/UAR-Q_20261111T155348932979Z  -> Package written … (11 files), exit=0
  ```

  Decisions are ingested inside `run`, from whatever
  `data/synthetic/decisions_p1.csv` exists when the run starts.
- **Result:** Exception (H-01).

### Step 3: Run classification

- **Procedure:** inspected the walkthrough run's `manifest.json` against
  `git status`.
- **Evidence:** the manifest records `run_classification: development`
  and `code_identity: {git_head: 49b4386d…, dirty: true, src_sha256: e8e16c3c…}`.
  `git rev-parse HEAD` returns `49b4386d…`, and `git status --porcelain`
  shows 32 changed paths.
- **Result:** Pass.

### Step 4: Every scoping filter has a rationale, enforced

- **Procedure:** checked each filter in the config, then confirmed that a
  filter without a rationale is rejected.
- **Evidence:**
  - Config filters: `hris worker_type in [employee, contractor]`
    (rationale 169 chars) and `directory account_type not_in
    [disabled_placeholder]` (rationale 212 chars).
  - `pytest tests/test_config_schema.py::test_filter_without_rationale_is_rejected`
    → passed. A blank rationale fails pydantic validation.
- **Result:** Pass.

### Step 5: Self-review prevented structurally

- **Procedure:** reviewed `review/reviewer.py` and ran the escalation test
  and the population test.
- **Evidence:**
  - `test_reviewer.py::test_self_referential_manager_escalates_and_never_assigns_self`
    → passed.
  - Walkthrough run: 0 items assigned to their own holder (verify
    re-performance of the population passed).
  - Prevention is structural, but the escalation target differs from the
    narrative and is hard-coded (M-03).
- **Result:** Pass with exception (M-03).

### Step 6: Rubber-stamp threshold is configurable

- **Procedure:** checked where the thresholds come from.
- **Evidence:**
  - `config/controls/uar_quarterly.yaml:70-72` sets
    `review_thresholds: {rubber_stamp_min_items: 40, rubber_stamp_max_median_seconds: 5}`.
  - `review/pipeline.py:109-110` reads them with `config.review_thresholds[...]`.
    A missing key raises `KeyError` and the run fails. There is no silent
    default.
- **Result:** Pass.

### Step 7: Reconciliation at every hop

- **Procedure:** checked the walkthrough run's `reconciliation.csv`, and
  that a break fails the run.
- **Evidence:**
  - All 12 hops are OK: hris 201/201/201/201, directory 217×4, erp 79×4.
  - A break fails the run: see step 18 and
    `test_fault_injection.py::test_each_fault_fails_closed[control_total_mismatch]`.
  - The control-total *value* is recorded in the manifest, but the file it
    came from (`data/synthetic/<system>/control_totals.json`) is neither
    copied nor hashed into the run (M-02).
- **Result:** Pass with exception (M-02).

### Step 8: Every exclusion has a filter and rationale

- **Procedure:** selected every row in the walkthrough run's
  `exclusions.csv`.
- **Evidence:**
  - `exclusions.csv rows: 0`. The synthetic population contains no
    record either filter excludes.
  - The column contract (`filter_field`, `filter_value`, `rationale`) is
    proven only by `test_scoping.py::test_in_operator_excludes_records_outside_the_allowed_set`
    (passed), on hand-built records.
- **Result:** Pass, limited: this step has no population to examine end
  to end (L-02).

### Step 9: Duplicate identity key fails closed

- **Procedure:** injected a duplicate HRIS row into a copy of the data,
  following the shape of `tests/fixtures/faults/ambiguous_identity.csv`
  (`E5002` twice). The control total was adjusted so the duplicate is the
  only fault.
- **Evidence:**

  ```
  raised: AmbiguousIdentityError: ambiguous identity: duplicate identity key(s) in source: ['e1004']
  run directories kept: 1; manifest status=FAILED failure_reason="ambiguous identity: … ['e1004']"
  ```

- **Result:** Pass. The run names the key.

### Step 10: Unmapped status value fails closed

- **Procedure:** changed one HRIS status in a copy of the data to
  `Retired` (the fixture uses `Suspended`).
- **Evidence:**

  ```
  raised: MappingError: …\hris\p1.csv:3: unmapped value 'Retired' for field 'status' in system 'hris'
  manifest status=FAILED
  ```

- **Result:** Pass. The error names the value, field, row and file. The
  recorded `failure_reason` contains an absolute local path, including
  the Windows user folder (L-04).

### Step 11: Rule re-performance (R001-R005)

- **Procedure:** compared independent DuckDB SQL, written from
  `rule-specifications.md`, with `flags.csv`.
- **Evidence:** `auditintel verify` reported
  `checked: re-performance: 16 flags, exclusions, review population`
  with no mismatches. `test_reperform.py::test_reperform_imports_nothing_from_the_engine`
  passed (independence). Moving `dormant_days` to 89 or 91 changes
  exactly the planted R003 boundary accounts
  (`test_reperform.py::test_altered_threshold_changes_reperformed_flags`).
- **Result:** Pass. 0 missed, 0 extra.

### Step 12: Coverage and remediation re-performance

- **Evidence:** verify reported
  `checked: re-performance: 296 coverage rows, 9 review exceptions, 3 remediations`
  with no mismatches.
- **Result:** Pass.

### Step 13: One-byte tamper

- **Procedure:** flipped one byte at offset 200 of `review_coverage.csv`
  in a copy of the run, then ran the CLI.
- **Evidence:**

  ```
  Verify UAR-Q_20261111T155348932979Z: FAIL
    FAIL: hash mismatch: review_coverage.csv (manifest 03e07a710a6a..., actual 62d6ab4e1099...)
  exit=1
  ```

- **Result:** Pass.

### Step 14: Identical inputs, identical hashes

- **Evidence:**
  `run A UAR-Q_20261111T155348932979Z, run B UAR-Q_20261111T155451492492Z; artifacts=29; identical=True; differing artifacts: []`.
- **Result:** Pass.

### Step 15: Code change changes the `src/` hash

- **Procedure:** copied `src/` into a fresh git repository, recorded its
  code identity, appended a comment to `rules/uar_core.py`, and recorded
  it again.
- **Evidence:**

  ```
  before: e8e16c3c…080c dirty False
  after:  4bc0e74f…c8dd dirty True changed True
  ```

  The "before" hash equals the walkthrough run's recorded `src_sha256`,
  which independently confirms the manifest records the code that ran.
- **Result:** Pass.

### Step 16: Only a clean, tagged tree is `production`

- **Evidence:** the walkthrough run is `development` with a dirty tree
  (step 3). `test_code_identity.py::test_clean_tagged_tree_is_production`
  and `::test_dirty_tagged_tree_is_still_development` passed against
  isolated repositories. No production run exists yet. One requires
  Eddie to commit and tag.
- **Result:** Pass.

### Step 17: Logical access

- **Evidence:** the run was executed as `Eddie`. `icacls runs` shows
  `BUILTIN\Users:(RX)`, `NT AUTHORITY\Authenticated Users:(M)`, and
  Administrators/SYSTEM `(F)`. Any authenticated local user can therefore
  run every command and modify or delete evidence. Nothing in the engine
  restricts who runs `run`, `verify` or `package`.
- **Result:** Consistent with `limitations.md` ("Enforced logical access",
  "Object-lock / WORM"). No new finding.

### Step 18: Failed runs are retained and logged

- **Procedure:** (a) control-total mismatch; (b) a reference-data file
  whose approval sidecar is missing.
- **Evidence:**

  ```
  (a) ReconciliationError: … 'directory' at hop 'control_total_vs_raw_count': control_total=219 != raw_row_count=217
      run directories kept: 1; manifest status=FAILED; last log line status=FAILED step=finalize
      verify: "run status is FAILED: …"
  (b) FileNotFoundError: … no_metadata_register.meta.yaml
      run directories kept: 1; manifest.json present: False
      last log line: {"status": "PASSED", "step": "start_run", …}
  ```

- **Result:** (a) Pass. (b) **Exception** (M-01): the run is kept, but
  it has no manifest and its log's last word is `PASSED`.

### Step 19: Environment recorded

- **Evidence:** the manifest records `requirements_lock_sha256: dd18ef3e…c7be`
  (equal to `sha256sum requirements.lock`) and `python_version: 3.12.16`.
  `pip freeze` matched the lock file exactly at the time of the review.
  The engine records the lock file's hash; it does not itself verify that
  the installed environment matches it.
- **Result:** Pass.

## Findings

### H-01 (High): The review step is not evidenced as its own, bound operation

- **Condition:**
  - `auditintel review prepare` and `review ingest` are unimplemented
    stubs (exit 1).
  - No run produces per-reviewer packets. `write_reviewer_packets` is
    never called outside tests.
  - Decisions are ingested inside `auditintel run`, from whichever
    decision file exists when the run starts. The file carries no
    reference to the review population, run ID or population hash it was
    made against.
- **Criteria:** the control narrative's "Evidence Retained" (per-reviewer
  packets, ingested decisions); PLAN.md T1.9/T1.10 Build
  (`review prepare`, `review ingest`, packets); PCAOB Staff Audit
  Practice Alert No. 11 (the information a reviewer uses must be shown
  complete and accurate, and the review must be evidenced).
- **Cause:** T1.9 and T1.10 built and tested the library functions; the
  CLI wiring folded review into `run`, and the prepare/ingest split was
  never built.
- **Effect:** nothing proves that reviewers decided on the population that
  was reconciled. A decision file prepared against a different or
  earlier population is accepted as long as the account keys match, and
  its coverage, non-response and timeliness results are then reported as
  if it were the right one.
- **Recommendation:**
  - Implement `review prepare <run>`: write packets into the run being
    prepared, hashed in its manifest.
  - Implement `review ingest`: accept decisions only when they cite the
    prepared run ID and population hash; fail closed on a mismatch.
  - Record the link between decision ingestion and the prepared run in
    the manifest.

### H-02 (High): The engine ignores the control config's extraction parameters and names systems in code

- **Condition:**
  - `PopulationConfig.current_path`, `prior_path`, `follow_up_path` and
    `control_total_path` are declared and validated, but never read.
  - The engine reads a fixed layout (`data_dir/<system>/p1.csv`,
    `p1_accounts.csv`, `p0_roles.csv`, `control_totals.json`) and branches
    on the literal system names `hris`, `directory` and `erp`:
    `engine/run_control.py:47-63, 118, 146-151`;
    `review/pipeline.py:34-49`; `rules/pipeline.py:33, 51-65`.
- **Criteria:** CLAUDE.md rule 8 ("Engine code never names a specific
  system"). IPE extraction parameters must be accurate: the config is
  hashed into every manifest as the run's parameters.
- **Cause:** a Phase 1 shortcut recorded in a `run_control.py` docstring
  ("Phase 1 doesn't yet honor arbitrary per-population paths"), never
  turned into a task.
- **Effect:**
  - The configuration presented as the run's extraction parameters can
    differ from what was actually read, and no check fails. The memo's
    per-source file name and hash are accurate, but the config is not.
  - A fourth system needs engine code changes, contradicting the
    system-agnostic design. T1.5's "new system with only a mapping file"
    holds at the connector level only.
- **Recommendation:**
  - Resolve every population and control-total path from config.
  - Choose identity versus account behavior from the mapping's target,
    not the system name.
  - Move the entitlement export into config as a population attribute.
  - Add a test that a renamed system runs end to end with config changes
    only.

### M-01 (Medium): A failure before the guarded section leaves no manifest

- **Condition:** `RunContext.start` creates the run directory, then copies
  inputs, outside `run_control`'s try/finalize. A missing approval sidecar
  raises `FileNotFoundError` there. The run directory is kept, with no
  `manifest.json`, and `run_log.jsonl`'s only entry is
  `start_run PASSED`. `finalize` would also fail in that state, because it
  hashes the same missing file.
- **Criteria:** CLAUDE.md rule 5 ("Failed runs are kept and logged");
  attribute A16.
- **Cause:** input copying was added to `start` in T1.11, before the
  guarded block.
- **Effect:** the operational record of the failed run is misleading. It
  is detected (the CLI exits 1, and verify reports `manifest.json is
  missing`), but not evidenced as a failure.
- **Recommendation:** perform input copying and validation inside the
  guarded section. Make `finalize` record unreadable inputs as null with a
  reason, so a FAILED manifest is always written. Add the
  missing-sidecar case to `test_fault_injection.py`.

### M-02 (Medium): The independent control-total source is not retained

- **Condition:** each population's control total is read from
  `control_totals.json`, and only the integer value is stored in the
  manifest. The file is not copied into `inputs/` or hashed.
- **Criteria:** IPE completeness: the auditor must be able to inspect the
  independent source a completeness assertion relies on (test program
  step 7; attribute A01).
- **Cause:** not in T1.11's input-copy list.
- **Effect:** a completeness conclusion rests on a value whose source
  cannot be re-examined from the evidence.
- **Recommendation:** copy and hash the control-total file(s) into
  `inputs/`. Have verify agree the manifest value to the copied file.

### M-03 (Medium): Self-review escalation differs from the narrative, and the fallback reviewer is hard-coded

- **Condition:** the narrative says escalate "to that reviewer's own
  manager". The engine escalates to `FALLBACK_REVIEWER_EMAIL`, a constant
  in `review/reviewer.py:23`.
- **Criteria:** the control narrative (walkthrough step 1); CLAUDE.md
  rule 8 (reviewer assignments belong in config).
- **Cause:** T1.9 found that self-review can only arise from a
  self-referential `manager` field, where "the reviewer's own manager" is
  the same person. It chose a fallback but did not update the narrative
  or move the fallback to config.
- **Effect:** an auditor would record a walkthrough exception (design
  differs from documentation). Changing the escalation reviewer needs a
  code change.
- **Recommendation:** move the fallback reviewer to approved, versioned
  reference data (or config). Update the narrative to describe the actual
  design and why.

### L-01 (Low): Remediation SLA basis

- **Condition and effect:** the SLA is counted in calendar days where the
  narrative says business days, and it is evaluated at a derived date,
  not the P2 extract date. Calendar days are conservative: they flag
  more, never fewer.
- **Recommendation:** record the P2 extract date with the follow-up
  extract. Settle calendar versus business days in the narrative.

### L-02 (Low): Scoping exclusions never exercised end to end

- **Condition and effect:** the synthetic population contains nothing
  that the configured filters exclude. The exclusion path through a run
  (`exclusions.csv`, the memo, the re-performance exclusion comparison)
  has never seen a real row.
- **Recommendation:** plant at least one excluded record (for example a
  `disabled_placeholder` directory account) in the generator and answer
  key.

### L-03 (Low): Narrative says the package lives under `runs/<run_id>/`

- **Condition and effect:** the package is written to `packages/`, which
  is correct for immutability. The narrative is stale.
- **Recommendation:** update "Evidence Retained".

### L-04 (Low): Evidence contains absolute local paths

- **Condition and effect:** `failure_reason` and `sources[].file_path`
  hold absolute paths that include the local Windows user folder. The
  evidence is less portable, and it records machine details it doesn't
  need.
- **Recommendation:** record paths relative to the data root.

### L-05 (Low): Rules and review re-read sources after snapshotting

- **Condition:** `evaluate_control`, `build_review_population_for_control`
  and `ingest_decisions_for_control` re-pull CSVs from `data_dir` instead
  of using the records already snapshotted and reconciled.
- **Effect:** a file changed mid-run could produce flags from bytes other
  than the snapshot's. Verify's re-performance from snapshots would
  detect this after the fact.
- **Recommendation:** pass the reconciled records through the pipeline.
  This is likely resolved as part of H-02.

### L-06 (Low, found after the review in T1.15): The code identity depended on the install, not only the code

- **Condition:** `hash_source_tree` hashed every file under `src/`,
  including `src/auditintel.egg-info/`, which `pip install -e` writes and
  whose content varies by install. It also hashed raw bytes, so a CRLF
  checkout (`core.autocrlf`, which this repository uses on Windows) and
  an LF checkout of the same commit would differ. The T1.15 fresh-copy
  quickstart showed it: two copies of identical code produced
  byte-identical evidence (38 of 38 artifacts) but different
  `src_sha256`.
- **Criteria:** attribute A15 (each run records the exact code it ran
  under); test-program step 15.
- **Cause:** step 15 tested that a code change *changes* the hash. It
  never tested that *unchanged* code keeps it, across environments.
- **Effect:** a false mismatch. An auditor comparing a production run's
  `src_sha256` with the reviewed code's would see a difference where
  there is none. It never produces a false match.
- **Recommendation and status:** **remediated in T1.15.** Build output
  (`*.egg-info/`, `__pycache__/`) is excluded and CRLF is normalized to
  LF before hashing. Tests:
  `test_code_identity.py::test_src_hash_ignores_install_metadata_and_bytecode`
  and `::test_src_hash_is_line_ending_independent`. Re-test: the repo and
  the fresh copy now both hash to `7154a712…0e81`.

## Remediation Tasks Raised

Per PLAN.md, each High and Medium finding has a `T1.14.x` task in
`PLAN.md`: T1.14.1 (H-01), T1.14.2 (H-02), T1.14.3 (M-01), T1.14.4
(M-02), T1.14.5 (M-03). Low findings are either addressed alongside a
related task or documented in `limitations.md` during T1.14.

## Re-test Results

Performed 2026-11-11 in T1.14, after remediation tasks T1.14.1-T1.14.5.
These runs used the same scratch-copy approach as the original steps.
Code state: HEAD `49b4386` plus the uncommitted T1.11-T1.14 changes, so
the runs are `development`.

### Finding status

| Finding | Status | Re-test evidence |
| --- | --- | --- |
| H-01 | **Remediated** (T1.14.1) | Steps 1 and 2 re-performed below; decisions bound to another population or to none fail closed |
| H-02 | **Remediated** (T1.14.2) | Renamed-system run and static scan pass; config paths are the paths read |
| M-01 | **Remediated** (T1.14.3) | Missing-sidecar run now has a FAILED manifest and a FAILED final log line |
| M-02 | **Remediated** (T1.14.4) | Control-total files retained and hashed; verify agrees each total to its file |
| M-03 | **Remediated** (T1.14.5) | Escalation reviewer is `escalation_reviewer` in the control config; narrative revised |
| L-01 | Accepted | `limitations.md` ("Accepted from the Phase 1 Readiness Review") |
| L-02 | Accepted | `limitations.md`. The re-test found the root cause: both filters exclude values the common model cannot represent |
| L-03 | Remediated | Narrative "Evidence Retained" now describes the prepare/ingest runs and `packages/` |
| L-04 | Partly remediated, rest accepted | Source paths in the manifest are now data-root-relative; exception text may still contain absolute paths (`limitations.md`) |
| L-06 | Remediated (T1.15) | Found by the T1.15 fresh-copy quickstart; see finding L-06 |
| L-05 | Remediated (with H-02) | Rules and review consume the snapshotted, reconciled records (`engine/populations.py`) |

No High finding remains open.

### Step 2 (re-test): full cycle via the CLI

```
> auditintel generate --seed 42                                   -> expected flags: 16
> auditintel review prepare config/controls/uar_quarterly.yaml
Run UAR-Q_20261111T161602154232Z: PASSED
  review population: 296 items, 6 reviewer packets, sha256 fc5ac3cddd07f5303eae2006f841a697a4ec4dc534cdb7ebc48fcf5fb12e78fa
> auditintel generate decisions --seed 42 --review-run runs/UAR-Q_20261111T161602154232Z
Generated 293 decisions … expected review exceptions: 9
> auditintel review ingest config/controls/uar_quarterly.yaml data/synthetic/decisions_p1.csv
Run UAR-Q_20261111T161605190441Z: PASSED
  review population: 296 items, 6 reviewer packets, sha256 fc5ac3cd…78fa
  decisions ingested: 296 coverage rows, 9 review exceptions
> auditintel verify runs/UAR-Q_20261111T161602154232Z   -> PASS
> auditintel verify runs/UAR-Q_20261111T161605190441Z
Verify UAR-Q_20261111T161605190441Z: PASS
  checked: manifest schema
  checked: hashes (38 artifacts)
  checked: reconciliation
  checked: control totals agree to retained source files
  checked: reference data approval effective on as_of_date
  checked: review packets (6) cover the population once
  checked: re-performance: 16 flags, exclusions, review population
  checked: decisions bound to the review population
  checked: re-performance: 296 coverage rows, 9 review exceptions, 3 remediations
> auditintel package runs/UAR-Q_20261111T161605190441Z   -> Package written … (11 files)
```

**Result:** Pass. Every command in the narrative's cycle exists and
produces the evidence the narrative names, including per-reviewer packets
and decisions bound to the population.

### Step 1 (re-test): narrative vs. engine

- The narrative's self-review escalation now describes the configured
  `escalation_reviewer` and why.
- "Evidence Retained" describes the two runs and `packages/`.
- The remediation SLA paragraph states the calendar-day basis.

**Result:** Pass.

### H-01 negative re-tests

```
decisions made against a different population (E1001's manager changed after the packets went out):
  raised DecisionBindingError: …\inputs\decisions.csv:1: decision cites review population 'fc5ac3cddd0…', but this run's review population is …
  manifest: FAILED; last log: finalize FAILED; rejected decision file retained: inputs/decisions.csv
decisions with no population citation:
  raised DecisionBindingError: …:1: decision cites review population '(blank)', …
  manifest: FAILED; last log: finalize FAILED; rejected decision file retained: inputs/decisions.csv
```

Automated: `test_fault_injection.py::test_each_fault_fails_closed[unbound_decisions]`,
`[decisions_for_another_population]`, and
`test_run_control.py::test_run_never_picks_up_a_decision_file_implicitly`.

### H-02 re-test

- `test_run_control.py::test_a_renamed_system_runs_with_config_changes_only`
  passed. `directory` was renamed to `corp_directory` in the data layout,
  mapping, reference data and config, with no code change, and produced
  the same 16 flags and 296 items, then verified PASS.
- `test_run_control.py::test_no_system_names_in_engine_code` passed. On
  its first run it found three further `"erp"` literals in
  `rules/uar_core.py` (R003-R005 scoping) that the original review had
  missed. Those rules are now scoped by `RuleContext.entitlement_systems`,
  taken from the config's `entitlements:` declarations, with a new test
  that the scope follows configuration.
- Manifest sources now record the configured, data-root-relative path:
  `hris: file_path=hris/p1.csv control_total=201 from inputs/control_totals/hris/control_totals.json[p1]`.

### Step 18 (re-test): missing approval sidecar

```
raised FileNotFoundError: … no_metadata_register.meta.yaml
manifest: FAILED; last log: finalize FAILED
```

**Result:** Pass (M-01 closed). Automated:
`test_fault_injection.py::test_each_fault_fails_closed[missing_approval_sidecar]`.

### Step 7 (re-test): control-total source retained

```
tamper inputs/control_totals/directory/control_totals.json in a copy of the ingest run:
  FAIL: hash mismatch: inputs/control_totals/directory/control_totals.json (…)
  FAIL: directory: manifest control total 217 does not match inputs/control_totals/directory/control_totals.json['p1'] = 218
```

**Result:** Pass (M-02 closed).

### Steps 9-16 and 19

These steps were re-confirmed by the full automated suite
(`pytest -q`: 217 passed), which covers them in
`test_fault_injection.py`, `test_reperform.py`, `test_verify.py` and
`test_code_identity.py`. Two fresh prepare+ingest pairs have identical
artifact hashes
(`test_verify.py::test_two_fresh_runs_have_identical_content_hashes`).
