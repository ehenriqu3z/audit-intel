# 11 - Re-performance and Tamper Evidence

## What we built

`auditintel verify runs/<id>` checks a finished run using nothing but the
run directory, and prints `PASS`, or `FAIL` with every reason it found:

1. **Manifest schema.** `manifest.json` is validated with `jsonschema`
   against the committed schema for the version the run was written with
   (`manifest_schemas/manifest.v<N>.schema.json`, since T2.1). That is a
   different tool from the pydantic model that wrote it.
2. **Hashes.** Every file in the run directory is recomputed against
   `Manifest.artifacts`. A changed, missing *or added* file fails. Each
   hash the manifest records elsewhere (config, mappings, reference data,
   snapshots, flags, review outputs) must agree with the same file.
3. **Reconciliation.** Every hop in `reconciliation.csv` is `OK`, and its
   numbers agree with the manifest, the snapshots' real row counts and
   `exclusions.csv`.
4. **Reference data.** Each register or catalog's approval was in force
   on `as_of_date`, read from the copied approval sidecars.
5. **Re-performance.** DuckDB SQL in `src/auditintel/reperform/sql/`
   recomputes exclusions, review-population completeness, all R001-R005
   flags, review coverage, review exceptions and remediation. Each result
   must equal the engine's output exactly.

To make this possible, the run now copies its inputs into `inputs/`:
control config, mappings, reference data with sidecars, and the decision
file. It also snapshots the P2 follow-up extract. A run directory can be
re-performed after the working-tree config has moved on.

## Why it matters for audit

- **Logic accuracy and re-performance (A05).** AS 1105 treats
  re-performance as one of the strongest forms of evidence. An auditor
  doesn't trust the rule, they redo it.
- **Tamper evidence (A13).** Evidence must be shown not to have changed
  since it was produced.
- **Reproducibility (A14).** Two fresh runs from identical inputs produce
  byte-identical artifacts (29 files, same hashes), so a result can be
  regenerated rather than taken on faith.

## Key concepts

**Independent implementation.** The SQL was written from
`docs/audit/rule-specifications.md`, not translated from the Python.
`tests/test_reperform.py` scans its imports, and `reperform/` may not
import `engine`, `rules`, `review`, `connectors` or `model`. If both
implementations share a loader they share its bugs. Two implementations
written from one spec can only agree by chance if they both misread it
the same way. When they disagree, verify fails until a human decides
which one is wrong.

**Sensitivity, not just agreement.** A check that always agrees proves
nothing. The tests move `dormant_days` from 90 to 89 and then 91. Exactly
the planted R003 boundary accounts change (`ERP-9022` starts flagging,
`ERP-9020` stops), so the comparison really does depend on the
threshold.

**Collect every failure.** Each check runs even if an earlier one failed.
A check that cannot run at all (e.g. a corrupted Parquet file DuckDB
can't open) is recorded as a FAIL reason, never as a skip or a crash.

**Limits of hashing without object lock.** A hash proves a file matches
the manifest. It does not prove the manifest is original. Anyone with
write access can edit a file, recompute its hash and rewrite
`manifest.json` consistently. Verify catches a *partial* rewrite (see
`test_rewritten_manifest_hash_still_fails_on_named_hash`), but not a
careful one. Closing that gap needs the manifest hash stored somewhere
the writer can't change, such as WORM/object-lock storage or a signed
timestamp. That is listed in `docs/audit/limitations.md` for Phase 7.

## Try it yourself

```powershell
auditintel generate --seed 42
auditintel review prepare config/controls/uar_quarterly.yaml
auditintel generate decisions --seed 42 --review-run runs/<prepared_run_id>
auditintel review ingest config/controls/uar_quarterly.yaml data/synthetic/decisions_p1.csv
auditintel verify runs/<ingest_run_id>
```

(Updated in T1.14: decisions are now ingested in their own run, bound
to the prepared population.) Look for the `checked:` lines and `PASS`. Then copy the run directory
(never edit the original), change one character in the copy's
`flags.csv`, and verify the copy. You should see
`FAIL: hash mismatch: flags.csv`. Open
`src/auditintel/reperform/sql/r003_privileged_and_dormant.sql` beside the
R003 spec. You should be able to check it line by line without reading
any Python.

## What an auditor would ask

- *"How do I know the flags are right?"* Re-performance in an independent
  implementation matches exactly. See `tests/test_reperform.py::test_reperform_matches_flags`
  and the `checked: re-performance` line.
- *"Has the evidence changed since the run?"* A one-byte change fails,
  naming the file: `tests/test_verify.py::test_tamper_detected`.
- *"Could someone have rewritten both the file and the manifest?"* **Not
  yet answered.** Hashing alone can't prove this. It needs object lock
  (Phase 7).
- *"Is the source-to-model mapping re-performed?"* **No.** Re-performance
  starts from the mapped snapshots. Mapping accuracy is evidenced by
  strict mode and the coverage report (T1.5), not by verify.
