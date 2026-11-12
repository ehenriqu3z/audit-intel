# Project Plan: Audit Intelligence Engine

Claude Code does one task per loop iteration (see `CLAUDE.md`). Only Eddie changes a phase gate. Claude never commits. Every iteration ends with `COMMIT_HANDOFF.md`.

## Phase gates

| Phase | Name | Gate |
| --- | --- | --- |
| 1 | Audit-grade deterministic engine on synthetic data | DONE |
| 2 | Client customization | **OPEN** |
| 3 | First real API connector (Fastrics sandbox) | CLOSED |
| 4 | Review delivery adapter (Excel / SharePoint) | CLOSED |
| 5 | Local MCP review server (read-only), ready for demo | CLOSED |
| 6 | Client-hosted package and enforced ITGCs | CLOSED |

**Roadmap decisions (Eddie, 2026-11-11):**
- **Client-ready UAR first.** Every phase must move toward "run a real client's quarterly UAR and hand the auditor the evidence package." The old eval-harness, drafting, second-control and SoD phases are parked (see "Parked") until a client or deal needs them.
- **MCP before the demo.** The read-only MCP server (Phase 5) comes before packaging and deployment.
- **Client-hosted.** The engine runs inside each client's environment, with the client's service accounts and secrets in the client's vault. Fastrics never holds client credentials or data. Development and demos run in a **Fastrics sandbox** (Fastrics-licensed Microsoft 365 / SharePoint / Entra demo environment) loaded with synthetic data only.
- **First real target system:** TBD. Phase 3 develops against the Fastrics sandbox until a client system is chosen.

---

## Phase 1: Audit-grade deterministic engine on synthetic data

**Goal:** a synthetic quarterly UAR that would survive an external IT audit walkthrough. This means:
- Proven population completeness and accuracy.
- Traceable, independently re-performed rule logic.
- Full-population review with reviewer-appropriateness checks.
- Closed-loop remediation.
- Tamper-evident, reproducible evidence mapped to control attributes.

**Phase exit test (all must hold):**
1. `generate`, `run`, `review`, `verify` and `package` run end to end, and `verify` prints `PASS`.
2. Flags exactly match the answer key: 0 missed, 0 extra. The DuckDB re-performance produces identical flags.
3. Every source population reconciles to an independent control total, and every excluded record appears in the exclusion log with a reason.
4. Review coverage is 100%. Every planted review exception (self-review, late, non-response, rubber-stamping, unremediated revoke) is detected.
5. Fault-injection tests fail closed. These cover a dropped row, an unmapped status, an ambiguous match, a stale register, a tampered file and a control-total mismatch.
6. Two fresh runs produce identical content hashes, and a run from an uncommitted working tree is labeled `development`.
7. `docs/audit/AUDIT_REVIEW.md` has no open High findings.
8. `pytest -q` and `ruff check .` are clean, and every task has a learning doc.

### T1.1 Project scaffold and reproducible environment
- **Status:** DONE | **Attempts:** 1 | **Depends on:** none
- **Build:**
  - `pyproject.toml` with the `auditintel` package, a `src/` layout and `[dev]` extras, plus a ruff config.
  - A pinned `requirements.lock`.
  - Extend `.gitignore`.
  - The folder layout from `CLAUDE.md`.
  - A Typer CLI with stubs for `generate`, `run`, `review`, `verify` and `package`.
  - A smoke test.
- **Done when:** `pip install -e ".[dev]"` succeeds; `auditintel --help` lists all five commands; tests and ruff are clean; `COMMIT_HANDOFF.md` is produced.
- **Learning doc:** `01-project-structure.md` covers packages, editable installs, lock files, and why a pinned environment matters for re-performance.

