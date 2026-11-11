# 14 - Remediation and Re-test

## What we built

T1.14 worked the five remediation tasks raised by the readiness review,
then re-performed the affected test-program steps.

- **H-01, bound review.** `auditintel review prepare` writes one packet
  per reviewer, and every row cites the review population's SHA-256.
  `auditintel review ingest <config> <decisions.csv>` rebuilds the
  population from the same inputs and accepts the decision file only if
  every row cites that same hash. `run` never picks up a decision file on
  its own any more.
- **H-02, config-driven engine.** `engine/populations.py` reads every
  path from the control config. It decides identity versus account from
  the mapping's target, and the entitlement exports are declared in
  config. Rules and review consume the very records that were
  snapshotted. A system renamed with no code change runs end to end.
- **M-01:** a failure while copying inputs now still writes a FAILED
  manifest.
- **M-02:** control-total files are copied into the run, and verify
  agrees each total to its file.
- **M-03:** the escalation reviewer is `escalation_reviewer` in the
  control config, and the narrative now describes the real design.

Accepted with a rationale in `limitations.md`: L-01 (SLA basis), L-02
(filters that cannot exclude anything) and part of L-04.

## Why it matters for audit

A finding isn't closed when the code changes. It's closed when the
*same procedure* that found it now passes. That's why `AUDIT_REVIEW.md`
has a re-test section quoting new command output for steps 1, 2, 7 and
18, and why every finding has a status: remediated, accepted with
rationale, or open.

H-01 matters most. In a management review control, the population the
reviewer saw *is* the control. Binding decisions to its hash means a
completeness conclusion about the population carries over to the review.

## Key concepts

**Bind to content, not to a name.** The plan said decisions should cite
the prepared *run ID*. Citing the population *hash* is stronger:

- it still identifies the prepared run (same hash);
- it also catches sources that changed between sending packets and
  ingesting decisions;
- a run-ID citation would have accepted those decisions silently.

The deviation is recorded in `PLAN.md`.

**Re-testing finds more.** The static "no system names" scan, written to
*prove* H-02 was fixed, immediately found three more `"erp"` literals in
the rule pack that the review had missed. Turning a finding into an
automated test is how you find its siblings.

**Fix the scope, keep the guard.** R003-R005 still evaluate only systems
with an entitlement export, and the old test for that still passes. What
changed is where the scope comes from (config, not a literal), plus a new
test proving it follows config.

**Accepting is not ignoring.** Each accepted Low finding states why it's
acceptable now (the risk direction, or a decision that belongs to Eddie)
and what would close it.

## Try it yourself

```powershell
auditintel generate --seed 42
auditintel review prepare config/controls/uar_quarterly.yaml
auditintel generate decisions --seed 42 --review-run runs/<prepared_id>
auditintel review ingest config/controls/uar_quarterly.yaml data/synthetic/decisions_p1.csv
auditintel verify runs/<ingest_id>
```

Now edit one manager in `data/synthetic/hris/p1.csv` and ingest again.
The run fails with `DecisionBindingError`. Open the failed run's
`inputs/decisions.csv`: the rejected file is retained as evidence.

## What an auditor would ask

- *"Show me the reviewer saw the population you reconciled."* The
  packets' `review_population_sha256` equals the prepare run's
  `review_population_csv_sha256`, and the ingest run's
  `decisions_bound_to`. Verify re-checks both.
- *"Were the High findings re-tested by someone independent?"* **No.**
  The builder re-tested them; this is still self-assessment.
- *"Why is `exclusions.csv` always empty?"* L-02: neither sample filter
  can exclude a representable value. Accepted for Phase 1, and flagged
  for a decision in `PHASE1_REPORT.md`.
