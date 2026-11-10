# Test Program: UAR-Q

This is the program an external IT auditor would execute against this
control and the engine that supports it. `docs/audit/AUDIT_REVIEW.md`
(PLAN.md T1.13) records the result of actually running this program,
including the evidence examined for each step. Every step below cites the
attribute ID(s) in `docs/audit/attribute-matrix.md` it tests.

## Purpose and Scope

To obtain evidence over one quarterly cycle of control UAR-Q sufficient to
conclude whether: the review population was complete and accurate, rule
logic correctly identified exceptions, the full population was reviewed by
appropriate, independent reviewers within the defined window, remediation
of revokes was verified, and the evidence produced is reproducible and
tamper-evident. Scope is Phase 1: synthetic data across the HRIS,
Directory and ERP systems, CSV connectors only, full-population review
with human decisions (simulated for Phase 1), no real API connector and no
enforced logical access controls over the tool (see `limitations.md`).

## Walkthrough Procedures

1. Obtain `docs/audit/control-narrative.md` and confirm the auditor's
   understanding of objective, population, reviewer assignment, window,
   SLA and evidence retained matches what the engine actually produces.
2. Observe (or re-perform) one full cycle: `auditintel generate`, `run`,
   `review prepare`, `review ingest`, `verify`, `package`, and confirm each
   step produces the evidence named in the control narrative.
3. Inspect `runs/<id>/manifest.json` and confirm `run_classification`
   correctly reflects whether the working tree was clean. (A01, A14, A15)

## Design Assessment

4. Confirm every scoping filter in `config/controls/uar_quarterly.yaml`
   has a documented rationale; a filter without one must be rejected by
   config validation, not merely discouraged. (A02)
5. Confirm reviewer-assignment design prevents self-review structurally
   (escalation to the reviewer's manager), not by reviewer judgment alone.
   (A07)
6. Confirm the rubber-stamp detection threshold is configurable by the
   control owner, not hard-coded in engine logic. (A10)

## IPE Completeness and Accuracy Testing

7. For each system and period, agree the independent control total to the
   raw extract count, the raw extract count to the snapshot row count, and
   the snapshot row count to in-scope plus excluded rows. Any break must
   cause the run to fail, not merely warn. (A01)
8. Select every excluded record in `exclusions.csv` for the period and
   confirm each has a filter name and a non-empty rationale. (A02)
9. Introduce the duplicate-identity-key fault fixture and confirm the run
   fails closed, naming the ambiguous key, rather than guessing a match.
   (A03)
10. Introduce the unmapped-status-value fault fixture and confirm the run
    fails closed naming the value and the row, rather than defaulting it.
    (A16)

## Re-performance Testing

11. For each rule (R001-R005), independently recompute its logic in
    DuckDB SQL written directly from `docs/audit/rule-specifications.md`
    (not translated from the Python), and confirm the flag set matches
    `flags.parquet` exactly: zero missed, zero extra. (A04, A05)
12. Recompute review coverage and remediation status independently and
    confirm they match `review_coverage.csv` and `remediation.csv`. (A06,
    A11)
13. Tamper with one byte of one evidence file in a copy of a completed run
    and confirm `auditintel verify` fails, naming that file. (A13)
14. Re-run `auditintel run` twice from identical inputs and confirm the two
    runs' content hashes are identical. (A14)

## ITGC Testing: Change Management

15. Confirm `manifest.json`'s `code_identity` (git HEAD, dirty flag, hash
    of `src/`) correctly reflects the code state the run actually executed
    under, by making a trivial code change, re-running, and confirming the
    hash changes. (A15)
16. Confirm a run from a dirty working tree is labeled `development`, and
    that only a clean, tagged tree produces a `production` run. (A14, A15)

## ITGC Testing: Logical Access

17. Document who can execute `auditintel run`, `review ingest`, and
    `verify` in the current environment, and confirm this matches
    `limitations.md`'s stated position (Phase 1 does not yet enforce
    role-based access to these commands).

## ITGC Testing: Operations

18. Confirm a deliberately failed run (for example, a control-total
    mismatch fixture) is retained on disk with a `FAILED` manifest and a
    run log explaining the failure, rather than being silently deleted.
    (A13, A16)
19. Confirm `requirements.lock`'s hash and the Python version are recorded
    in the manifest of a completed run, so the environment a run executed
    under is itself part of the evidence.

## Sample Sizes

For a quarterly control exercised once per cycle in Phase 1 (synthetic,
not yet a population of real periodic production runs), the test program
uses **100% examination** rather than statistical sampling, because the
full synthetic population and answer key are known and small enough to
examine completely:

- **Review population coverage:** 100% of the review population (every
  in-scope account and entitlement), not a sample, per step 12 and A06.
- **Flags:** 100% of planted anomalies (R001-R005 across both "must flag"
  and "must not flag" cases) and 100% of resulting `flags.parquet` rows,
  per step 11.
- **Review exceptions:** 100% of planted review exceptions (self-review,
  late, non-response, rubber-stamp, unremediated revoke, wrong-reviewer
  decision), per step 12.
- **Fault fixtures:** 100% of the fault fixtures under
  `tests/fixtures/faults/`, per steps 9, 10 and 18.

When this control runs against a real population in a later phase, this
program should be revisited to define a statistical sample size for
re-performance (for example, per AICPA audit sampling guidance) rather
than full examination, and that change should be recorded here with a
rationale.