### T1.2 Audit design documents (audit-first)
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.1
- **Build these in `docs/audit/`:**
  - `control-narrative.md`: the synthetic control UAR-Q.
    - Control objective; frequency (quarterly); control owner role.
    - In-scope systems and the authoritative source (HRIS).
    - Review population, which is **all** accounts and entitlements, with flags as prioritization only.
    - Reviewer assignment: manager per HRIS, or application owner for service and privileged accounts.
    - Investigation criteria; review window (the control-owner-defined number of business days); remediation SLA; escalation of non-response.
    - Evidence retained.
  - `risk-control-matrix.md`: risks to the tool itself, each with its mitigating design feature and test. Cover at minimum:
    - Incomplete extraction; mis-scoped filters; transformation loss.
    - Mapping error; identity mismatch; incorrect rule logic.
    - Unapproved reference data; inappropriate reviewer or self-review; incomplete or untimely review; rubber-stamping.
    - Unremediated revocations; unauthorized code or config change; evidence tampering; non-reproducibility.
    - Lost or failed runs; timing (as-of drift).
    - AI output relied on as the control (future phases).
  - `attribute-matrix.md`: control attributes (IDs `A01`, `A02` and so on). Each row gives the attribute, the evidence artifact, the producing component, the automated test that proves it, and status (`planned` / `built`).
  - `test-program.md`: the program an external IT auditor would run. It covers walkthrough, design assessment, IPE completeness and accuracy, re-performance, ITGC tests (change management, logical access, operations), and sample sizes stated for a quarterly control.
  - `limitations.md`: what Phase 1 does not yet cover. Examples are enforced logical access, object-lock storage, real APIs and segregation of duties.
- **Done when:** `tests/test_audit_docs.py` confirms each doc has its required sections; every RCM risk maps to at least one attribute; every attribute has a planned test reference.
- **Learning doc:** `02-sox-itgc-and-ipe-primer.md` covers ICFR, ITGCs vs application controls, IPE completeness and accuracy, management review precision, and why the tool itself becomes in scope.

### T1.3 Common data model, config and reference-data schemas
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.2
- **Build pydantic models for:**
  - `Identity`: id, status, hire, termination and rehire dates, department, prior department, manager, worker type.
  - `Account`: system, account id, identity key, status, account type, last login, created date.
  - `Entitlement`: system, account id, entitlement, privileged flag.
  - `ControlConfig`:
    - Control id and version; `as_of_date`; review window start and end; remediation SLA days.
    - Populations, each with system, connector, mapping, current, prior and follow-up paths, a control-total path, and **scoping filters, each with a written rationale**.
    - Rule pack name and version, and `rule_params`.
    - Reference-data paths.
  - Reference-data metadata headers: `version`, `approved_by` (role), `approved_on`, `effective_through`. Reference data covers the service-account register, privileged catalog, department-to-entitlement map and application-owner map.
  - A sample `config/controls/uar_quarterly.yaml`.
- **Done when:** tests accept the sample config and reject each of the following:
  - A missing field.
  - An unknown rule pack.
  - A filter without a rationale.
  - Reference data missing approval metadata, or past `effective_through` relative to `as_of_date`.
  - A review window that ends before `as_of_date`.
- **Learning doc:** `03-common-data-model-and-reference-data.md` covers why a shared model makes the engine system-agnostic, and why registers and catalogs are IPE too.

### T1.4 Synthetic generator, answer key and fault fixtures
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.3
- **Build:** `auditintel generate --seed <n>`, producing three periods: P0 (prior), P1 (current, under review) and P2 (follow-up, for remediation checks).
  - **Systems:**
    - HRIS: about 200 identities, including contractors, a leave of absence, a rehire and a same-day termination.
    - Directory: Entra-like, about 220 accounts, with its own column names.
    - ERP: about 80 accounts, plus a roles table, with codes such as `A`/`I`/`L` and different column names again.
  - **Control totals per system per period:** `control_totals.json`, simulating a count reported by the system independently of the extract (for example, an admin-console user count).
  - **Reference data with approval metadata.**
  - **Answer key:** `expected_flags.json` and `expected_review_exceptions.json`.
  - **Planted access anomalies (P1):**
    - R001 terminated but active: 3 in directory, 2 in ERP. Include one terminated *on* `as_of_date` and one rehire who must **not** flag.
    - R002 orphan account not in the service register: 2 in directory, 1 in ERP. Include 2 registered service accounts that must **not** flag.
    - R003 privileged and dormant: 2 in ERP. Include one at exactly `dormant_days` (must **not** flag), one at `dormant_days + 1` (flags), and one privileged account that has never logged in (flags).
    - R004 mover retaining an old-department entitlement: 2 in ERP.
    - R005 entitlement added since P0: 4 in ERP, including 1 privileged.
    - Noise that must **not** flag: ID case and whitespace differences, status synonyms, and a contractor with a valid end date.
  - **Decision simulator:** `auditintel generate decisions`, writing a P1 reviewer decision file. Planted review exceptions:
    - A reviewer certifying their own account (self-review).
    - 2 decisions after the window (late).
    - 3 accounts with no decision (non-response).
    - 1 reviewer approving more than 40 items with a median under 5 seconds (rubber-stamp pattern; threshold in config).
    - 2 revokes that are removed in P2, and 1 revoke still present in P2 (unremediated).
    - 1 decision made by a reviewer who is not the assigned reviewer.
  - **Fault fixtures** under `tests/fixtures/faults/`: an unmapped status value, a duplicate identity key causing an ambiguous match, a control total that does not match the extract, a stale register, and a malformed date.
  - `data/synthetic/README.md` documents everything.
