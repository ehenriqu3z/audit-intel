# 06 - Evidence: Hashes, Manifests and Code Identity

## What we built

A `RunContext` that creates `runs/<run_id>/` (refusing to overwrite one
that exists), writes a deterministic Parquet snapshot per pulled system
under `snapshots/`, and on `finalize()` writes `manifest.json` and
`run_log.jsonl`. The manifest records the control's identity and
`as_of_date`; a hash of the control config, every mapping file, and every
reference-data file (data **and** its approval sidecar); `code_identity`
(git HEAD, a dirty flag scoped to this directory, and a SHA-256 over all
of `src/` independent of git); the `requirements.lock` hash and Python
version; per-source evidence (connector type, source-file hash, raw row
count, snapshot hash, control total); and a status
(`PASSED`/`FAILED`) plus `run_classification` (`production` only when the
tree is clean *and* HEAD is exactly tagged, otherwise `development`). A
JSON Schema, generated from the `Manifest` model itself, lets
`tests/test_run.py` validate a written manifest with the completely
independent `jsonschema` library -- not just by re-parsing it with the
same pydantic class that wrote it.

## Why it matters for audit

This is the infrastructure every other piece of evidence will sit on top
of. A hash only proves something if it is **reproducible**: the same
inputs must produce the same bytes, every time, on every machine. That
sounds obvious until you hit the details that break it in practice --
dict iteration order, a Parquet writer's compression metadata, a
`datetime.now()` sitting somewhere it shouldn't. `code_identity` answers
the change-management question directly: not "what does git say changed"
but "what code, exactly, ran this specific execution" -- including a
content hash that still works if git history were ever unavailable.
`run_classification` is the guardrail against a report accidentally being
treated as a production control result when it was actually produced by
someone's half-finished working tree.

## Key concepts

- **Determinism has several independent failure modes, and you have to
  defend each one.** Row order (sort by full content, not upstream
  iteration order), column order and dtype (take from the model
  declaration, not a dict's insertion order), and no embedded wall-clock
  anywhere in the file format itself (parquet doesn't timestamp its own
  output by default, but it's worth testing rather than assuming).
- **A hash and a signature are not the same thing.** `src_sha256` proves
  two code trees are byte-identical; it says nothing about who approved
  either one. That's what `run_classification`'s tag requirement is for
  -- a tag is a human decision recorded in git, which a hash alone can
  never substitute for.
- **Independent validation beats self-validation.** The JSON Schema is
  *generated from* the pydantic model (so it can't silently drift), but
  it is *validated with a different library* (`jsonschema`, not
  pydantic) -- if `Manifest.model_validate()` and `jsonschema.validate()`
  both accept the same JSON, that's two independently-implemented parsers
  agreeing, not one tool checking its own homework.
- **"Keep failed runs" is mostly an absence of code, not a feature.**
  `create_run_directory` never deletes anything; `finalize(status="FAILED")`
  just writes a manifest that says so. The discipline is in never adding
  a cleanup step, not in building a sophisticated failure-recovery system.
- **Reference-data hashing covers the sidecar too.** `reference_data_sha256`
  hashes both a register's data file and its `.meta.yaml` approval
  sidecar -- the approval metadata is as much "the reference data" as the
  rows themselves; a run's evidence should be able to prove exactly which
  approved version of the register it used.

## Try it yourself

```powershell
.\.venv\python.exe -m pytest -q tests\test_snapshot.py tests\test_code_identity.py tests\test_run.py -v
```

Then open `src/auditintel/evidence/manifest_schemas/manifest.v2.schema.json`
(the current version since T2.1; see `16-versioned-evidence.md`) and
`src/auditintel/evidence/manifest.py` side by side -- notice the schema
has no description that isn't derivable from the model. Try editing
`manifest.py` to add a field, then re-run
`test_committed_manifest_schema_file_matches_the_model` -- watch it fail
until you regenerate the schema file, proving the guard actually works.

## What an auditor would ask

- *"If I run this twice with the same inputs, do I get the same
  evidence?"* Answered for the hash-bearing fields:
  `test_two_fresh_runs_from_identical_inputs_have_identical_source_hashes`
  checks `config_sha256`, `mapping_sha256`, `reference_data_sha256`,
  `code_identity.src_sha256` and every snapshot hash match across two
  fresh runs. `run_id`, wall-clock timestamps in the log, and
  `code_identity.git_head`/`dirty` (which can legitimately shift between
  runs if something else changes the tree) are expected to differ.
- *"What happens to the evidence from a run that fails partway through?"*
  Answered: nothing is deleted. A snapshot already written stays on disk,
  recorded in the `FAILED` manifest's `sources` list, and the log shows
  exactly which steps completed before the failure
  (`test_a_run_partway_through_still_keeps_its_snapshots_on_failure`).
- *"Could someone just edit a run folder's hash values to match tampered
  data?"* Not yet answered -- nothing today *recomputes and compares*
  these hashes against the actual files after the fact. That's
  `auditintel verify` (T1.11); T1.6 only proves the hashes are computed
  correctly and recorded, not that tampering after the fact is caught.
- *"Does this run manifest mean the control passed?"* Explicitly not yet
  -- `status: PASSED` here only means the evidence-writing infrastructure
  completed without error. No rule evaluation, reconciliation or review
  coverage exists yet (T1.7/T1.8/T1.9); this manifest is proof of
  extraction and snapshotting, nothing more.
