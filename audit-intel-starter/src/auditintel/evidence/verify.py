"""`auditintel verify`: independently check a completed run directory and
print PASS, or FAIL with every reason (PLAN.md T1.11).

Verify reads only the run directory. It does not re-run the engine or read
the working-tree config, reference data or synthetic data, which may have
changed since the run. It checks:

1. `manifest.json` parses and validates, using `jsonschema` (a tool
   independent of the pydantic model that wrote it), against the frozen
   schema of the version it was written with (PLAN.md T2.1): its
   `schema_version`, or version 1 when the key is absent. A version this
   engine never published is a FAIL, never a guess.
2. The run's own status is PASSED. A FAILED run is evidence of a failure,
   not of a control that operated.
3. Every hash: each file in `Manifest.artifacts` is present and matches.
   No unrecorded file sits in the run directory. Every hash named
   elsewhere in the manifest (config, mappings, reference data,
   snapshots, flags, review outputs) agrees with the file it describes.
4. Reconciliation: every hop in `reconciliation.csv` is OK, and its
   numbers agree with the manifest, the snapshots' actual row counts and
   `exclusions.csv`.
5. Reference data approval was in force on `as_of_date`
   (`approved_on <= as_of_date <= effective_through`), read from the
   copied sidecars.
6. Re-performance: the DuckDB SQL in `reperform/` recomputes exclusions,
   the review population's completeness, every flag, review coverage,
   review exceptions and remediation, and each must equal the engine's
   output exactly.

Every check that can run does run, so one FAIL lists every problem found,
not only the first. A check that cannot run (a missing file, a parse
error) is itself a FAIL reason, never a skip.
"""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

import jsonschema
import pyarrow.parquet as pq
import yaml

from auditintel.evidence.manifest import declared_schema_version, manifest_schema_path
from auditintel.evidence.run import UNHASHED_RUN_FILES
from auditintel.reperform import (
    SUPPORTED_RULE_PACK,
    reperform_review,
    reperform_rules,
)
from auditintel.reperform.workspace import effective_rule_params

RECONCILIATION_HOPS = (
    "control_total_vs_raw_count",
    "raw_count_vs_snapshot_rows",
    "snapshot_rows_vs_in_scope_plus_excluded",
    "in_scope_vs_normalized",
)


@dataclass
class VerifyResult:
    run_dir: Path
    checks_run: list[str] = field(default_factory=list)
    failures: list[str] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return not self.failures

    def report(self) -> str:
        lines = [f"Verify {self.run_dir.name}: {'PASS' if self.passed else 'FAIL'}"]
        lines += [f"  checked: {name}" for name in self.checks_run]
        lines += [f"  FAIL: {reason}" for reason in self.failures]
        return "\n".join(lines)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


# --- 1-2. Manifest -----------------------------------------------------------


def _load_manifest(run_dir: Path, result: VerifyResult) -> dict[str, Any] | None:
    path = run_dir / "manifest.json"
    if not path.exists():
        result.failures.append("manifest.json is missing")
        return None
    try:
        manifest = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as exc:
        result.failures.append(f"manifest.json is not valid JSON: {exc}")
        return None
    if not isinstance(manifest, dict):
        result.failures.append("manifest.json is not a JSON object")
        return None
    version, reason = declared_schema_version(manifest)
    if version is None:
        result.failures.append(str(reason))
        return None
    schema = json.loads(manifest_schema_path(version).read_text(encoding="utf-8"))
    errors = sorted(
        jsonschema.Draft202012Validator(schema).iter_errors(manifest), key=lambda e: e.path
    )
    for error in errors:
        location = "/".join(str(p) for p in error.absolute_path) or "(root)"
        result.failures.append(
            f"manifest.json schema violation (schema version {version}) at {location}: "
            f"{error.message}"
        )
    result.checks_run.append(f"manifest schema (version {version})")
    return None if errors else manifest


# --- 3. Hashes ---------------------------------------------------------------


