# 07 - Completeness, Reconciliation and Exclusions

## What we built

Three small modules that close the IPE completeness loop T1.6 left open.
`engine/scoping.py` applies a control's scoping filters to normalized
(post-mapping) records, splitting them into in-scope and excluded, and
logs every exclusion with the exact filter and rationale that caused it.
`engine/matching.py` ties every account to exactly one identity by
normalized key, and fails closed on two distinct ambiguity failure modes:
a duplicate key in the authoritative HRIS source itself (checked before
any account matching even starts), and an account whose key somehow still
resolves to more than one identity. `engine/reconcile.py` is the
centerpiece: four named hops per system, each one comparing a count
derived one way against the same population counted an independent way --
an externally reported control total, the raw extract, the written
snapshot, the scoping decision, and the normalized result that carries
forward. Any break fails the whole run and names exactly which hop broke.
We also fixed a `synthetic`/`io_utils` layering issue (moved the
deterministic CSV/JSON writers out of the test-data generator into a
neutral shared module) and added the dropped-row fault fixture PLAN.md
calls for at this specific task.

## Why it matters for audit

"Reconciling a pull to itself" means comparing a number the engine
computed against another number the *same* engine computed from the
*same* data -- which proves the engine is internally consistent, and
nothing more. It cannot catch a connector that silently drops a row,
because the dropped-row version of the data is "internally consistent"
with itself too. Completeness testing (PCAOB AS 1105) requires crossing
to something **independent** -- here, a control total the source system
reports on its own, outside the extraction path entirely. That is why hop
1 exists before any of the engine's own counting even starts: it is the
only hop in this chain that isn't ultimately the engine checking its own
work.

## Key concepts

- **Four hops, four independent crossings.** Control total (external) vs.
  raw count (the connector's own tally) vs. snapshot rows (what actually
  got written to disk) vs. in-scope + excluded (did scoping account for
  every row) vs. normalized (did anything get lost on the way to what
  downstream rule logic will actually see). Each hop is a different kind
  of question; collapsing them into one "does everything look right"
  check would hide which specific step broke.
- **Scoping filters run on normalized fields, after mapping, not on raw
  columns.** A filter like `account_type in [standard, service]` means the
  same thing regardless of which system's raw column it would have had to
  reference otherwise -- and an out-of-scope row's own data quality
  (a status this particular control doesn't even care about) never gets a
  chance to fail the whole run closed for something nobody was going to
  review anyway.
- **"Ambiguous" has two distinct causes, and both get checked.**
  `ensure_no_duplicate_identities` catches a bad authoritative source
  (duplicate HRIS key) before matching even begins -- which, given unique
  identities, makes true per-account ambiguity structurally impossible.
  `ensure_no_ambiguous_matches` checks for it anyway, as an independent
  second guard against a future change (a different matching strategy, a
  multi-key join) that could reintroduce the possibility.
- **A fixture doesn't have to be literally broken data.** The
  `dropped_row` fixture is a perfectly valid 5-row extract -- the "drop"
  is simulated in the test (a snapshot built from only 4 of its records).
  What's being proven is that the *reconciliation check* catches a missing
  row, not that this specific connector is buggy (it isn't; a buggy future
  connector, or filesystem corruption, is exactly what this hop defends
  against even though nothing in this codebase currently causes it).

## Try it yourself

```powershell
.\.venv\python.exe -m pytest -q tests\test_scoping.py tests\test_matching.py tests\test_reconcile.py -v
```

Then open `tests/test_reconcile.py::test_clean_synthetic_run_reconciles_for_all_three_systems`
and change one line -- pass `excluded_count=len(excluded) + 1` instead of
the real count -- and watch which hop starts failing (hop 3, not hop 1 or
2, since those counts never touched the change).

## What an auditor would ask

- *"If a row silently disappeared somewhere in your pipeline, would you
  know?"* Answered: `test_dropped_row_fixture_fails_closed` proves
  reconciliation catches a raw-count-vs-snapshot-rows mismatch, naming
  that exact hop.
- *"Does excluding something ever happen without a documented reason?"*
  Answered structurally, not just by convention: `ScopingFilter.rationale`
  is required and non-blank at the config-schema level (T1.3), and
  `write_exclusions_csv` records it for every excluded record, every time.
- *"What happens if two people in HRIS somehow end up with the same
  employee ID?"* Answered: the run fails before a single account gets
  matched, naming the duplicated key
  (`tests/test_matching.py::test_ambiguous_identity_fixture_fails_closed`).
- *"Is any of this wired into `auditintel run` yet?"* Not yet -- these
  three modules exist and are proven correct in isolation and against
  real synthetic data, but the CLI's `run` command is still a stub. Full
  pipeline wiring (pull every population, write snapshots via T1.6,
  scope, match, reconcile, and only then hand off to rule evaluation) is
  what remains before `auditintel run` is real -- that lands alongside
  T1.8's rule pack.