- **Done when:** the same seed produces byte-identical outputs (SHA-256 test); answer-key counts match the spec; all emails end in `@example.com`; no wall-clock timestamps appear in any generated file.
- **Learning doc:** `04-synthetic-data-answer-keys-and-negative-tests.md` covers seeded randomness, why "must not flag" cases matter as much as hits, and boundary testing.

### T1.5 Connectors and strict mappings
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.4
- **Build:**
  - A `Connector` base class with `pull(population) -> PullResult`. `PullResult` holds:
    - The records.
    - A source descriptor: system, connector type, file path, source-file SHA-256, and the exact filters with their rationale.
    - Raw row count, start and end times.
  - A `CsvConnector`.
  - Mapping YAMLs for HRIS, directory and ERP covering column maps, value synonym maps and ID normalization.
  - **Strict mode:** any source value not in the synonym map fails the run with the value and row reference.
  - A mapping coverage report: each source value, its canonical value and its count.
- **Done when:**
  - All three systems load into the common model.
  - A temporary fourth system loads using only a new mapping file.
  - The unmapped-status fixture fails closed with a clear message.
  - The coverage report is deterministic.
- **Learning doc:** `05-connectors-and-strict-mappings.md` covers the adapter pattern, why a silent mapping default is a classic IPE failure (for example `I` mapped to active), and how API connectors will plug in.

### T1.6 Snapshots, manifest, run log and code identity
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.5
- **Build:**
  - Write deterministic Parquet snapshots to `runs/<run_id>/snapshots/`.
  - `manifest.json` (with a JSON Schema) records:
    - `run_id`, control id and version, `as_of_date`.
    - Hashes of the config, each mapping file and each reference-data file.
    - `code_identity`: git HEAD, a dirty flag, and a SHA-256 over all files in `src/`.
    - The `requirements.lock` hash and the Python version.
    - Per-source descriptor, raw count, snapshot hash and control total.
    - Status, and `run_classification`: `production` only when the tree is clean and HEAD has a tag, otherwise `development`.
  - `run_log.jsonl` with timestamped step events, including failures.
  - Refuse to write into an existing run directory, and keep failed runs.
- **Done when:**
  - Identical inputs produce identical snapshot hashes.
  - The manifest validates against its schema.
  - Overwriting a run directory raises an error.
  - A failed run still leaves a manifest with `FAILED` and a log.
  - A dirty tree is labeled `development`.
- **Learning doc:** `06-evidence-hashes-manifests-and-code-identity.md` covers what a hash proves and what it does not, why development and production runs must be distinguishable, and how this supports change-management testing.

### T1.7 Normalize, match, reconcile and exclusions
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.6
- **Build:**
  - Apply scoping filters and write `exclusions.csv`, one row per excluded record with the filter and its rationale.
  - Normalize into the common model.
  - Match identities by normalized key, and write `match_report.csv` (matched, unmatched, ambiguous). Ambiguous matches fail closed.
  - Reconcile at every hop, per system:
    1. Control total = raw extract count.
    2. Raw count = snapshot rows.
    3. Snapshot rows = in-scope rows + excluded rows.
    4. In-scope rows = normalized rows.
  - Write `reconciliation.csv`. Any break means `FAILED` and a non-zero exit.
- **Done when:** a clean run reconciles; the dropped-row, ambiguous-match and control-total-mismatch fixtures each fail closed with the failing hop named.
- **Learning doc:** `07-completeness-reconciliation-and-exclusions.md` covers why reconciling a pull to itself is circular, why independent control totals matter, and how exclusions answer "was the population scoped correctly?"

