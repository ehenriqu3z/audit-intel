# 12 - The Evidence Package

## What we built

`auditintel package runs/<id>` verifies the run first and refuses to
package one that fails. It then writes `packages/<run_id>/evidence/`:

- `EVIDENCE_INDEX.md`: one row per run artifact, giving its SHA-256, the
  attribute IDs it supports, and how to re-perform it.
- `completeness_accuracy_memo.md`: the IPE memo, generated from the
  manifest. It covers extraction parameters (source file, source hash,
  scoping filters with their rationale), the independent control total,
  exclusions, every reconciliation hop, the reference data in force, and
  the run's code identity.
- `reports/*.csv`: byte-identical copies of all eight reports.
- `verify_report.txt` and `PACKAGE_HASHES.json`.

The package is written *beside* the run, never inside it. A run directory
is immutable, and verify fails a run directory containing any file the
manifest didn't record.

`docs/audit/attribute-matrix.md` now shows all 17 attributes as `built`.
Each cites real tests by `file::name`, and `tests/test_audit_docs.py`
fails if a cited test doesn't exist. Getting there added three things:
`test_fault_injection.py` (A16, six faults injected end to end),
`test_architecture.py` (A17), and two fixes found by asking "is this
claim actually true?":

- **Stale reference data never failed a run.** The check existed
  (T1.3), but the run never called it. It now runs first in every run and
  is logged per file, and it also rejects approval dated *after*
  `as_of_date`.
- **A decision with a blank reviewer was accepted.** It surfaced as a
  `wrong_reviewer` exception instead of failing. It now fails closed.

## Why it matters for audit

PCAOB Staff Audit Practice Alert No. 11 expects the auditor to test the
completeness and accuracy of IPE, and the controls over it. The memo is
the management-side document that testing starts from. The index is how
an auditor goes from an attribute in the walkthrough to the file that
proves it and the procedure that re-performs it. That walkthrough-to-
workpaper path is what A01-A17 exist to support.

## Key concepts

**Generated, not written.** A hand-written C&A memo can say "all counts
agree" when they don't. Here every figure is read from evidence that
`verify` has just re-checked, so the memo can't disagree with it.

**A package is a view, not evidence.** The originals in `runs/<id>/` are
the evidence. The package copies them, and the auditor can re-hash any
copy and match it to the manifest. Packaging the same run twice produces
identical bytes.

**"Built" is a falsifiable claim.** A status column that people edit by
hand drifts. Tying `built` to named tests that must exist (and pass, in
the same `pytest` run) turns the matrix into something a reviewer can
check mechanically.

## Try it yourself

```powershell
auditintel run config/controls/uar_quarterly.yaml
auditintel package runs/<run_id>
```

Open `packages/<run_id>/evidence/EVIDENCE_INDEX.md`, pick `remediation.csv`,
and note its attributes (A11) and procedure. Then
`Get-FileHash packages/<run_id>/evidence/reports/remediation.csv` should
match the index. Read the memo's hop tables and compare one control
total to `data/synthetic/hris/control_totals.json`.

## What an auditor would ask

- *"Show me the population was complete."* The memo's reconciliation
  tables, re-checked by verify against the snapshots.
- *"Which evidence supports attribute A07?"* Filter `EVIDENCE_INDEX.md`
  by A07: `review_population.csv` and `review_exceptions.csv`.
- *"Is the control-total source itself retained?"* **Not yet.** The
  manifest records the control total's value, but the
  `control_totals.json` file is not copied or hashed into the run. This
  is a candidate finding for T1.13.
- *"Who approved packaging, and when?"* **Not answered.** Packaging
  records no identity. Release with identity is Phase 5.
