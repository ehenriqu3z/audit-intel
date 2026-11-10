# 02 - SOX, ITGCs and the IPE Primer

## What we built

T1.2 wrote the five audit design documents *before* any control logic
exists: `control-narrative.md` (what the control is and does),
`risk-control-matrix.md` (what can go wrong with the tool itself, R01-R17),
`attribute-matrix.md` (testable claims A01-A17, each with a planned
evidence artifact and test), `test-program.md` (the procedures an external
auditor would run, with sample sizes), and `limitations.md` (an honest list
of what Phase 1 doesn't cover yet). `tests/test_audit_docs.py` enforces
that every risk maps to a real attribute and every attribute has a test
reference, so the matrix can't quietly drift out of sync with itself.

## Why it matters for audit

This task has no engine code, so its assertion is **documentation that
precedes implementation** — a design-stage control, not a retrofitted one.
Writing the control narrative and risk matrix first forces every later
build decision to answer to a written expectation instead of the other way
around. The attribute matrix is the connective tissue for two PCAOB
concepts at once: **IPE completeness and accuracy** (A01-A03, A12, A16)
and **management review precision** (A06-A10). Attribute A17 — that AI
output can never be the control — exists specifically because CLAUDE.md's
design rule says so, and because a future Phase 2+ reviewer needs a
documented boundary to test against, not just a verbal assurance.

## Key concepts

- **ICFR (internal control over financial reporting)**: PCAOB AS 2201
  governs auditing a company's controls over financial reporting. A UAR is
  an **IT general control (ITGC)**: it doesn't directly process a
  transaction, but it governs who *could* — so weaknesses here can
  undermine reliance on application controls that otherwise look sound.
- **ITGC vs. application control**: an application control acts on a
  transaction (a three-way match, a approval workflow). An ITGC — access
  management, change management, operations — protects the integrity of
  the systems application controls run on. UAR-Q is squarely an ITGC.
- **IPE (information produced by the entity)**: any data a control relies
  on that the company itself generated, rather than obtained from an
  outside, independent source. Auditors distrust IPE by default until its
  **completeness** (nothing missing) and **accuracy** (values correct) are
  separately demonstrated — which is exactly what control totals,
  exclusion logs and reconciliation exist to prove (R01-R04, A01-A03).
- **Management review control precision**: PCAOB Staff Audit Practice
  Alert No. 11 says a review control is only as good as its *precision* —
  were the right people reviewing the right population, with defined
  criteria, in time, with evidence left behind? "I reviewed it" is not
  evidence; a timestamped decision tied to an assigned, independent
  reviewer is (A06-A09).
- **Why the tool is in scope**: automating a control doesn't remove
  ITGC risk, it relocates it — into the engine's code, config and
  evidence integrity (R12-R15). That's why `risk-control-matrix.md` treats
  "unauthorized code change" and "evidence tampering" as control risks in
  their own right, with the same rigor as "wrong rule logic."

## Try it yourself

```powershell
.\.venv\python.exe -m pytest -q tests\test_audit_docs.py -v
```

Then open `docs/audit/attribute-matrix.md` and `docs/audit/risk-control-matrix.md`
side by side: pick any risk row (say R09, incomplete or untimely review),
follow its "Mapped attribute(s)" column to A06/A08, and read that
attribute's "Test reference" — notice it's currently `(planned)`, pointing
at a test file that doesn't exist yet. That gap is honest and intentional;
T1.9/T1.10 will build the component and the real test, and T1.12 will flip
the status to `built`.

## What an auditor would ask

- *"Does every risk you identified actually get tested somewhere?"*
  Partially answered: every risk maps to an attribute with a named,
  planned test file (`tests/test_audit_docs.py` enforces the mapping
  exists), but the tests themselves don't exist until their owning tasks
  (T1.6-T1.12) are done. The traceability is real; the proof isn't yet.
- *"Why should I trust a risk matrix written by the same people who built
  the tool?"* Not yet answered — `limitations.md` says plainly that
  `AUDIT_REVIEW.md` (T1.13) is a self-assessment, not independent
  assurance, and `HUMAN_TASKS.md` recommends an independent reviewer on
  Fastrics' audit side read `control-narrative.md` and
  `risk-control-matrix.md` before Phase 1 is considered complete.
- *"What happens if a new risk is discovered later that doesn't map to an
  existing attribute?"* Answered structurally: `tests/test_audit_docs.py`
  would fail immediately if a risk referenced an attribute ID that doesn't
  exist, so a new risk forces a new attribute (and its test) to be added
  deliberately, rather than letting the matrix silently go stale.