### T1.8 Rule pack v1 with specifications
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.7
- **Build:**
  - `docs/audit/rule-specifications.md`. For each rule: objective, risk addressed, logic in plain language, parameters, boundary behavior, data fields used, and known limitations.
  - A rule registry and `uar_core` v1.0.0 with rules R001 to R005, each a pure function that implements its spec exactly.
  - Each flag holds `rule_id`, `rule_version`, `system`, `account_id`, `identity_id`, and `inputs` (the exact field values used).
  - Write sorted `flags.parquet` and `flags.csv`, with hashes recorded in the manifest.
- **Done when:**
  - Each rule has tests covering positives, negatives and boundaries (exactly `dormant_days`, a termination on `as_of_date`, a rehire, a never-logged-in account, service-account exclusion and ID noise).
  - End-to-end flags equal the answer key.
  - Every flag's `inputs` are sufficient to re-derive the flag by hand.
- **Learning doc:** `08-rules-specs-and-traceability.md` covers spec-to-code-to-test traceability, versioning, and why stored inputs answer the accuracy assertion.

### T1.9 Review population and reviewer assignment
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.8
- **Build:**
  - `auditintel review prepare` builds the full review population: every in-scope account and entitlement, with any flags attached as priority.
  - Assign reviewers from the HRIS manager or the application-owner map.
  - **Self-review prevention:** if the assigned reviewer is the account holder, escalate to that reviewer's manager and log it.
  - Privileged accounts go to the application owner.
  - Write deterministic per-reviewer review packets (CSV) and `review_population.csv` with its hash recorded in the manifest.
- **Done when:**
  - The review population equals every in-scope account, reconciled.
  - No reviewer is assigned their own account.
  - Every privileged account goes to an app owner.
  - Assignment is deterministic.
- **Learning doc:** `09-review-population-and-reviewer-appropriateness.md` covers why reviewing only flagged items fails the precision test, and the independence and self-review requirements.

### T1.10 Decision ingestion, coverage, timeliness and remediation
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.9
- **Build:**
  - `auditintel review ingest` validates decisions:
    - The schema covers reviewer identity, decision (`retain` / `revoke` / `modify`), timestamp and comment.
    - The decider must be the assigned reviewer.
  - Produce `review_coverage.csv` covering:
    - Every item decided or marked non-response.
    - Timeliness against the window.
    - Rubber-stamp pattern detection, with thresholds from config.
  - Produce `remediation.csv`: every revoke checked against the P2 extract and the SLA, with status `remediated`, `open` or `late`.
  - Produce `review_exceptions.csv`.
- **Done when:** detected review exceptions exactly equal `expected_review_exceptions.json`, and coverage reconciles to the review population.
- **Learning doc:** `10-evidence-of-review-and-closed-loop-remediation.md` covers what "evidence of review" means to an auditor, why decisions need identity and timestamps, and why remediation must be verified rather than assumed.

### T1.11 Verify and independent re-performance
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.10
- **Build:**
  - `src/auditintel/reperform/` re-implements R001 to R005 and the review-coverage checks in DuckDB SQL, written from `rule-specifications.md` and **not** by translating the Python.
  - `auditintel verify runs/<id>` does the following:
    - Recomputes every hash.
    - Validates the manifest schema.
    - Re-checks the reconciliation records.
    - Runs re-performance and compares flags.
    - Confirms reference-data approval was effective on `as_of_date`.
    - Prints `PASS`, or `FAIL` with each reason.
- **Done when:**
  - A one-byte tamper causes `FAIL` naming the file.
  - A deliberately altered rule threshold in a test copy causes a re-performance mismatch.
  - Two fresh runs have identical content hashes.
  - Re-performance matches on the clean run.
- **Learning doc:** `11-reperformance-and-tamper-evidence.md` covers how auditors re-perform, why an independent implementation catches errors a single implementation hides, and the limits of hash-based tamper evidence without object lock.

### T1.12 Evidence package and attribute mapping
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.11
- **Build:** `auditintel package runs/<id>` writes `evidence/` containing:
  - `EVIDENCE_INDEX.md`: each artifact with its hash, which attribute IDs it supports, and how to re-perform it.
  - `completeness_accuracy_memo.md`: generated from manifest data, stating extraction parameters, control totals, exclusions and reconciliation results.
  - CSV copies of all reports.
  - Update `attribute-matrix.md` statuses to `built` with test references.
