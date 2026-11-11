# 13 - Auditing the Auditor Tool

## What we built

`docs/audit/AUDIT_REVIEW.md` records an actual execution of all 19 steps
in `test-program.md` against the built system. Each step lists the
procedure, the command, its output, and a result. The review found two
High, three Medium and five Low findings, and raised a `T1.14.x`
remediation task in `PLAN.md` for each High and Medium.
`tests/test_audit_docs.py::test_audit_review_is_complete_and_traceable`
fails if a step has no recorded result, or if a High or Medium finding
has no remediation task.

## Why it matters for audit

The engine is an application the control depends on, so it is in scope
for ITGC testing just like the HRIS it reads. An external auditor will
walk through it, try to break it and write findings. Running that program
ourselves first makes the gaps visible before the auditor finds them.
That's the whole point of a readiness review. The relevant assertions
are design effectiveness (does the design match the narrative?) and
operating effectiveness (did it work on this run?).

## Key concepts

**The five parts of a finding.**

- **Condition:** what is actually true.
- **Criteria:** what should be true, and on whose authority.
- **Cause:** why it happened.
- **Effect:** what could go wrong because of it.
- **Recommendation.**

A finding without criteria is an opinion. A finding without effect
can't be rated.

**Judging severity.** Ask what an auditor could wrongly rely on.

- H-01: no evidence ties reviewer decisions to the reconciled population.
  A management review control is only as good as the population the
  reviewer saw, so the review itself becomes unprovable. That is High.
- M-01: a run that fails early leaves no manifest. The failure is still
  *detected* (non-zero exit, and verify fails it). It just isn't
  *recorded* well. That is Medium.
- Low findings don't change what can be relied on.

**Exceptions don't hide in passing tests.** 207 tests passed, yet the
review still found two Highs. The tests proved the functions were right.
The findings came from comparing *documents* to *behavior*:

- The narrative promises per-reviewer packets.
- The config declares extraction paths the engine never reads.

Unit tests check what the builder thought to check. A test program
checks the claims made to the auditor.

**Independence.** The same process that built the system wrote this
review, and the document says so in its first section. A builder's
review is useful readiness evidence. It is not assurance, because the
builder's blind spots and the test's blind spots are the same.

## Try it yourself

```powershell
auditintel review prepare            # H-01: exits 1, NotImplementedError
Select-String -Path src\auditintel\engine\run_control.py -Pattern '"hris"|"erp"'   # H-02
pytest -q tests/test_audit_docs.py
```

Read H-02 in `AUDIT_REVIEW.md`, then open `config/controls/uar_quarterly.yaml`.
Change `current_path` for `hris` to a file that doesn't exist and run
again. Does the run notice? (Until T1.14.2, it won't.)

## What an auditor would ask

- *"Who performed this review, and were they independent?"* The builder,
  and no. The Independence Statement says so. Independent review is
  listed in `HUMAN_TASKS.md` for after Phase 1.
- *"Where's the evidence for step 13?"* The quoted `auditintel verify`
  output in `AUDIT_REVIEW.md`, reproducible from the walkthrough run.
- *"What happened to the High findings?"* `PLAN.md` T1.14.1 and T1.14.2.
  The re-test results section is filled in by T1.14.
- *"Can the step results be reproduced?"* Yes for the CLI steps. The
  fault-injection steps used scratch copies. The equivalent automated
  cases are in `tests/test_fault_injection.py`.
