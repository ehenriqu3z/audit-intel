# 08 - Rule Specs, Code, and Traceability

## What we built

`docs/audit/rule-specifications.md` writes down R001-R005 in plain
language first -- objective, risk, logic, parameters, boundary behavior,
data fields, known limitations -- and `src/auditintel/rules/uar_core.py`
implements each one as a small, pure function from a `RuleContext` to a
list of `Flag`s. A `Flag` carries `rule_id`, `rule_version`, `system`,
`account_id`, `identity_id`, and `inputs`: the exact field values the
rule actually used, so the flag can be checked by hand without re-running
any code. `src/auditintel/rules/context.py` assembles that context --
matched identities and accounts, ERP entitlements enriched with a
`privileged` flag by cross-referencing the privileged-entitlement
catalog, and the service register / department-entitlement map lookups
R002 and R004 need. `src/auditintel/rules/pipeline.py` composes the
connector, matching and rule layers into one callable, `evaluate_control`,
proven end to end against the real synthetic data: the full pipeline
produces exactly the 16 flags in `expected_flags.json`, zero missed, zero
extra. `flags.csv`/`flags.parquet` are sorted and deterministic, and
`RunContext.add_flags` (extending T1.6's evidence layer) records their
hashes, rule pack and version in the manifest.

## Why it matters for audit

`inputs` is the whole point. A flag that just says "R003 fired on
ERP-9020" asks a reviewer to trust the code; a flag whose `inputs` says
`{"privileged_entitlements": ["SYSTEM_ADMIN"], "last_login": "2025-12-30",
"days_since_login": 91, "dormant_days_threshold": 90}` lets anyone with a
calendar check the rule's own stated logic (`days_since_login >
dormant_days_threshold`) by hand, with no trust in the implementation
required at all. That is what PCAOB re-performance actually means: not
"re-run the same code," but "independently confirm the same conclusion."
The spec-first document is what makes the *rule itself* auditable before
a single test exists -- a reviewer can read R004's spec and ask "is that
really the right definition of entitlement creep?" entirely separately
from asking "does the code do what the spec says?"

## Key concepts

- **A pure function over an assembled context, never a database or file
  query.** Every rule takes `RuleContext` and returns `list[Flag]`, full
  stop. This is what makes each one trivially unit-testable with
  hand-built fixtures (`tests/test_rules.py`) independent of the real
  synthetic generator, and what the DuckDB re-performance (T1.11) will
  mirror structurally without needing Python at all.
- **Versioning travels with every flag, not just the rule pack.**
  `rule_version` on each `Flag` means a future `uar_core` v1.1.0 doesn't
  invalidate evidence from a run that used v1.0.0 -- the flag itself says
  which version produced it.
- **Enrichment lives in context-building, not in rules.** `privileged` on
  an `Entitlement` is set once, in `context.py`'s `enrich_privileged`, by
  checking the governed catalog -- R003 just reads `entitlement.privileged`
  and never touches the catalog itself. One place to get this right,
  not five.
- **"Known limitations" in a rule spec is not a weakness -- it's
  precision.** R004 explicitly states it only catches entitlements the
  department-entitlement map actually lists; an entitlement missing from
  the map entirely is a map-governance gap, not a rule bug. Writing that
  down is what lets `docs/audit/limitations.md` stay accurate rather than
  silently overpromising.

## Try it yourself

```powershell
.\.venv\python.exe -m pytest -q tests\test_rules.py tests\test_rules_integration.py -v
```

Then open `tests/test_rules_integration.py::test_boundary_identities_land_exactly_where_the_plan_says`
and `data/synthetic/README.md`'s "Planted anomalies" section side by
side -- every named account in that test traces to a specific line in
`src/auditintel/synthetic/plan.py`. Pick one (say `ERP-9022`, the R003
boundary) and follow it through: the plan's `last_login_by_period`, the
raw CSV `generate` writes, the mapping that reads it back in, and finally
why `r003_privileged_and_dormant` doesn't flag it.

## What an auditor would ask

- *"Can I verify a flag without trusting your code?"* Answered: every
  flag's `inputs` contains exactly what the spec says the rule uses;
  `test_flag_inputs_are_sufficient_to_rederive_r001_by_hand` and the R003
  equivalent demonstrate re-deriving the determination from `inputs`
  alone.
- *"Does the implementation actually match the specification?"*
  Partially answered: every rule's positive/negative/boundary tests trace
  to spec language, and the end-to-end test proves the whole pack against
  an independent answer key. Not yet answered: an *independently
  re-implemented* version (DuckDB, T1.11) that could catch a bug shared
  between the spec's intent and this Python implementation's mistake.
- *"Is this wired into the actual `auditintel run` command yet?"* Not
  yet -- `evaluate_control` and `RunContext.add_flags` both exist and are
  proven correct, but there is still no single CLI command that pulls
  every population, reconciles, evaluates rules, and finalizes one
  manifest in sequence. That gap has now persisted across three tasks
  (T1.6, T1.7, T1.8) and is flagged in `PROGRESS.md` as worth a decision:
  fold it into an upcoming task, or add a dedicated one.
- *"What happens to a privileged flag the catalog doesn't recognize?"*
  Answered: `Entitlement.privileged` defaults to `False` and is only ever
  set `True` by an explicit catalog match -- an unrecognized or
  uncatalogued entitlement is treated as non-privileged, never the
  reverse. Whether that's the right default-closed direction for this
  specific case (versus failing the run on an uncatalogued entitlement)
  is worth a second look in `docs/audit/limitations.md`.
