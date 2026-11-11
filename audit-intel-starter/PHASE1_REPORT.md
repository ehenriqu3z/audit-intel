# Phase 1 Report: Deterministic Engine and Evidence (UAR-Q)

**Date:** 2026-11-11. **Status:** all Phase 1 tasks (T1.1-T1.15) DONE,
and every exit-test criterion holds (below). The Phase 2 gate stays
CLOSED until Eddie opens it.

**Caveat on every conclusion here:** the readiness review
(`docs/audit/AUDIT_REVIEW.md`) and this report are self-assessments by the
builder. They are not independent assurance.

## What was built

| Area | What exists | Where |
| --- | --- | --- |
| Data model and config | Identity/Account/Entitlement models; control config with populations, scoping filters (rationale required), control-total keys, entitlement exports, escalation reviewer; approved, dated reference data | `src/auditintel/model/`, `config/` |
| Extraction | CSV connector plus strict YAML mappings (unmapped value, missing column or bad date fails the run); every path comes from config | `connectors/`, `engine/populations.py` |
| Completeness | Four-hop reconciliation to an independent control total, exclusion log, duplicate-identity and ambiguous-match guards | `engine/` |
| Rules | `uar_core` 1.0.0, R001-R005, written spec-first, with boundary tests | `rules/`, `docs/audit/rule-specifications.md` |
| Review | Full-population review, reviewer assignment (manager / app owner / configured escalation), per-reviewer packets citing the population hash, decisions bound to that hash, coverage, timeliness, rubber-stamp detection, remediation verified against P2 | `review/` |
| Evidence | Deterministic snapshots, copies of every input, a manifest hashing every file, run log, code identity, `development`/`production` classification | `evidence/` |
| Verify | Independent re-check of hashes, schema, reconciliation, control totals, reference-data approval, packets, decision binding, and DuckDB SQL re-performance of every flag and review result | `evidence/verify.py`, `reperform/` |
| Package | Evidence index (artifact → hash → attributes → how to re-perform), generated C&A memo, report copies | `evidence/package.py` |
| Audit docs | Narrative, RCM (17 risks), attribute matrix (17 attributes, all `built`), test program (19 steps), limitations, audit review | `docs/audit/` |
| Learning | 15 learning docs | `docs/learning/` |

Commands: `generate`, `generate decisions`, `run`, `review prepare`,
`review ingest`, `verify`, `package`.

## Exit-test results

Evidence was produced 2026-11-11, mostly from a **fresh temporary copy**
of the working tree (no runs, data or venv carried over) with a new
virtual environment, following `README.md` literally.

### 1. The full cycle runs end to end and `verify` prints PASS: **holds**

```
> auditintel generate --seed 42                                -> expected flags: 16
> auditintel review prepare config/controls/uar_quarterly.yaml
Run UAR-Q_20261111T162141355090Z: PASSED
  review population: 296 items, 6 reviewer packets, sha256 fc5ac3cddd07f5303eae2006f841a697a4ec4dc534cdb7ebc48fcf5fb12e78fa
> auditintel generate decisions --seed 42 --review-run runs/UAR-Q_20261111T162141355090Z
> auditintel review ingest config/controls/uar_quarterly.yaml data/synthetic/decisions_p1.csv
Run UAR-Q_20261111T162145453796Z: PASSED
  decisions ingested: 296 coverage rows, 9 review exceptions
> auditintel verify runs/UAR-Q_20261111T162145453796Z
Verify UAR-Q_20261111T162145453796Z: PASS   (9 checks, exit 0)
> auditintel package runs/UAR-Q_20261111T162145453796Z   -> Package written … (11 files), exit 0
> auditintel verify runs/UAR-Q_20261111T162141355090Z   -> PASS
```

### 2. Flags exactly match the answer key, and the DuckDB re-performance agrees: **holds**

```
engine=16 answer_key=16 missed=0 extra=0
by rule: {'R001': 5, 'R002': 3, 'R003': 2, 'R004': 2, 'R005': 4}
verify: checked: re-performance: 16 flags, exclusions, review population   (no mismatches)
```

### 3. Every population reconciles, and every exclusion is logged with a reason: **holds, with a caveat**

```
hops=12 all_ok=True          (hris 201, directory 217, erp 79 at every hop)
exclusions=0 all_with_rationale=True
verify: checked: control totals agree to retained source files
```

**Caveat (L-02):** the exclusion half holds only vacuously. Neither
sample filter can exclude a value the common model can represent, so no
record is ever excluded. This is a decision for Eddie, listed below.

### 4. Review coverage is 100%, and every planted review exception is detected: **holds**

```
population=296 coverage_rows=296 coverage=100%
detected: {'late': 2, 'non_response': 3, 'rubber_stamp': 1, 'self_review': 1, 'unremediated_revoke': 1, 'wrong_reviewer': 1}
expected: (identical)  equal: True
```

### 5. Fault-injection tests fail closed: **holds**

The criterion lists six faults (dropped row, unmapped status, ambiguous
match, stale register, tampered file, control-total mismatch). All of
them, plus five more, fail closed:

```
> pytest -q tests/test_fault_injection.py tests/test_reconcile.py::test_dropped_row_fixture_fails_closed tests/test_verify.py::test_tamper_detected -v
19 passed
```

Each end-to-end fault raises, keeps the run directory, writes a FAILED
manifest naming the cause, logs FAILED last, and fails verify. The
faults covered: unmapped status, malformed date, ambiguous identity,
control-total mismatch, stale reference data, blank reviewer, unbound
decisions, decisions for another population, missing approval sidecar,
dropped row, and one-byte tampering of 8 different evidence files.

### 6. Two fresh runs have identical content hashes, and a dirty tree is `development`: **holds**

```
fresh UAR-Q_20261111T162145453796Z vs repo UAR-Q_20261111T161605190441Z: 38 artifacts, differing=[]
classification: fresh copy development (no git, untagged) | repo development (dirty=True)
```

This compares runs from **two separate copies of the code**, a
stronger check than two runs from one copy. It is also how finding L-06
surfaced (the code-identity hash differed although the evidence didn't);
L-06 is fixed and re-tested.

### 7. `AUDIT_REVIEW.md` has no open High findings: **holds**

```
H-01 Remediated, H-02 Remediated, M-01 Remediated, M-02 Remediated, M-03 Remediated
L-01, L-02 accepted (limitations.md); L-03, L-05, L-06 remediated; L-04 partly remediated, rest accepted
```

### 8. `pytest -q` and `ruff check .` are clean, and every task has a learning doc: **holds**

```
pytest -q        -> 219 passed
ruff check .     -> All checks passed!
docs/learning    -> 00 (index) + 01-15, one per task
```

## Open limitations

All are in `docs/audit/limitations.md`.

- **No independent assurance.** Everything above is self-assessed.
- **No enforced logical access.** `runs/` grants Modify to Authenticated
  Users. Anyone can run any command.
- **No object lock.** Hashes detect change; they cannot stop a
  consistent rewrite of files plus manifest.
- **Synthetic CSV only.** Control totals come from the same generator as
  the extracts. A real independent total must come from a separate
  query or report.
- **L-01:** SLA counted in calendar days at a derived evaluation date.
- **L-02:** scoping filters cannot exclude anything.
- **L-04 (rest):** absolute paths can appear in a FAILED run's
  `failure_reason`.
- **Segregation of duties, retention policy, statistical sampling.** Not
  designed yet.
- **Evidence is verifiable only by the engine version that wrote it**
  (found at wrap-up). Manifests carry no schema version, so the T1.13
  walkthrough run fails today's verify on schema alone.

## Assumptions made

All are recorded in `HUMAN_TASKS.md`; please review them.

- `.venv` was created with conda (no standalone 3.12 was installed).
- The SLA is calendar days.
- Pre-T1.11 runs cannot pass verify.
- Packages go to `packages/`, outside `runs/`.
- A17 is `built` for the engine half only.
- Decisions are bound by population hash, not run ID.
- The escalation reviewer is held in the control config.

## Decisions needed from Eddie

1. **Make a scoping filter bite (L-02).** Either widen the common model
   (for example a `WorkerType` of `intern`, or an `AccountType` of
   `placeholder`) or choose a different filter field. Then plant an
   excluded record and add it to the answer key. Until then,
   exclusion-log evidence is untested end to end.
2. **SLA basis (L-01).** Business days need a holiday calendar as
   approved reference data. Confirm whether your clients measure in
   business days.
3. **Run a production-classified run.** Commit, tag (for example
   `v0.1.0`), then run from the clean tree. No `production` run exists
   yet.
4. **Independent review.** Have someone on Fastrics' IT audit side
   re-perform `test-program.md` against `AUDIT_REVIEW.md`.
5. **Open the Phase 2 gate**, or not.

## Recommended changes for Phase 2 (local MCP review server)

- **Serve verified evidence only.** The MCP tools should refuse a run
  that does not `verify` PASS, and should cite `run_id` and the artifact
  SHA-256 in every response. `EVIDENCE_INDEX.md` already maps artifacts
  to attributes, which makes a natural tool surface.
- **Read the run directory, never the working tree.** Runs are now
  self-contained (`inputs/` holds the config, mappings, reference data,
  control totals and decisions as used).
- **Make read-only structural, not conventional.** Open files read-only,
  expose no write tool, and add an architecture test in the style of
  `test_architecture.py` proving the MCP package imports nothing that
  writes under `runs/`.
- **Expose the prepare/ingest link explicitly.** A tool answering "which
  packets were these decisions made against?" by matching
  `decisions_bound_to` to a prepare run's population hash.
- **First Phase 2 task: version the manifest.** Add `schema_version`,
  keep each published schema, and validate each run against its own.
  The MCP server will read runs written by many engine versions.
- **Before Phase 4 (real API):** record the extraction timestamp and
  parameters of each pull, including the P2 extract date that L-01
  needs, and source the control total from an independent endpoint.