- **Done when:** every attribute in the matrix is either `built` with a passing test and an evidence artifact, or listed in `limitations.md` with a rationale.
- **Learning doc:** `12-the-evidence-package.md` covers how an auditor uses the package, and how it maps to a walkthrough and testing workpaper.

### T1.13 System audit (readiness review)
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.12
- **Build:** act as a skeptical external IT auditor and execute `docs/audit/test-program.md` against the built system. Write `docs/audit/AUDIT_REVIEW.md` covering:
  - For each test step: procedure, evidence examined (with the command and its output), result.
  - Findings rated High, Medium or Low, each with condition, criteria, cause, effect and recommendation.
  - Do **not** fix anything in this task.
  - State plainly that this is a self-assessment by the system's builder and **not** independent assurance.
  - Add a remediation task `T1.14.x` to this plan for each High or Medium finding.
- **Done when:** every test-program step has a recorded result and evidence reference; findings are logged; remediation tasks exist.
- **Learning doc:** `13-auditing-the-auditor-tool.md` covers how findings are written, how severity is judged, and why independence matters.

### T1.14 Remediate findings and re-test
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.13
- **Build:** work each `T1.14.x` subtask, then re-run the affected test-program steps and update `AUDIT_REVIEW.md` with the re-test results. Findings not fixed are documented, with a rationale, in `limitations.md`.
- **Done when:** no open High findings remain; every Medium is remediated or accepted with a rationale; the full phase exit test passes.
- **Remediation subtasks** (raised by T1.13, `docs/audit/AUDIT_REVIEW.md`):
  - **T1.14.1 (H-01) Bound review prepare/ingest.** `auditintel review prepare <config>` writes deterministic per-reviewer packets into a run, hashed in its manifest, each row citing the review-population SHA-256; `auditintel review ingest <config> <decisions.csv>` rebuilds the population from the same inputs and accepts decisions only if every row cites that SHA-256, fails closed on mismatch, and records the binding in the manifest. *(As built: bound by population content hash rather than prepared-run ID. The hash identifies the prepared run, and it also catches sources that changed after the packets went out, which a run-ID citation would not.)* Done when: an ingest against a different population fails closed; packets appear in `EVIDENCE_INDEX.md`; re-test of steps 1 and 2 passes.
  - **T1.14.2 (H-02) Config-driven extraction, no system names in engine code.** Resolve every population/control-total/follow-up path from `PopulationConfig`; decide identity vs. account from the mapping target; move the entitlement export into config; pass snapshotted records through rules and review (also closes L-05). Done when: a renamed system runs end to end with only config/mapping changes, and a static test finds no system-name literals in `engine/`, `rules/`, `review/`.
  - **T1.14.3 (M-01) Always write a FAILED manifest.** Input copying/validation moves inside the guarded section; `finalize` tolerates unreadable inputs. Done when: the missing-sidecar fault yields a FAILED manifest and a FAILED log line.
  - **T1.14.4 (M-02) Retain the control-total source.** Copy and hash control-total files into `inputs/`; verify agrees manifest values to them. Done when: tampering the copied control-total file fails verify.
  - **T1.14.5 (M-03) Escalation reviewer in reference data; narrative aligned.** Fallback reviewer moves to approved, versioned reference data *(as built: the control config's required `escalation_reviewer`, which is versioned, hashed and copied into every run like the rest of the control owner's settings)*; narrative updated to the actual design and rationale. Done when: no reviewer identity literal remains in `review/`; narrative and engine agree.
- **Learning doc:** `14-remediation-and-retest.md`.

### T1.15 Phase 1 wrap-up
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T1.14
- **Build:**
  - A README quickstart.
  - Current versions of `docs/learning/00-index.md` and `docs/audit/` docs.
  - `PHASE1_REPORT.md` covering what was built, exit-test results with command output, open limitations, assumptions made, and recommended changes to Phase 2.
- **Done when:** the quickstart runs end to end in a fresh temporary copy, and every exit-test criterion holds. Then write `PHASE_COMPLETE`.
- **Learning doc:** `15-phase-1-recap.md`, with a Mermaid diagram of the run and evidence flow.

---

## Phase 2: Client customization

**Goal:** a second client's UAR variant runs on the same code through config and reference data only, and the evidence shows exactly how it differs. (In `docs/learning/00-map.md` terms: the Engine plus config; no new boxes.)