def _named_hashes(manifest: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(manifest field, run-relative path, expected sha256) for every hash
    the manifest records outside `artifacts`."""
    named = [("config_sha256", "inputs/control_config.yaml", manifest["config_sha256"])]
    for rel_path, digest in manifest["mapping_sha256"].items():
        named.append(
            (f"mapping_sha256[{rel_path}]", f"inputs/mappings/{Path(rel_path).name}", digest)
        )
    for source in manifest["sources"]:
        named.append(
            (f"sources[{source['system']}].snapshot_sha256",
             f"snapshots/{source['system']}.parquet", source["snapshot_sha256"])
        )
    flags = manifest.get("flags")
    if flags:
        named += [
            ("flags.flags_csv_sha256", "flags.csv", flags["flags_csv_sha256"]),
            ("flags.flags_parquet_sha256", "flags.parquet", flags["flags_parquet_sha256"]),
        ]
        for rel_path, digest in sorted(flags.get("entitlement_snapshots_sha256", {}).items()):
            named.append((f"flags.entitlement_snapshots_sha256[{rel_path}]", rel_path, digest))
    population = manifest.get("review_population")
    if population:
        named.append(
            ("review_population.review_population_csv_sha256", "review_population.csv",
             population["review_population_csv_sha256"])
        )
    ingestion = manifest.get("review_ingestion")
    if ingestion:
        for name in ("review_coverage", "review_exceptions", "remediation"):
            named.append(
                (
                    f"review_ingestion.{name}_csv_sha256",
                    f"{name}.csv",
                    ingestion[f"{name}_csv_sha256"],
                )
            )
    return named


def check_hashes(run_dir: Path, manifest: dict[str, Any], result: VerifyResult) -> None:
    artifacts: dict[str, str] = manifest.get("artifacts") or {}
    if not artifacts:
        result.failures.append(
            "manifest records no artifact hashes (run written before PLAN.md T1.11?)"
        )
    for rel_path, expected in sorted(artifacts.items()):
        path = run_dir / rel_path
        if not path.is_file():
            result.failures.append(f"artifact missing: {rel_path}")
        elif (actual := _sha256(path)) != expected:
            result.failures.append(
                f"hash mismatch: {rel_path} (manifest {expected[:12]}..., actual {actual[:12]}...)"
            )
    for path in sorted(run_dir.rglob("*")):
        rel_path = path.relative_to(run_dir).as_posix()
        if path.is_file() and rel_path not in artifacts and rel_path not in UNHASHED_RUN_FILES:
            result.failures.append(f"unrecorded file in run directory: {rel_path}")
    for field_name, rel_path, expected in _named_hashes(manifest):
        if artifacts.get(rel_path) != expected:
            result.failures.append(
                f"manifest {field_name} does not match the hash recorded for {rel_path}"
            )
    reference = manifest["reference_data_sha256"]
    for name, rel_path in _reference_paths(run_dir).items():
        data_rel = f"inputs/reference/{Path(rel_path).name}"
        meta_rel = f"inputs/reference/{Path(rel_path).stem}.meta.yaml"
        if name not in reference:
            result.failures.append(f"manifest has no reference_data_sha256 entry for {name}")
            continue
        if artifacts.get(data_rel) != reference[name]["data_sha256"]:
            result.failures.append(f"reference data {name}: copied file hash differs from manifest")
        if artifacts.get(meta_rel) != reference[name]["metadata_sha256"]:
            result.failures.append(f"reference data {name}: copied approval metadata hash differs")
    result.checks_run.append(f"hashes ({len(artifacts)} artifacts)")


def _reference_paths(run_dir: Path) -> dict[str, str]:
    config = yaml.safe_load((run_dir / "inputs" / "control_config.yaml").read_text("utf-8"))
    return dict(config["reference_data"])


# --- 4. Reconciliation -------------------------------------------------------


def check_reconciliation(run_dir: Path, manifest: dict[str, Any], result: VerifyResult) -> None:
    rows = _read_csv(run_dir / "reconciliation.csv")
    by_hop = {(r["system"], r["hop"]): r for r in rows}
    exclusions_by_system = Counter(r["system"] for r in _read_csv(run_dir / "exclusions.csv"))
    for row in rows:
        if row["status"] != "OK" or row["left_value"] != row["right_value"]:
            result.failures.append(
                f"reconciliation break: {row['system']} {row['hop']} "
                f"({row['left_value']} vs {row['right_value']}, status {row['status']})"
            )
    for source in manifest["sources"]:
        system = source["system"]
        missing = [hop for hop in RECONCILIATION_HOPS if (system, hop) not in by_hop]
        if missing:
            result.failures.append(f"reconciliation for {system} is missing hop(s): {missing}")
            continue
        snapshot_rows = pq.read_metadata(run_dir / "snapshots" / f"{system}.parquet").num_rows
        total_hop = by_hop[(system, "control_total_vs_raw_count")]
        snapshot_hop = by_hop[(system, "raw_count_vs_snapshot_rows")]
        scope_hop = by_hop[(system, "snapshot_rows_vs_in_scope_plus_excluded")]
        in_scope = int(by_hop[(system, "in_scope_vs_normalized")]["left_value"])
        expectations = (
            ("control total", total_hop["left_value"], source["control_total"]),
            ("raw row count", total_hop["right_value"], source["raw_row_count"]),
            ("snapshot rows", snapshot_hop["right_value"], snapshot_rows),
            (
                "in scope + excluded",
                scope_hop["right_value"],
                in_scope + exclusions_by_system[system],
            ),
        )
        for label, recorded, actual in expectations:
            if int(recorded) != int(actual):
                result.failures.append(
                    f"reconciliation for {system}: recorded {label} {recorded} "
                    f"but evidence shows {actual}"
                )
    result.checks_run.append("reconciliation")


def check_control_totals(run_dir: Path, manifest: dict[str, Any], result: VerifyResult) -> None:
    """Agree each source's recorded control total to the copied
    independent control-total file it was read from (finding M-02)."""
    for source in manifest["sources"]:
        rel_path, key = source.get("control_total_file"), source.get("control_total_key")
        if not rel_path or not key:
            result.failures.append(
                f"{source['system']}: control-total source file not recorded in the manifest"
            )
            continue
        totals = json.loads((run_dir / rel_path).read_text(encoding="utf-8"))
        if key not in totals or int(totals[key]) != int(source["control_total"]):
            result.failures.append(
                f"{source['system']}: manifest control total {source['control_total']} does not "
                f"match {rel_path}[{key!r}] = {totals.get(key)}"
            )
    result.checks_run.append("control totals agree to retained source files")


# --- 5. Reference data -------------------------------------------------------


def check_reference_data(run_dir: Path, manifest: dict[str, Any], result: VerifyResult) -> None:
    as_of = date.fromisoformat(manifest["as_of_date"])
    for name, rel_path in sorted(_reference_paths(run_dir).items()):
        meta_path = run_dir / "inputs" / "reference" / f"{Path(rel_path).stem}.meta.yaml"
        meta = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
        missing = [k for k in ("version", "approved_by", "approved_on", "effective_through")
                   if not meta.get(k)]
        if missing:
            result.failures.append(f"reference data {name}: approval metadata missing {missing}")
            continue
        approved_on = date.fromisoformat(str(meta["approved_on"]))
        effective_through = date.fromisoformat(str(meta["effective_through"]))
        if not approved_on <= as_of <= effective_through:
            result.failures.append(
                f"reference data {name}: approval not effective on as_of_date {as_of} "
                f"(approved {approved_on}, effective through {effective_through})"
            )
    result.checks_run.append("reference data approval effective on as_of_date")


# --- 6. Re-performance -------------------------------------------------------


def _compare(label: str, engine: set, independent: set, result: VerifyResult) -> None:
    for item in sorted(engine - independent, key=str):
        result.failures.append(f"re-performance mismatch ({label}): engine only {item}")
    for item in sorted(independent - engine, key=str):
        result.failures.append(f"re-performance mismatch ({label}): re-performance only {item}")


def _engine_exception_key(row: dict[str, str]) -> tuple[str, str, str]:
    details = json.loads(row["details_json"])
    kind = row["exception_type"]
    if kind == "rubber_stamp":
        return kind, details["reviewer_id"], str(details["item_count"])
    detail = str(details["days_late"]) if kind == "late" else ""
    return kind, f"{details['system']}/{details['account_id']}", detail


def check_reperformance(
    run_dir: Path,
    manifest: dict[str, Any],
    result: VerifyResult,
    overrides: dict[str, Any] | None = None,
) -> None:
    flags = manifest.get("flags")
    if not flags:
        result.failures.append("run has no flags to re-perform")
        return
    pack = (flags["rule_pack"], flags["rule_pack_version"])
    if pack != SUPPORTED_RULE_PACK:
        result.failures.append(
            f"no independent re-performance exists for rule pack {pack[0]} {pack[1]}"
        )
        return

    rules = reperform_rules(run_dir, overrides=overrides)
    engine_flags = {
        (r["rule_id"], r["system"], r["account_id"], r["identity_id"] or None)
        for r in _read_csv(run_dir / "flags.csv")
    }
    _compare("flags", engine_flags, set(rules.flags), result)
    engine_excluded = {
        (r["system"], r["record_key"]) for r in _read_csv(run_dir / "exclusions.csv")
    }
    _compare("exclusions", engine_excluded, set(rules.excluded), result)
    population = _read_csv(run_dir / "review_population.csv")
    _compare(
        "review population completeness",
        {(r["system"], r["account_id"]) for r in population},
        set(rules.in_scope_accounts),
        result,
    )
    _compare(
        "reviewer routing",
        {(r["system"], r["account_id"], r["assigned_reviewer"]) for r in population},
        set(rules.assignments),
        result,
    )
    customization = manifest.get("customization")
    if customization is not None and customization["rules_enabled"] != list(rules.rules_run):
        result.failures.append(
            f"manifest customization.rules_enabled {customization['rules_enabled']} differs "
            f"from the rules the copied config enables {list(rules.rules_run)}"
        )
    result.checks_run.append(
        f"re-performance: {len(rules.flags)} flags (rules {', '.join(rules.rules_run)}), "
        "exclusions, review population, reviewer routing"
    )

    if not manifest.get("review_ingestion"):
        result.checks_run.append("re-performance: no decisions ingested, review checks not run")
        return
    check_decision_binding(run_dir, manifest, result)
    review = reperform_review(run_dir, overrides=overrides)
    engine_coverage = {
        (r["system"], r["account_id"], r["status"], r["decided_by"], r["decision"], r["timely"])
        for r in _read_csv(run_dir / "review_coverage.csv")
    }
    _compare("review coverage", engine_coverage, set(review.coverage), result)
    engine_exceptions = {
        _engine_exception_key(r) for r in _read_csv(run_dir / "review_exceptions.csv")
    }
    _compare("review exceptions", engine_exceptions, set(review.exceptions), result)
    engine_remediation = {
        (r["system"], r["account_id"], r["sla_deadline"], r["status"])
        for r in _read_csv(run_dir / "remediation.csv")
    }
    _compare("remediation", engine_remediation, set(review.remediation), result)
    result.checks_run.append(
        f"re-performance: {len(review.coverage)} coverage rows, "
        f"{len(review.exceptions)} review exceptions, {len(review.remediation)} remediations"
    )


def check_customization(run_dir: Path, manifest: dict[str, Any], result: VerifyResult) -> None:
    """The manifest's `customization` record (schema v3+, PLAN.md T2.3)
    must say exactly what the copied control config says: the same disabled
    rules and rationales, overrides, effective settings, decision labels and
    routing. A summary that drifted from the config it summarizes would
    misstate the control to anyone reading only the manifest."""
    recorded = manifest.get("customization")
    if recorded is None:
        result.checks_run.append("customization: not recorded (manifest predates schema v3)")
        return
    config = yaml.safe_load((run_dir / "inputs" / "control_config.yaml").read_text("utf-8"))
    rules = config.get("rules") or {}
    expected = {
        "rule_settings": effective_rule_params(config),
        "rule_overrides": {
            rule_id: dict(setting["params"])
            for rule_id, setting in sorted(rules.items())
            if setting.get("params")
        },
        "rules_disabled": [
            {"rule_id": rule_id, "rationale": " ".join(str(setting.get("rationale")).split())}
            for rule_id, setting in sorted(rules.items())
            if setting.get("enabled") is False
        ],
        "decision_labels": [
            {"label": str(e["label"]), "outcome": str(e["outcome"])}
            for e in config.get("decision_labels") or []
        ],
        "reviewer_routing": [
            {"strategy": s["strategy"], "field": s.get("field"), "reference": s.get("reference")}
            for s in config.get("reviewer_routing") or []
        ],
    }
    for key, value in expected.items():
        if recorded.get(key) != value:
            result.failures.append(
                f"manifest customization.{key} does not match the copied control config"
            )
    result.checks_run.append(
        f"customization matches the copied config ({len(expected['rules_disabled'])} rule(s) "
        f"disabled, {len(expected['decision_labels'])} decision labels, "
        f"{len(expected['reviewer_routing'])} routing steps)"
    )


def check_review_packets(run_dir: Path, manifest: dict[str, Any], result: VerifyResult) -> None:
    """Every review-population item is in exactly one packet, the packet
    of its assigned reviewer, and every packet row cites the population's
    hash (PLAN.md T1.14.1)."""
    population = manifest.get("review_population")
    if not population:
        return
    expected_hash = population["review_population_csv_sha256"]
    items = Counter(
        (r["system"], r["account_id"], r["assigned_reviewer"])
        for r in _read_csv(run_dir / "review_population.csv")
    )
    packet_files = sorted((run_dir / "review_packets").glob("*.csv"))
    packeted: Counter = Counter()
    for path in packet_files:
        rows = _read_csv(path)
        reviewers = {r["assigned_reviewer"] for r in rows}
        if len(reviewers) != 1:
            result.failures.append(
                f"review packet {path.name} mixes reviewers: {sorted(reviewers)}"
            )
        for row in rows:
            if row.get("review_population_sha256") != expected_hash:
                result.failures.append(
                    f"review packet {path.name} row {row['system']}/{row['account_id']} does not "
                    "cite the review population hash"
                )
            packeted[(row["system"], row["account_id"], row["assigned_reviewer"])] += 1
    for item in sorted((items - packeted) + (packeted - items)):
        result.failures.append(f"review packets do not match the review population at {item}")
    if len(packet_files) != population.get("packet_count", len(packet_files)):
        result.failures.append("review packet count differs from the manifest")
    result.checks_run.append(f"review packets ({len(packet_files)}) cover the population once")


def check_decision_binding(run_dir: Path, manifest: dict[str, Any], result: VerifyResult) -> None:
    """Re-perform the ingest-time binding: every decision row cites this
    run's review-population hash (PLAN.md T1.14.1)."""
    expected = manifest["review_population"]["review_population_csv_sha256"]
    if manifest["review_ingestion"].get("decisions_bound_to") != expected:
        result.failures.append("manifest review_ingestion.decisions_bound_to != review population")
    unbound = [
        f"{r['system']}/{r['account_id']}"
        for r in _read_csv(run_dir / "inputs" / "decisions.csv")
        if r.get("review_population_sha256") != expected
    ]
    if unbound:
        result.failures.append(
            f"{len(unbound)} decision(s) do not cite the review population, e.g. {unbound[:3]}"
        )
    result.checks_run.append("decisions bound to the review population")


# --- Orchestration -----------------------------------------------------------


def _run_check(
    name: str, check: Callable[[], None], result: VerifyResult
) -> None:
    """Run one check. If it cannot run at all, that is a FAIL reason.

    Deliberately broad: any error a check raises -- including one from a
    library reading corrupted evidence -- is recorded as a FAIL and the
    remaining checks still run, so one report lists every problem. An
    exception is never treated as a pass, and never aborts the report.
    """
    try:
        check()
    except Exception as exc:  # noqa: BLE001 - fail closed, record and continue
        result.failures.append(f"{name} could not be completed: {type(exc).__name__}: {exc}")


def verify_run(run_dir: Path, *, reperform_overrides: dict[str, Any] | None = None) -> VerifyResult:
    """Verify one run directory. `reperform_overrides` exists only so tests
    can show a changed threshold is caught; the CLI never passes it."""
    result = VerifyResult(run_dir=run_dir)
    if not run_dir.is_dir():
        result.failures.append(f"run directory not found: {run_dir}")
        return result
    manifest = _load_manifest(run_dir, result)
    if manifest is None:
        return result
    if manifest["status"] != "PASSED":
        result.failures.append(
            f"run status is {manifest['status']}: {manifest.get('failure_reason')}"
        )
    _run_check("hash check", lambda: check_hashes(run_dir, manifest, result), result)
    if manifest["status"] != "PASSED":
        return result
    _run_check(
        "reconciliation check", lambda: check_reconciliation(run_dir, manifest, result), result
    )
    _run_check(
        "control total check", lambda: check_control_totals(run_dir, manifest, result), result
    )
    _run_check(
        "reference data check", lambda: check_reference_data(run_dir, manifest, result), result
    )
    _run_check(
        "customization check", lambda: check_customization(run_dir, manifest, result), result
    )
    _run_check(
        "review packet check", lambda: check_review_packets(run_dir, manifest, result), result
    )
    _run_check(
        "re-performance",
        lambda: check_reperformance(run_dir, manifest, result, reperform_overrides),
        result,
    )
    return result
