"""`auditintel package`: assemble the evidence package an external auditor
works from (PLAN.md T1.12).

The package is written **outside** the run directory, to
`<out_dir>/<run_id>/evidence/`. A run directory is immutable evidence
(CLAUDE.md rule 5), and verify fails any run directory with an unrecorded
file in it, so packaging must never add to it.

The package is a *view* of verified evidence, never a substitute for it:

- Packaging runs `verify_run` first and refuses a run that does not PASS.
  A package can only be built over evidence that re-performed cleanly.
- Every report is copied byte for byte, and `EVIDENCE_INDEX.md` records
  each run artifact's SHA-256 next to the attribute IDs it supports and
  the command that re-performs it. The auditor can re-hash any copy and
  match it to the index and to the run's own `manifest.json`.
- `completeness_accuracy_memo.md` is generated from the manifest and the
  run's reconciliation, exclusion and approval records, not written by
  hand, so it cannot drift from the evidence it summarizes.
- Nothing in the package reads the wall clock, so packaging the same run
  twice produces byte-identical files (`PACKAGE_HASHES.json` proves it).
"""

from __future__ import annotations

import csv
import fnmatch
import hashlib
import json
import shutil
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

from auditintel.evidence.verify import RECONCILIATION_HOPS, VerifyResult, verify_run

ARTIFACT_ATTRIBUTES: tuple[tuple[str, tuple[str, ...], str], ...] = (
    # (run-relative glob, attribute IDs supported, how to re-perform)
    ("manifest.json", ("A13", "A14", "A15"),
     "Validate against manifest_schemas/manifest.v<schema_version>.schema.json (v1 if the key "
     "is absent); `auditintel verify` recomputes every hash it lists."),
    ("run_log.jsonl", ("A03", "A12", "A16"),
     "Read in order: each step's PASSED/FAILED status, including reference-data approval checks."),
    ("reconciliation.csv", ("A01",),
     "Compare each hop's left/right values to the control total, raw count and snapshot rows."),
    ("exclusions.csv", ("A02",),
     "Re-apply the scoping filters in inputs/control_config.yaml to the snapshots."),
    ("match_report.csv", ("A03",),
     "Join each account's identity key to the HRIS snapshot; no key may match twice."),
    ("flags.csv", ("A04", "A05"),
     "Run reperform/sql/r00*.sql against the snapshots; `auditintel verify` does this."),
    ("flags.parquet", ("A04", "A05"), "Same content as flags.csv in typed form."),
    ("review_population.csv", ("A06", "A07"),
     "Every in-scope account appears once; no assigned reviewer is the account holder."),
    ("review_coverage.csv", ("A06", "A08", "A09"),
     "Run reperform/sql/review_coverage.sql; one row per population item."),
    ("review_exceptions.csv", ("A07", "A08", "A10"),
     "Run reperform/sql/review_exceptions.sql."),
    ("remediation.csv", ("A11",),
     "Run reperform/sql/remediation.sql against snapshots/follow_up/."),
    ("review_packets/*.csv", ("A06", "A07"),
     "One packet per reviewer; together they equal review_population.csv, each row citing "
     "its hash. Decisions must cite the same hash (`auditintel verify` re-checks both)."),
    ("snapshots/follow_up/*.parquet", ("A11",),
     "The P2 extract each revoke is checked against."),
    ("snapshots/*.parquet", ("A01", "A14"),
     "Row counts must equal reconciliation.csv's snapshot_rows; hash must match the manifest."),
    ("inputs/control_config.yaml", ("A02", "A04", "A14"),
     "Hash must equal manifest config_sha256; holds the parameters every rule used."),
    ("inputs/mappings/*", ("A16",), "Hash must equal manifest mapping_sha256."),
    ("inputs/reference/*", ("A12",),
     "Check approved_on <= as_of_date <= effective_through in each .meta.yaml sidecar."),
    ("inputs/decisions.csv", ("A09",),
     "The reviewer decision file exactly as ingested; every row cites the review population hash."),
    ("inputs/control_totals/*", ("A01",),
     "The independent control-total source; verify agrees each manifest total to it."),
)
"""Which control attributes (docs/audit/attribute-matrix.md) each run
artifact is evidence for. First matching pattern wins.
`tests/test_package.py` checks every ID here is a defined attribute, and
every artifact in a real run matches some pattern."""

