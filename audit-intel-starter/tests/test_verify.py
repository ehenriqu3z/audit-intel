"""Tests for `auditintel verify` (PLAN.md T1.11, attributes A05, A13, A14).

Every tamper test works on a *copy* of a clean run directory, never the
original: CLAUDE.md rule 5 makes evidence immutable, and the copy is
exactly what an attacker (or an accident) would be editing anyway.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from auditintel.cli import app
from auditintel.engine import ReconciliationError
from auditintel.engine.run_control import run_control
from auditintel.evidence.verify import verify_run
from tests.conftest import ReviewedRun, prepare_and_ingest

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"

runner = CliRunner()


@pytest.fixture(scope="module")
def reviewed(tmp_path_factory: pytest.TempPathFactory) -> ReviewedRun:
    return prepare_and_ingest(tmp_path_factory.mktemp("verify"))


@pytest.fixture(scope="module")
def data_dir(reviewed: ReviewedRun) -> Path:
    return reviewed.data_dir


@pytest.fixture(scope="module")
def clean_run(reviewed: ReviewedRun) -> Path:
    """The ingest run: the one that carries the full reviewed evidence."""
    return reviewed.ingest_run


@pytest.fixture
def run_copy(clean_run: Path, tmp_path: Path) -> Path:
    copy = tmp_path / clean_run.name
    shutil.copytree(clean_run, copy)
    return copy


def _flip_one_byte(path: Path, offset: int = 0) -> None:
    data = bytearray(path.read_bytes())
    data[offset] ^= 0x01
    path.write_bytes(bytes(data))


def test_clean_run_passes(clean_run: Path) -> None:
    """Attribute A05: re-performance matches on the clean run, and every
    other check passes alongside it."""
    result = verify_run(clean_run)
    assert result.passed, result.report()
    assert result.report().splitlines()[0].endswith("PASS")
    checks = " | ".join(result.checks_run)
    for expected in (
        "manifest schema", "hashes", "reconciliation", "reference data", "16 flags",
        "296 coverage rows", "9 review exceptions",
    ):
        assert expected in checks


@pytest.mark.parametrize(
    "rel_path",
    [
        "flags.csv",
        "flags.parquet",
        "snapshots/hris.parquet",
        "review_coverage.csv",
        "inputs/decisions.csv",
        "inputs/control_totals/hris/control_totals.json",
        "review_packets/e1000.csv",
        "inputs/reference/service_account_register.csv",
    ],
)
def test_tamper_detected(run_copy: Path, rel_path: str) -> None:
    """Attribute A13: a one-byte change to any evidence file is a FAIL
    that names the file."""
    _flip_one_byte(run_copy / rel_path, offset=len((run_copy / rel_path).read_bytes()) // 2)
    result = verify_run(run_copy)
    assert not result.passed
    assert any(f"hash mismatch: {rel_path}" in f for f in result.failures), result.report()


def test_corrupted_snapshot_is_reported_not_raised(run_copy: Path) -> None:
    """A snapshot DuckDB cannot even read must still produce a full FAIL
    report (hash mismatch *and* re-performance could not run), not a crash
    that hides every other finding. Regression for a bug found in T1.11."""
    path = run_copy / "snapshots" / "hris.parquet"
    _flip_one_byte(path, offset=len(path.read_bytes()) // 2)
    result = verify_run(run_copy)
    assert not result.passed
    assert "hash mismatch: snapshots/hris.parquet" in " ".join(result.failures)
    assert any(f.startswith("re-performance could not be completed") for f in result.failures)


def test_added_file_is_detected(run_copy: Path) -> None:
    (run_copy / "extra_flags.csv").write_text("rule_id\n", encoding="utf-8")
    result = verify_run(run_copy)
    assert not result.passed
    assert "unrecorded file in run directory: extra_flags.csv" in result.failures


def test_deleted_file_is_detected(run_copy: Path) -> None:
    (run_copy / "exclusions.csv").unlink()
    result = verify_run(run_copy)
    assert not result.passed
    assert "artifact missing: exclusions.csv" in result.failures


def test_manifest_schema_violation_fails(run_copy: Path) -> None:
    manifest = json.loads((run_copy / "manifest.json").read_text(encoding="utf-8"))
    del manifest["config_sha256"]
    (run_copy / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    result = verify_run(run_copy)
    assert not result.passed
    assert any("schema violation" in f and "config_sha256" in f for f in result.failures)


def test_rewritten_manifest_hash_still_fails_on_named_hash(run_copy: Path) -> None:
    """Editing a file *and* its `artifacts` entry is caught by the
    manifest's independently-recorded hash for the same file."""
    path = run_copy / "flags.csv"
    _flip_one_byte(path, offset=len(path.read_bytes()) // 2)
    manifest = json.loads((run_copy / "manifest.json").read_text(encoding="utf-8"))
    manifest["artifacts"]["flags.csv"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (run_copy / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    result = verify_run(run_copy)
    assert not result.passed
    assert any("flags.flags_csv_sha256" in f for f in result.failures), result.report()


def test_altered_threshold_in_test_copy_causes_reperformance_mismatch(run_copy: Path) -> None:
    """PLAN.md T1.11 "Done when": a deliberately altered rule threshold in a
    test copy of the run causes a re-performance mismatch. Editing the
    copied config is also a hash failure; both must be reported."""
    config = run_copy / "inputs" / "control_config.yaml"
    text = config.read_text(encoding="utf-8")
    assert "dormant_days: 90" in text
    config.write_text(text.replace("dormant_days: 90", "dormant_days: 89"), encoding="utf-8")
    result = verify_run(run_copy)
    assert not result.passed
    assert any("hash mismatch: inputs/control_config.yaml" in f for f in result.failures)
    assert any(
        f.startswith("re-performance mismatch (flags)") and "ERP-9022" in f
        for f in result.failures
    ), result.report()


def test_altered_threshold_override_alone_causes_reperformance_mismatch(clean_run: Path) -> None:
    """The same change with the evidence untouched: only re-performance
    disagrees, proving that check stands on its own, not on the hashes."""
    result = verify_run(clean_run, reperform_overrides={"dormant_days": 91})
    assert not result.passed
    assert all(f.startswith("re-performance mismatch") for f in result.failures)
    assert any("ERP-9020" in f for f in result.failures)


def test_reference_data_not_effective_on_as_of_date_fails(run_copy: Path) -> None:
    meta = run_copy / "inputs" / "reference" / "privileged_entitlement_catalog.meta.yaml"
    lines = meta.read_text(encoding="utf-8").splitlines()
    lines = [
        "effective_through: 2000-01-01" if line.startswith("effective_through") else line
        for line in lines
    ]
    meta.write_text("\n".join(lines) + "\n", encoding="utf-8")
    result = verify_run(run_copy)
    assert not result.passed
    assert any(
        "privileged_catalog: approval not effective on as_of_date" in f for f in result.failures
    ), result.report()


def test_failed_run_does_not_verify(tmp_path: Path, data_dir: Path) -> None:
    """A FAILED run is evidence of a failure, not of a control that operated."""
    bad_data = tmp_path / "data"
    shutil.copytree(data_dir, bad_data)
    totals_path = bad_data / "hris" / "control_totals.json"
    totals = json.loads(totals_path.read_text(encoding="utf-8"))
    totals["p1"] += 1
    totals_path.write_text(json.dumps(totals), encoding="utf-8")
    runs_dir = tmp_path / "runs"
    with pytest.raises(ReconciliationError):
        run_control(
            config_path=CONFIG_PATH, repo_root=REPO_ROOT, runs_dir=runs_dir, data_dir=bad_data
        )
    (run_dir,) = runs_dir.iterdir()
    result = verify_run(run_dir)
    assert not result.passed
    assert any(f.startswith("run status is FAILED") for f in result.failures)


def test_two_fresh_runs_have_identical_content_hashes(clean_run: Path, tmp_path: Path) -> None:
    """Attribute A14: identical inputs produce identical evidence, file by
    file, across every hashed artifact."""
    second_run = prepare_and_ingest(tmp_path).ingest_run
    second = json.loads((second_run / "manifest.json").read_text(encoding="utf-8"))
    first = json.loads((clean_run / "manifest.json").read_text(encoding="utf-8"))
    assert second["run_id"] != first["run_id"]
    assert second["artifacts"] == first["artifacts"]
    assert len(second["artifacts"]) > 30


def test_cli_verify_prints_pass_and_exits_zero(clean_run: Path) -> None:
    result = runner.invoke(app, ["verify", str(clean_run)])
    assert result.exit_code == 0, result.output
    assert f"Verify {clean_run.name}: PASS" in result.output


def test_cli_verify_prints_fail_and_exits_nonzero(run_copy: Path) -> None:
    _flip_one_byte(run_copy / "flags.csv", offset=5)
    result = runner.invoke(app, ["verify", str(run_copy)])
    assert result.exit_code == 1
    assert "FAIL" in result.output and "hash mismatch: flags.csv" in result.output


def test_cli_verify_missing_run_directory_fails(tmp_path: Path) -> None:
    result = runner.invoke(app, ["verify", str(tmp_path / "no_such_run")])
    assert result.exit_code == 1
    assert "run directory not found" in result.output
