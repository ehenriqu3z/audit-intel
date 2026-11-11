"""Tests for run orchestration: directory refusal, manifest schema
validation, and a failed run leaving a manifest and log (PLAN.md T1.6).
"""

from __future__ import annotations

import json
from pathlib import Path

import jsonschema
import pytest

from auditintel.connectors import CsvConnector, PullRequest, load_mapping
from auditintel.evidence import RunContext, create_run_directory, manifest_schema_path
from auditintel.model import Account, Identity, load_control_config
from auditintel.synthetic import generate

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"
MAPPINGS_DIR = REPO_ROOT / "config" / "mappings"


def _validate_manifest(manifest_path: Path) -> None:
    schema = json.loads(manifest_schema_path().read_text(encoding="utf-8"))
    instance = json.loads(manifest_path.read_text(encoding="utf-8"))
    jsonschema.validate(instance=instance, schema=schema)


def _start_run(tmp_path: Path, run_id: str | None = None) -> RunContext:
    config = load_control_config(CONFIG_PATH)
    return RunContext.start(
        runs_dir=tmp_path / "runs",
        repo_root=REPO_ROOT,
        control_config=config,
        config_path=CONFIG_PATH,
        run_id=run_id,
    )


def test_overwriting_a_run_directory_raises(tmp_path: Path) -> None:
    runs_dir = tmp_path / "runs"
    create_run_directory(runs_dir, "run-001")
    with pytest.raises(FileExistsError, match="already exists"):
        create_run_directory(runs_dir, "run-001")