REPORTS_DIR = "reports"


class PackageError(RuntimeError):
    """The package could not be built (the run failed verify, or the
    output already exists). Never partially written over."""


@dataclass(frozen=True)
class PackageResult:
    package_dir: Path
    files: dict[str, str]
    """SHA-256 of every file in the package, keyed by relative path."""


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_text(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


def attributes_for(rel_path: str) -> tuple[tuple[str, ...], str] | None:
    for pattern, attributes, how in ARTIFACT_ATTRIBUTES:
        if fnmatch.fnmatchcase(rel_path, pattern):
            return attributes, how
    return None


# --- EVIDENCE_INDEX.md ---------------------------------------------------------


def _customization_section(manifest: dict[str, Any]) -> list[str]:
    """How this control is customized (PLAN.md T2.3), from the manifest's
    `customization` record, which verify has already agreed to the copied
    config. Disabled rules are listed with their rationale, like scoping
    filters, so a reader sees what the control does *not* detect."""
    lines = ["## Client customization", ""]
    custom = manifest.get("customization")
    if custom is None:
        return lines + [
            "Not recorded: this run's manifest predates schema version 3. It ran the fixed "
            "Phase 1 behaviour (every rule, labels retain/revoke/modify, routing "
            "application_owner > manager > escalation).",
            "",
        ]
    settings = ", ".join(f"`{k}` = {v}" for k, v in sorted(custom["rule_settings"].items()))
    lines.append(f"- Rules run: {', '.join(custom['rules_enabled'])}")
    lines.append(f"- Effective rule settings: {settings or 'none'}")
    for rule_id, params in sorted(custom["rule_overrides"].items()):
        overrides = ", ".join(f"`{k}` = {v}" for k, v in sorted(params.items()))
        lines.append(f"- Per-rule override: {rule_id}: {overrides}")
    if custom["rules_disabled"]:
        lines.append("- Rules disabled (with rationale):")
        lines += [f"  - **{d['rule_id']}**: {d['rationale']}" for d in custom["rules_disabled"]]
    else:
        lines.append("- Rules disabled: none")
    labels = ", ".join(f"`{d['label']}` = {d['outcome']}" for d in custom["decision_labels"])
    lines.append(f"- Decision labels (label = outcome): {labels}")
    steps = [
        s["strategy"] + (f" ({s['field']} via {s['reference']})" if s.get("field") else "")
        for s in custom["reviewer_routing"]
    ]
    lines.append(f"- Reviewer routing, in order: {' > '.join(steps)}")
    return lines + [""]


def _evidence_index(run_dir: Path, manifest: dict[str, Any], verify: VerifyResult) -> str:
    rows = dict(manifest["artifacts"])
    rows["manifest.json"] = _sha256(run_dir / "manifest.json")
    rows["run_log.jsonl"] = _sha256(run_dir / "run_log.jsonl")
    lines = [
        f"# Evidence Index: {manifest['run_id']}",
        "",
        f"- Control: {manifest['control_id']} v{manifest['control_version']}",
        f"- As-of date: {manifest['as_of_date']}",
        f"- Run status: {manifest['status']}; classification: {manifest['run_classification']}",
        f"- Manifest schema version: {manifest.get('schema_version', '1 (pre-versioning)')}",
        f"- Verify result at packaging: **{'PASS' if verify.passed else 'FAIL'}**",
        "",
        "Each run artifact, its SHA-256, the control attributes "
        "(`docs/audit/attribute-matrix.md`) it supports, and how to re-perform it. "
        f"Report copies are under `{REPORTS_DIR}/` and hash identically to the originals.",
        "",
        "`manifest.json` and `run_log.jsonl` are hashed here at packaging time; they are "
        "the two files the manifest cannot cover (see `UNHASHED_RUN_FILES`).",
        "",
        "To re-perform everything at once: `auditintel verify runs/<run_id>`.",
        "",
        *_customization_section(manifest),
        "## Artifacts",
        "",
        "| Artifact | SHA-256 | Attributes | How to re-perform |",
        "| --- | --- | --- | --- |",
    ]
    for rel_path in sorted(rows):
        mapped = attributes_for(rel_path)
        attributes, how = mapped if mapped else ((), "Not mapped to an attribute.")
        lines.append(
            f"| `{rel_path}` | `{rows[rel_path]}` | {', '.join(attributes) or '-'} | {how} |"
        )
    return "\n".join(lines) + "\n"


# --- completeness_accuracy_memo.md --------------------------------------------


def _source_section(
    source: dict[str, Any], recon: list[dict[str, str]], excluded: int
) -> list[str]:
    lines = [
        f"### {source['system']}",
        "",
        f"- Extraction: `{source['connector_type']}` connector over "
        f"`{Path(source['file_path']).name}` (source SHA-256 `{source['source_sha256']}`)",
        f"- Snapshot SHA-256: `{source['snapshot_sha256']}`",
        f"- Independent control total: {source['control_total']} "
        f"(`{source.get('control_total_file')}` key `{source.get('control_total_key')}`); "
        f"raw rows extracted: {source['raw_row_count']}",
        f"- Records excluded by scoping filters: {excluded}",
    ]
    filters = source.get("filters") or []
    if filters:
        lines.append("- Scoping filters (extraction parameters):")
        for f in filters:
            lines.append(
                f"  - `{f['field']} {f['operator']} {f['value']}`: "
                f"{' '.join(str(f.get('rationale', '')).split())}"
            )
    else:
        lines.append("- Scoping filters: none")
    lines += ["", "| Hop | Left | Right | Status |", "| --- | --- | --- | --- |"]
    for row in sorted(recon, key=lambda r: RECONCILIATION_HOPS.index(r["hop"])):
        lines.append(
            f"| {row['hop']} | {row['left_label']} = {row['left_value']} | "
            f"{row['right_label']} = {row['right_value']} | {row['status']} |"
        )
    return lines + [""]


def _reference_section(run_dir: Path, manifest: dict[str, Any]) -> list[str]:
    config = yaml.safe_load((run_dir / "inputs" / "control_config.yaml").read_text("utf-8"))
    lines = [
        "| Reference data | Version | Approved by (role) | Approved on | Effective through "
        "| Data SHA-256 |",
        "| --- | --- | --- | --- | --- | --- |",
    ]
    for name, rel_path in sorted(config["reference_data"].items()):
        meta_path = run_dir / "inputs" / "reference" / f"{Path(rel_path).stem}.meta.yaml"
        meta = yaml.safe_load(meta_path.read_text(encoding="utf-8"))
        digest = manifest["reference_data_sha256"][name]["data_sha256"]
        lines.append(
            f"| {name} | {meta['version']} | {meta['approved_by']} | {meta['approved_on']} | "
            f"{meta['effective_through']} | `{digest}` |"
        )
    return lines


def _completeness_accuracy_memo(
    run_dir: Path, manifest: dict[str, Any], verify: VerifyResult
) -> str:
    reconciliation = _read_csv(run_dir / "reconciliation.csv")
    excluded_by_system = Counter(r["system"] for r in _read_csv(run_dir / "exclusions.csv"))
    breaks = [r for r in reconciliation if r["status"] != "OK"]
    code = manifest["code_identity"]
    lines = [
        f"# Completeness and Accuracy Memo: {manifest['run_id']}",
        "",
        "Generated from the run's manifest and evidence files by `auditintel package`; "
        "not written by hand. Every figure below can be traced to a file listed in "
        "`EVIDENCE_INDEX.md`.",
        "",
        "## Purpose",
        "",
        f"Support reliance on the populations used by control {manifest['control_id']} "
        f"v{manifest['control_version']} as of {manifest['as_of_date']} as information "
        "produced by the entity (IPE): that each population is complete (nothing dropped "
        "between source and review) and accurate (values mapped without silent defaults).",
        "",
        "## Conclusion",
        "",
        (
            f"All {len(reconciliation)} reconciliation hops across "
            f"{len(manifest['sources'])} populations agree (OK)."
            if not breaks
            else f"{len(breaks)} reconciliation hop(s) do NOT agree; see below."
        ),
        f"Independent verification at packaging: **{'PASS' if verify.passed else 'FAIL'}** "
        f"({len(verify.checks_run)} checks, {len(verify.failures)} failures).",
        "",
        "## Populations: extraction parameters, control totals, exclusions, reconciliation",
        "",
    ]
    for source in manifest["sources"]:
        system = source["system"]
        recon = [r for r in reconciliation if r["system"] == system]
        lines += _source_section(source, recon, excluded_by_system[system])
    lines += [
        "## Accuracy",
        "",
        "- Mapping is strict: an unmapped status value, a missing column or a non-ISO-8601 "
        "date fails the run (PLAN.md T1.5). Mapping files used, by SHA-256:",
    ]
    lines += [f"  - `{p}`: `{h}`" for p, h in sorted(manifest["mapping_sha256"].items())]
    if manifest.get("flags"):
        flags = manifest["flags"]
        lines.append(
            f"- Rule pack `{flags['rule_pack']}` v{flags['rule_pack_version']} produced "
            f"{flags['flag_count']} flags; independently re-performed in DuckDB SQL by verify."
        )
    lines += [
        "",
        "## Reference data in force on the as-of date",
        "",
        *_reference_section(run_dir, manifest),
        "",
        "## Run identity",
        "",
        f"- Code: git HEAD `{code['git_head']}`, dirty working tree: {code['dirty']}, "
        f"`src/` SHA-256 `{code['src_sha256']}`",
        f"- Classification: **{manifest['run_classification']}**"
        + (
            " (not a production run: the working tree was dirty or HEAD was not tagged)"
            if manifest["run_classification"] != "production"
            else ""
        ),
        f"- Python {manifest['python_version']}; requirements.lock SHA-256 "
        f"`{manifest['requirements_lock_sha256']}`",
        "",
        "## Limitations",
        "",
        "- Control totals here are produced by the synthetic generator alongside the "
        "extract; in production they must come from an independent query or report.",
        "- Hashes detect change after the run; they do not prevent a consistent rewrite of "
        "files and manifest together (see `docs/audit/limitations.md`).",
        "",
    ]
    return "\n".join(lines)


# --- Orchestration ------------------------------------------------------------


def build_package(run_dir: Path, out_dir: Path) -> PackageResult:
    """Verify `run_dir`, then write its evidence package to
    `out_dir/<run_id>/evidence/`. Refuses a run that fails verify, and
    refuses to overwrite an existing package."""
    verify = verify_run(run_dir)
    if not verify.passed:
        raise PackageError("run did not pass verify; refusing to package:\n" + verify.report())
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    package_dir = out_dir / manifest["run_id"] / "evidence"
    if package_dir.exists():
        raise PackageError(f"package already exists, refusing to overwrite: {package_dir}")
    package_dir.mkdir(parents=True)

    reports_dir = package_dir / REPORTS_DIR
    reports_dir.mkdir()
    for rel_path in sorted(manifest["artifacts"]):
        if rel_path.endswith(".csv") and "/" not in rel_path:  # top-level reports only
            shutil.copyfile(run_dir / rel_path, reports_dir / rel_path)
    _write_text(package_dir / "EVIDENCE_INDEX.md", _evidence_index(run_dir, manifest, verify))
    _write_text(
        package_dir / "completeness_accuracy_memo.md",
        _completeness_accuracy_memo(run_dir, manifest, verify),
    )
    _write_text(package_dir / "verify_report.txt", verify.report() + "\n")

    files = {
        path.relative_to(package_dir).as_posix(): _sha256(path)
        for path in sorted(package_dir.rglob("*"))
        if path.is_file()
    }
    _write_text(
        package_dir / "PACKAGE_HASHES.json",
        json.dumps(files, indent=2, sort_keys=True) + "\n",
    )
    return PackageResult(package_dir=package_dir, files=files)
