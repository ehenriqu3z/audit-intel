# 10 - Evidence of Review and Closed-Loop Remediation

## What we built

`src/auditintel/review/decisions.py` loads and validates the P1 decision
file -- a schema violation (an unrecognized decision value, a malformed
timestamp) fails closed, naming the row. `review/coverage.py` walks the
*entire* review population (T1.9) and produces exactly one coverage row
per item -- decided or `non_response` -- detecting self-review,
wrong-reviewer, late decisions and rubber-stamping (a reviewer's decision
timestamps clustered tighter than a configured median) along the way.
`review/remediation.py` checks every `revoke` decision against the P2
follow-up extract: `remediated` if the account is actually gone,
`late` or `open` if it isn't, depending on the SLA deadline.
`ingest_decisions_for_control` composes all of this against real
synthetic data and produces exactly the 9 planted exceptions in
`expected_review_exceptions.json` -- 0 missed, 0 extra.

Getting to that exact match surfaced three real bugs in T1.4's decision
simulator, now fixed: (1) it didn't account for privilege when assigning
a reviewer, so six privileged ERP accounts were "decided" by the wrong
person relative to the real rule; (2) it looked up identities by their
*raw* identity key, so the two ID-noise accounts (planted specifically to
test normalization) broke the simulator's own assignment; (3) its
self-review/late/wrong-reviewer overrides matched by identity, not by a
specific account, so identities holding both a directory and an ERP
account got the planted exception doubled. All three are now fixed in
`src/auditintel/synthetic/generator.py` and `plan.py`.

## Why it matters for audit

"Evidence of review" is not "a reviewer looked at this" -- it's a
timestamped, identity-attributed decision that can be checked against an
independent rule for who *should* have decided it. That's exactly what
`coverage.py` does: it never trusts a decision file's own claim about who
was "supposed" to decide an item; it recomputes the real assignment from
T1.9 and compares. Remediation is the other half of the same discipline:
a `revoke` decision is not evidence that access was removed, only that
someone intended it to be. `remediation.py` checks the *next* extract,
because an auditor's question is never "did you decide to revoke this,"
it's "is it actually gone."

## Key concepts

- **Decided-or-non-response, never silently dropped.** `build_review_coverage`
  iterates the *population*, not the decision file -- an account with no
  decision still gets a coverage row (`non_response`) and an exception. A
  reviewer who ignores an item can't make it disappear from the evidence.
- **Self-review beats wrong-reviewer, never both.** If the decider *is*
  the account holder, that's reported as `self_review` specifically, even
  though it's also technically a mismatch against the assigned reviewer --
  double-counting the same root cause under two exception types would
  make the exception list harder to read, not more complete.
- **A synthetic bug, found by demanding an exact match.** "0 missed, 0
  extra" against the answer key is what turned a vague, plausible-looking
  decision file (most items decided "reasonably") into a precise
  contradiction the moment three extra `wrong_reviewer` exceptions showed
  up that weren't supposed to exist. A looser test ("roughly the right
  exceptions") would have let all three synthetic-generator bugs through
  unnoticed.
- **Remediation status is three-valued, not two.** `open` (decided,
  not yet past the SLA deadline) is distinct from `late` (past deadline,
  still present) -- an auditor needs to know not just "not yet done" but
  "not yet done, and is that itself already a problem."

## Try it yourself

```powershell
.\.venv\python.exe -m pytest -q tests\test_decisions.py tests\test_coverage.py tests\test_remediation.py tests\test_review_ingestion.py -v
```

Then open `src/auditintel/synthetic/generator.py`'s `assigned_reviewer_for`
and temporarily remove the `_is_privileged_account` check, then re-run
`tests/test_review_ingestion.py::test_exception_counts_by_type_match_the_answer_key`
-- watch `wrong_reviewer` jump from 1 back to several, which is exactly
what happened the first time this task ran the real pipeline against
real synthetic data.

## What an auditor would ask

- *"Is 'the reviewer decided this' the same as 'the right person
  decided this'?"* Answered: `wrong_reviewer` detection recomputes the
  authoritative assignment independently and compares, rather than
  trusting any field the decision file itself claims.
- *"If a revoke is recorded, how do you know the access was actually
  removed?"* Answered: `remediation.csv` checks the P2 extract directly;
  `test_remediation_statuses_match_the_plan` confirms the two genuinely
  remediated accounts are the ones actually absent from P2, and the one
  left present is correctly `late`.
- *"How do you know your test data matches your test expectations?"*
  Answered more honestly than most: it didn't, on the first real
  end-to-end run, and the mismatch itself is what surfaced three bugs in
  the T1.4 synthetic generator -- documented here rather than quietly
  patched over.
- *"Is this wired into `auditintel review ingest` yet?"* Not yet, same
  open item as T1.8/T1.9 -- `ingest_decisions_for_control` and
  `RunContext.add_review_ingestion` both exist and are proven correct,
  but no single CLI command runs a control end to end.