**Phase exit test (all must hold):**
1. A client-variant config (different decision labels, business-unit reviewer routing, an overridden threshold, a disabled rule with rationale) runs `review prepare`, `review ingest`, `verify` and `package` end to end.
2. `uar_core` on the standard config still matches the answer key exactly, and DuckDB re-performance agrees under both configs.
3. Every customization appears in the manifest and the evidence index.
4. Faults fail closed: an unknown rule setting, a rule disabled without rationale, a decision label not in the configured list, and a routing field missing from the owner map.
5. A run written before this phase and a run written after both `verify` PASS.
6. `pytest -q` and `ruff check .` are clean, and every task has a learning doc.

### T2.1 Manifest schema version
- **Status:** DONE | **Attempts:** 3 | **Depends on:** none
- **Build:**
  - Add `schema_version` to `manifest.json`.
  - Keep each published manifest schema; `verify` validates a run against the schema version it was written with.
  - (Raised in `PHASE1_REPORT.md`: runs written by older engine versions currently fail verify on schema alone. The MCP server in Phase 5 will read runs from many engine versions.)
- **Done when:** exit test 5 holds; a manifest with an unknown `schema_version` fails verify with a clear reason.
- **Learning doc:** `16-versioned-evidence.md` covers why evidence must stay verifiable after the code that wrote it has changed.

### T2.2 Pluggable rule packs
- **Status:** DONE | **Attempts:** 1 | **Depends on:** T2.1
- **Build:**
  - A `RulePack` contract: name, version, a pydantic settings model, the reference data it needs, and its rule registry.
  - A pack registry; `KNOWN_RULE_PACKS` is derived from it, not hand-maintained.
  - `rules/pipeline.py` looks the pack up by name. It no longer imports `uar_core` directly or reads any setting (such as `dormant_days`) by name.
  - Reference-data paths in the control config are validated against the keys the pack declares (missing or extra key fails config).
  - Port `uar_core` onto the contract with no logic change.
- **Done when:**
  - `uar_core` flags are unchanged and still match the answer key.
  - A misspelled setting (for example `dormant_dayz`) fails config validation.
  - A tiny test-only pack runs end to end with no edits to `engine/`, `evidence/` or `review/`.
- **Learning doc:** `17-rule-packs-as-plugins.md` covers plugin contracts, why settings get their own schema, and how this keeps change control small.

### T2.3 Client customization layer
- **Status:** IN_PROGRESS | **Attempts:** 1 | **Depends on:** T2.2
- **Build:**
  - Per-rule settings in the control config, for example `rules: {R003: {enabled: true, params: {dormant_days: 60}}}`. Disabling a rule requires a written rationale (like a scoping filter) and is listed in the manifest and evidence index.
  - Decision labels in config, each mapped to a fixed outcome (`keep`, `remove`, `change`) that remediation and coverage logic use. Replaces the hardcoded `{"retain", "revoke", "modify"}` in `review/decisions.py`.
  - Reviewer routing as an ordered list of strategies in config (for example: application owner if privileged or service; owner of a configured field such as business unit, via an approved reference map; manager; escalation reviewer). Self-review prevention applies after every strategy.
  - A sample client-variant config under `config/controls/` and its synthetic decision file.
  - DuckDB re-performance reads the same settings, labels and routing from the run's `inputs/`.
- **Done when:** exit tests 1-4 hold; no decision label or routing field literal remains in `review/` (static test).
- **Learning doc:** `18-customizing-a-control-without-forking-the-engine.md` covers the five levels of customization (settings, wording and routing, rule selection, reference data, new logic) and why tweaks are data, not forks.

### T2.4 Entitlement model v2 (design note only)
- **Status:** TODO | **Attempts:** 0 | **Depends on:** none
- **Build:** `docs/design/entitlement-model-v2.md` describing how roles, groups, permissions and inheritance would extend the common model, and exactly what a connector must emit so Phase 3 does not block that later. **No code changes.** Record it as `BLOCKED` pending Eddie's review once written (a design decision, not a test failure).
- **Done when:** the note exists and covers: the new entities, grant records, how flat entitlements remain a valid special case, how effective access would be derived and re-performed, and what Phase 3's connector should emit. Eddie accepts it.
- **Learning doc:** none (design note only).

