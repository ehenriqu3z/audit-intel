# 17 - Rule Packs as Plugins

## What we built

A **contract** that any detection rule pack must meet, and a **registry**
that holds the packs this engine can run (PLAN.md T2.2).

- `src/auditintel/rules/pack.py` defines `RulePack`. A pack declares its
  name, its version, a pydantic **settings model**, the **reference-data
  keys** it reads, its **rule registry** (rule ID to pure function), and a
  function that builds its own context from generic run inputs.
- `src/auditintel/rules/registry.py` holds the packs. `KNOWN_RULE_PACKS`
  is now a live view of the registry, not a hand-typed set in the config
  model. Registering a second pack under an existing name is refused.
- `uar_core` was ported onto the contract with **no logic change**. Its
  settings model, `UarCoreSettings`, accepts exactly one setting:
  `dormant_days`, a strict integer of at least 1.
- `rules/pipeline.py` now looks the pack up by the name in the control
  config. It no longer imports `uar_core` or reads `dormant_days` by name.
- `ControlConfig` now checks the config against the pack it names. The
  version must match, `rule_params` must validate under the pack's
  settings model, and the `reference_data` keys must equal what the pack
  declares plus what the review stage reads. A missing key fails, and so
  does an extra key.

## Why it matters for audit

- **Logic accuracy (attribute A04).** A misspelled setting is the rule-logic
  version of a silent mapping default. If `dormant_dayz: 60` were quietly
  ignored, R003 would run on some other threshold while the config
  *looked* like it said 60. The settings model forbids unknown keys, so
  that config never runs.
- **Change control.** A new pack is a change to `rules/` and nothing else.
  The test-only pack in `tests/test_rule_packs.py` runs a full control
  with no edit to `engine/`, `evidence/` or `review/`. A reviewer of a new
  pack therefore reads one folder, not the whole pipeline.
- **Version integrity.** A config that names `rule_pack_version: "1.0.1"`
  fails against an engine whose `uar_core` is `1.0.0`. Every flag must
  carry the pack's version and a rule ID the pack registers, so
  `flags.csv` cannot attribute a result to logic that did not produce it.

## Key concepts

- **Plugin contract.** The engine knows *that* a pack has settings, not
  *which* settings.
- **Settings get their own schema.** Each pack validates its own
  parameters. `extra="forbid"` is mandatory: `RulePack` rejects a settings
  model that would ignore unknown keys.
- **Least privilege for reference data.** A pack receives only the paths
  for the keys it declared, and the config may not list keys nobody reads.
- **Fail closed when no re-performance exists.** `verify` re-performs only
  packs with an independent SQL implementation. The test-only pack's run
  completes, but `verify` FAILs with "no independent re-performance exists
  for rule pack test_only_pack 0.0.1". A new pack is not audit-ready until
  it has one.

## Try it yourself

```powershell
pytest -q tests/test_rule_packs.py
```
All 21 tests should pass. Then break a config on purpose:

```powershell
(Get-Content config\controls\uar_quarterly.yaml) -replace 'dormant_days: 90','dormant_dayz: 90' | Set-Content $env:TEMP\bad.yaml
python -c "from pathlib import Path; from auditintel.model import load_control_config; load_control_config(Path(r'$env:TEMP\bad.yaml'))"
```
Look for `rule pack uar_core settings are invalid`, naming `dormant_dayz`
as extra and `dormant_days` as missing. Also try `rule_pack_version: "1.0.1"`.

## What an auditor would ask

- *"How do I know the threshold in the config is the one the rule used?"*
  Answered. The config is validated against `UarCoreSettings` before the
  run starts, the config is copied into `inputs/` and hashed, and each R003
  flag's `inputs` records `dormant_days_threshold`. DuckDB re-performance
  reads the same copied config.
- *"Could a new rule pack change the pipeline without anyone noticing?"*
  Partly answered. Packs plug in without engine edits, and any change to
  `src/` changes `code_identity.src_sha256` in the manifest. The approval
  of a new pack is still Eddie's commit review. No release gate exists
  yet (Phase 6).
- *"What stops someone shadowing `uar_core` with another pack of the same
  name?"* Answered: the registry refuses a duplicate name, and packs live
  in `src/`, under the same change control and source hash as the engine.
- *"Is a run from a new pack independently re-performed?"* Not yet, by
  design. `verify` fails such a run until a SQL re-performance is written
  for that pack from its specification.