def test_successful_run_produces_a_schema_valid_manifest(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    ctx = _start_run(tmp_path)

    hris_mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    hris_result = CsvConnector().pull(
        PullRequest(system="hris", file_path=data_dir / "hris" / "p1.csv", mapping=hris_mapping)
    )
    hris_total = json.loads((data_dir / "hris" / "control_totals.json").read_text())["p1"]
    ctx.add_source(pull_result=hris_result, control_total=hris_total, record_model=Identity)

    directory_mapping = load_mapping(MAPPINGS_DIR / "directory.yaml")
    directory_result = CsvConnector().pull(
        PullRequest(
            system="directory",
            file_path=data_dir / "directory" / "p1.csv",
            mapping=directory_mapping,
        )
    )
    directory_total = json.loads(
        (data_dir / "directory" / "control_totals.json").read_text()
    )["p1"]
    ctx.add_source(
        pull_result=directory_result, control_total=directory_total, record_model=Account
    )

    manifest = ctx.finalize(status="PASSED")

    assert manifest.status == "PASSED"
    assert manifest.run_classification in ("development", "production")
    assert len(manifest.sources) == 2
    assert {source.system for source in manifest.sources} == {"hris", "directory"}
    assert all(source.raw_row_count == source.control_total for source in manifest.sources)

    manifest_path = ctx.run_dir / "manifest.json"
    assert manifest_path.exists()
    _validate_manifest(manifest_path)

    run_log_path = ctx.run_dir / "run_log.jsonl"
    events = [json.loads(line) for line in run_log_path.read_text(encoding="utf-8").splitlines()]
    assert events[0]["step"] == "start_run"
    assert events[-1]["step"] == "finalize"
    assert events[-1]["status"] == "PASSED"
    assert all((ctx.run_dir / "snapshots" / f"{s}.parquet").exists() for s in ("hris", "directory"))


def test_committed_manifest_schema_file_matches_the_model(tmp_path: Path) -> None:
    """Guards against the schema file silently drifting from Manifest."""
    from auditintel.evidence import generate_manifest_schema

    committed = json.loads(manifest_schema_path().read_text(encoding="utf-8"))
    current = generate_manifest_schema()
    assert committed == current


def test_failed_run_leaves_a_failed_manifest_and_a_log(tmp_path: Path) -> None:
    ctx = _start_run(tmp_path)
    manifest = ctx.finalize(status="FAILED", failure_reason="simulated failure for testing")

    assert manifest.status == "FAILED"
    assert manifest.failure_reason == "simulated failure for testing"
    assert manifest.sources == []

    assert ctx.run_dir.exists()  # failed runs are kept, never deleted
    manifest_path = ctx.run_dir / "manifest.json"
    assert manifest_path.exists()
    _validate_manifest(manifest_path)

    events = [
        json.loads(line)
        for line in (ctx.run_dir / "run_log.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert events[-1]["status"] == "FAILED"


def test_a_run_partway_through_still_keeps_its_snapshots_on_failure(tmp_path: Path) -> None:
    """A run that wrote one snapshot before failing keeps that snapshot
    and records it in the FAILED manifest -- nothing is rolled back."""
    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    ctx = _start_run(tmp_path)

    hris_mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    hris_result = CsvConnector().pull(
        PullRequest(system="hris", file_path=data_dir / "hris" / "p1.csv", mapping=hris_mapping)
    )
    hris_total = json.loads((data_dir / "hris" / "control_totals.json").read_text())["p1"]
    ctx.add_source(pull_result=hris_result, control_total=hris_total, record_model=Identity)

    manifest = ctx.finalize(status="FAILED", failure_reason="directory pull failed")

    assert manifest.status == "FAILED"
    assert len(manifest.sources) == 1
    assert (ctx.run_dir / "snapshots" / "hris.parquet").exists()


def test_two_fresh_runs_from_identical_inputs_have_identical_source_hashes(tmp_path: Path) -> None:
    """Not full manifest equality (run_id and code_identity.git_head/dirty
    may differ run to run), but the content-derived hashes -- which are
    what an auditor actually re-performs against -- must match exactly."""
    data_dir = tmp_path / "data"
    generate(seed=7, output_dir=data_dir)
    hris_mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    hris_total = json.loads((data_dir / "hris" / "control_totals.json").read_text())["p1"]

    manifests = []
    for _ in range(2):
        ctx = _start_run(tmp_path)
        result = CsvConnector().pull(
            PullRequest(
                system="hris", file_path=data_dir / "hris" / "p1.csv", mapping=hris_mapping
            )
        )
        ctx.add_source(pull_result=result, control_total=hris_total, record_model=Identity)
        manifests.append(ctx.finalize(status="PASSED"))

    first, second = manifests
    assert first.config_sha256 == second.config_sha256
    assert first.mapping_sha256 == second.mapping_sha256
    assert first.reference_data_sha256 == second.reference_data_sha256
    assert first.code_identity.src_sha256 == second.code_identity.src_sha256
    assert [s.snapshot_sha256 for s in first.sources] == [s.snapshot_sha256 for s in second.sources]


def test_manifest_without_flags_has_a_null_flags_field(tmp_path: Path) -> None:
    """A run that never calls add_flags (e.g. T1.6-era extraction-only
    runs) still produces a valid manifest -- flags is optional."""
    ctx = _start_run(tmp_path)
    manifest = ctx.finalize(status="PASSED")
    assert manifest.flags is None
    _validate_manifest(ctx.run_dir / "manifest.json")


def test_add_flags_records_hashes_in_a_schema_valid_manifest(tmp_path: Path) -> None:
    from auditintel.connectors import CsvConnector, PullRequest, load_mapping
    from auditintel.rules import (
        RULE_PACK_NAME,
        RULE_PACK_VERSION,
        evaluate_control,
    )

    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    config = load_control_config(CONFIG_PATH)
    flags = evaluate_control(config, REPO_ROOT, data_dir)
    assert len(flags) == 16

    roles_mapping = load_mapping(REPO_ROOT / "config" / "mappings" / "erp_roles.yaml")
    p0_entitlements = list(
        CsvConnector()
        .pull(
            PullRequest(
                system="erp", file_path=data_dir / "erp" / "p0_roles.csv",
                mapping=roles_mapping,
            )
        )
        .records
    )
    p1_entitlements = list(
        CsvConnector()
        .pull(
            PullRequest(
                system="erp", file_path=data_dir / "erp" / "p1_roles.csv",
                mapping=roles_mapping,
            )
        )
        .records
    )

    ctx = _start_run(tmp_path)
    ctx.add_flags(
        flags=flags,
        rule_pack=RULE_PACK_NAME,
        rule_pack_version=RULE_PACK_VERSION,
        entitlements_p0={"erp": p0_entitlements},
        entitlements_p1={"erp": p1_entitlements},
    )
    manifest = ctx.finalize(status="PASSED")

    assert manifest.flags is not None
    assert manifest.flags.flag_count == 16
    assert manifest.flags.rule_pack == "uar_core"
    assert len(manifest.flags.flags_csv_sha256) == 64
    assert len(manifest.flags.flags_parquet_sha256) == 64
    assert (ctx.run_dir / "flags.csv").exists()
    assert (ctx.run_dir / "flags.parquet").exists()
    _validate_manifest(ctx.run_dir / "manifest.json")


def test_add_review_population_records_hash_in_a_schema_valid_manifest(tmp_path: Path) -> None:
    from auditintel.review import build_review_population_for_control

    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    config = load_control_config(CONFIG_PATH)
    items = build_review_population_for_control(config, REPO_ROOT, data_dir)
    assert len(items) == 296

    ctx = _start_run(tmp_path)
    ctx.add_review_population(items=items)
    manifest = ctx.finalize(status="PASSED")

    assert manifest.review_population is not None
    assert manifest.review_population.item_count == 296
    assert len(manifest.review_population.review_population_csv_sha256) == 64
    assert (ctx.run_dir / "review_population.csv").exists()
    _validate_manifest(ctx.run_dir / "manifest.json")


def test_add_review_ingestion_records_hashes_in_a_schema_valid_manifest(tmp_path: Path) -> None:
    from auditintel.synthetic import generate_decisions

    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    generate_decisions(seed=42, output_dir=data_dir)
    config = load_control_config(CONFIG_PATH)

    from auditintel.review import ingest_decisions_for_control

    items, coverage, exceptions, remediation = ingest_decisions_for_control(
        config, REPO_ROOT, data_dir
    )
    assert len(exceptions) == 9

    ctx = _start_run(tmp_path)
    ctx.add_review_ingestion(coverage=coverage, exceptions=exceptions, remediation=remediation)
    manifest = ctx.finalize(status="PASSED")

    assert manifest.review_ingestion is not None
    assert manifest.review_ingestion.coverage_count == 296
    assert manifest.review_ingestion.exception_count == 9
    assert manifest.review_ingestion.remediation_count == 3
    assert len(manifest.review_ingestion.review_coverage_csv_sha256) == 64
    assert len(manifest.review_ingestion.review_exceptions_csv_sha256) == 64
    assert len(manifest.review_ingestion.remediation_csv_sha256) == 64
    assert (ctx.run_dir / "review_coverage.csv").exists()
    assert (ctx.run_dir / "review_exceptions.csv").exists()
    assert (ctx.run_dir / "remediation.csv").exists()
    _validate_manifest(ctx.run_dir / "manifest.json")