### T2.5 Phase 2 wrap-up
- **Status:** TODO | **Attempts:** 0 | **Depends on:** T2.1-T2.4
- **Build:** update the RCM (new risks: rule disabled without approval, client config drift, wrong routing), attribute matrix, test program and `limitations.md`; `PHASE2_REPORT.md` with exit-test command output.
- **Done when:** every exit-test criterion holds. Then write `PHASE_COMPLETE`.
- **Learning doc:** `19-phase-2-recap.md`.

---

## Later phases (CLOSED: do not start)

**Environment for Phases 3-6:** a Fastrics sandbox (Fastrics-licensed Microsoft 365 / SharePoint / Entra demo environment) holding synthetic data only. Before Phase 3 opens, Eddie amends `CLAUDE.md` rules 3 and 10 to allow network calls to that sandbox. Tenant IDs, client secrets and site URLs live in `.env` (gitignored) and are never committed or written into evidence.

**Phase 3: First real API connector.**
- *Goal:* a Microsoft Graph connector (Entra users and group memberships) against the Fastrics sandbox, emitting the common model as agreed in `docs/design/entitlement-model-v2.md`. The first client target system is TBD.
- *Exit test:* the extraction request and parameters are logged as IPE; the control total comes from an independent endpoint; nothing downstream of the connector changes; the connector authenticates with an app registration scoped read-only, as a client would deploy it.
- *Needs from Eddie:* a sandbox app registration and its credentials in `.env`, loaded with synthetic users.

**Phase 4: Review delivery adapter (Excel / SharePoint).**
- *Goal:* one Excel workbook per reviewer (locked data columns, a decision dropdown built from the configured labels, a hidden metadata sheet with run ID, population SHA-256 and row hashes), published to a Fastrics sandbox SharePoint site via Microsoft Graph and read back into the existing `review ingest` path.
- *Exit test:* an edited locked cell, an off-list decision or a missing decision fails closed on read-back; republishing never overwrites a returned decision; the latest SharePoint version is the one read; the population-hash binding from T1.14.1 is unchanged underneath.
- *Needs from Eddie:* a sandbox SharePoint site and an app registration scoped to that one site.

**Phase 5: Local MCP review server (read-only), ready for demo.**
- *Goal:* read-only MCP tools over `runs/`, connected to Claude Desktop, demonstrable on a sandbox run end to end.
- *Exit test:*
  - Tools serve only runs that `verify` PASS, and every response cites `run_id`, fields and the artifact SHA-256.
  - Tools read the run directory, never the working tree.
  - No tool can write evidence, enforced by an architecture test that the MCP package imports nothing that writes under `runs/`.
  - A tool answers "which packets were these decisions made against?" from `decisions_bound_to`.
  - Eddie connects it to Claude Desktop and runs a scripted demo.

**Phase 6: Client-hosted package and enforced ITGCs.**
- *Goal:* an installable package (container or VM image) that runs inside a client's environment: read-only service accounts per source, secrets from the client's vault, outbound-only network, scheduled runs, object-lock (immutable) evidence storage, role-based access to config, runs and commands, and a release gate for engine updates. Proven first in the Fastrics sandbox as if it were a client.
- *Exit test:* a scheduled `production`-classified run in the sandbox produces a verified, immutable evidence package, and a fresh install from the package reproduces it with no Fastrics-held credentials.

---

## Parked (unscheduled)

Kept so the reasoning is not lost. None of these is planned; each is scheduled only when its trigger happens.

| Item | Trigger to schedule it |
| --- | --- |
| Eval harness for the AI layer (scores AI explanations against answer keys; logs every prompt, model and output) | The MCP server is in real use with clients |
| Drafting tools and human release (AI drafts saved as `pending_release`) | After the eval harness |
| Second control type: JML / terminations (preferred over change management; reuses existing connectors) | A client asks for it |
| Effective-access resolution (roles, nested groups) | A system whose access only makes sense through inheritance, or SoD sold |
| Cross-system identity resolution (one person, many accounts, governed alias map) | JML or cross-system SoD sold |
| Finding history across runs (new / recurring / resolved) | A real client's second quarter, or SoD |
| Mitigations / accepted-exceptions register | SoD sold |
| SoD rule pack (single system, about 20-30 rules, conflict matrix as approved reference data) | SoD sold; needs target system, rule set and matrix approver |
| Change-management control (tickets vs. deployments) | A client asks for it |
