# 16 - Versioned Evidence

## What we built

Every `manifest.json` now carries a `schema_version` (currently `"2"`).
Each manifest schema the engine has ever published is kept, frozen, in
`src/auditintel/evidence/manifest_schemas/`:

- `manifest.v1.schema.json`: the Phase 1 shape, moved byte for byte from
  the old `manifest.schema.json`. A test pins its SHA-256, so it can never
  be "tidied up" later.
- `manifest.v2.schema.json`: v1 plus `schema_version`. A test checks it
  equals what the `Manifest` model generates today.

`auditintel verify` reads the version a run declares and validates the
manifest against *that* schema, not the newest one. The rules are strict:

- No `schema_version` key means version 1, because Phase 1 never wrote the
  key. The frozen v1 schema forbids unknown fields, so only a manifest of
  exactly the Phase 1 shape passes.
- A declared version must be a published version string, exactly. `"3"`,
  `2` (a number) and `"v2"` all fail with one clear reason. Declaring
  `"1"` also fails: version 1 never wrote the field.

A real Phase 1 run is committed under `tests/fixtures/legacy_runs/` and
verified on every test run. `.gitattributes` marks it `-text` so git never
rewrites its line endings and breaks its hashes.

## Why it matters for audit

This is about **tamper evidence over time** (attribute A13) and the
**re-performability** of evidence (AS 1105). An auditor may re-verify Q1
evidence in Q4, or during next year's roll-forward, long after the code
has changed. If the newest code rejects old runs because their shape is
older, there are only two bad options: "patch" the old evidence (which
breaks immutability, rule 5) or loosen verify (which weakens every run).
Versioning removes the dilemma. Old evidence is judged by the rules it
was written under, and those rules are themselves frozen and hashed.

It also supports **change management** over the tool. A schema change is
now a visible event: a new file, a new version number, a pinned hash for
the old one. It is not a silent edit.

## Key concepts

- **Schema version vs. code version.** `code_identity` says which code
  wrote a run. `schema_version` says which *contract* the manifest follows.
  Many code changes leave the contract alone. Only contract changes bump
  the version.
- **Frozen schemas.** A published schema is never edited again. If the
  contract must change, publish v3 next to v2.
- **Fail closed on the unknown.** A verifier that guessed which schema an
  unknown version meant could let a malformed manifest pass. Refusing is
  the only safe answer.
- **Legacy fixture as proof.** Stripping `schema_version` from a new run
  would only prove the new code reads its own output. A copy of a run
  written by the *old* code proves backward compatibility honestly. The
  trade-off is about 270 KB in the repo.

## Try it yourself

```powershell
auditintel verify tests/fixtures/legacy_runs/UAR-Q_20261111T161605190441Z
```

Look for `PASS` and `checked: manifest schema (version 1)`. Then run a
fresh synthetic run (see doc 06) and verify it. The same line should say
`version 2`.

```powershell
pytest -q tests/test_manifest_versions.py -v
```

Read `test_unknown_schema_version_fails_verify_with_a_clear_reason` and
`test_superseded_schemas_are_frozen`. To see the freeze working, add a
space to `manifest.v1.schema.json` in a scratch copy of the repo and
re-run. The pinned-hash test fails. (Don't do it in a run directory.)

## What an auditor would ask

- *"Can you still verify evidence produced before your last upgrade?"*
  Yes. `test_run_written_before_this_phase_verifies` verifies a committed
  Phase 1 run on every test run, and the command above shows it.
- *"How do I know the old schema wasn't loosened to make old runs pass?"*
  The v1 schema's SHA-256 is pinned in `tests/test_manifest_versions.py`,
  and its Phase 1 content is `manifest.schema.json` at commit `780acc6`.
  Compare them.
- *"What happens with a manifest from a version you don't recognize?"*
  Verify FAILs with `declares unknown schema_version ...` and names the
  published versions. See `test_unknown_schema_version_fails_verify_with_a_clear_reason`.
- *"Who approves a new schema version?"* Eddie, through the commit review.
  That is the current change control. There is no separate release gate
  yet (see `limitations.md`). **Not yet fully answered.**
- *"Will verify still work after `src/` itself is rewritten?"* Only for
  versions the code still ships. Retiring a schema would strand old runs,
  so none is ever removed. Nothing enforces that yet beyond
  `test_every_published_version_has_a_schema_file`.
