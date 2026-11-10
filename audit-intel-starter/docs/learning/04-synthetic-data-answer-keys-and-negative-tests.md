# 04 - Synthetic Data, Answer Keys and Negative Tests

## What we built

`auditintel generate --seed <n>` and `auditintel generate decisions --seed <n>`
now produce a full synthetic world: three systems (HRIS, directory, ERP),
each with its own raw column names and status vocabulary, across three
periods (P0 prior, P1 current, P2 follow-up). Every planted anomaly --
5 terminated-but-active accounts, 3 orphan accounts, 2 privileged-dormant
accounts, 2 movers retaining stale entitlements, 4 new entitlements, plus
a handful of deliberate "must not flag" boundary and noise cases -- lives
in one place, `src/auditintel/synthetic/plan.py`, as explicit data rather
than inferred after the fact. The answer key
(`expected_flags.json`, `expected_review_exceptions.json`) is built from
that exact same plan, so the data and the answer can never quietly drift
apart. A decision simulator plants 9 review exceptions (self-review, late,
non-response, rubber-stamp, 2 remediated + 1 unremediated revoke, wrong
reviewer). Five fault fixtures under `tests/fixtures/faults/` give later
tasks something to fail closed against.

## Why it matters for audit

A detection rule or a review-coverage check is only as trustworthy as the
data it was proven against. If the "right answer" for a given dataset is
decided by eyeballing the output after the fact, a bug that produces a
*plausible-looking* wrong answer can slip through unnoticed. Building the
answer key from the same explicit plan that builds the data closes that
gap: `expected_flags.json` says what the engine *should* find before the
engine exists to find it. This is also where **negative testing** becomes
concrete evidence rather than a principle -- `E9004` (rehire), `E9022`
(dormant at exactly the threshold) and `E9050` (contractor with a future
end date) prove the detection logic doesn't *over*-flag, which matters as
much to a management review control's precision as catching real
exceptions does.

## Key concepts

- **A plan, not a story told after the fact.** Every planted anomaly is a
  `PlannedIdentity` or `PlannedAccount` in `plan.py`, with a `rule_tag` and
  a `must_flag` boolean. The raw CSVs and the JSON answer key are both
  *derived* from this one list -- there is no path where someone edits the
  data without the answer key noticing, or vice versa.
- **Seed scope is deliberately narrow.** `--seed` only varies filler
  department, hire date and which of four interchangeable ERP roles a
  filler account holds. It never touches who is managed by whom, which
  identity is terminated, or any planted anomaly -- so the answer key is
  valid for *any* seed, and "the same seed produces byte-identical
  output" (this task's own done-when) is a property of the whole file
  tree, not just the parts that happen to be static.
- **Boundary cases are first-class, not an afterthought.** `E9003`
  (terminated *exactly* on `as_of_date`) and `E9022` (dormant *exactly*
  `dormant_days`) are as deliberately placed as the obvious hits --
  without them, a rule's `<` vs `<=` could be wrong and nothing here would
  catch it.
- **Temporal resolution, not three near-duplicate rows.** `identity_timeline.resolve_identity_as_of`
  computes what an HRIS extract *would have shown* on a given snapshot
  date from one `termination_date`/`rehire_date` pair, rather than hand
  authoring separate P0/P1/P2 rows that could quietly contradict each
  other.
- **Fault fixtures are static, answer-key data is generated.** The five
  files under `tests/fixtures/faults/` are small, fixed, and committed --
  they don't need a seed, because what they test (does the engine refuse
  to guess?) doesn't depend on scale.

## Try it yourself

```powershell
.\.venv\Scripts\auditintel.exe generate --seed 42
.\.venv\Scripts\auditintel.exe generate decisions --seed 42
.\.venv\python.exe -m pytest -q tests\test_synthetic_generator.py -v
```

Then open `data/synthetic/expected_flags.json` and find `ERP-9022` --
notice it is absent (it's the "dormant exactly at the threshold, must not
flag" case) while `ERP-9020` (dormant one day past the threshold) is
present. Try changing the seed (`--seed 7`) and re-diff
`expected_flags.json` against the `--seed 42` version -- it should be
byte-identical, while `hris/p1.csv` changes (different filler
departments).

## What an auditor would ask

- *"How do I know the answer key is right, not just internally
  consistent with itself?"* Partially answered: the plan and the answer
  key are mechanically inseparable (one test,
  `test_expected_flags_counts_match_spec`, checks the counts against the
  literal numbers in PLAN.md's own task description, not just against the
  code that generated them). What's not yet answered is whether a rule
  *implementation* actually reproduces this answer key -- that's T1.8.
- *"Does a different seed ever accidentally make the answer key wrong?"*
  Answered: `test_different_seeds_vary_filler_data_but_not_the_plan`
  asserts `expected_flags.json` and `expected_review_exceptions.json` are
  identical across two different seeds, while the rest of the tree
  differs.
- *"What happens when the engine sees one of the fault fixtures?"* Not yet
  answered -- these fixtures exist, and
  `tests/test_fault_fixtures.py` confirms each contains the specific
  poison value it's named for, but no connector or reconciliation code
  exists yet to prove it fails closed. That's T1.5 and T1.7's job, and
  `docs/audit/test-program.md` steps 9, 10 and 18 already name the test
  that will close this gap.
