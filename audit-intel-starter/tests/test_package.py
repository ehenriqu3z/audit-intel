"""Tests for `auditintel package` (PLAN.md T1.12)."""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

import pytest
from typer.testing import CliRunner

from auditintel.cli import app
from auditintel.evidence.package import (
    ARTIFACT_ATTRIBUTES,
    PackageError,
    attributes_for,
    build_package,
)
from auditintel.evidence.verify import verify_run
from tests.conftest import prepare_and_ingest

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"
ATTRIBUTE_MATRIX = REPO_ROOT / "docs" / "audit" / "attribute-matrix.md"

runner = CliRunner()


@pytest.fixture(scope="module")
def clean_run(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return prepare_and_ingest(tmp_path_factory.mktemp("package")).ingest_run


def _defined_attributes() -> set[str]:
    return set(re.findall(r"^\| (A\d+) \|", ATTRIBUTE_MATRIX.read_text("utf-8"), re.MULTILINE))


def test_package_contains_index_memo_and_report_copies(clean_run: Path, tmp_path: Path) -> None:
    result = build_package(clean_run, tmp_path / "packages")
    package_dir = result.package_dir
    assert package_dir == tmp_path / "packages" / clean_run.name / "evidence"
    for name in (
        "EVIDENCE_INDEX.md", "completeness_accuracy_memo.md", "verify_report.txt",
        "PACKAGE_HASHES.json",
    ):
        assert (package_dir / name).is_file(), name
    manifest = json.loads((clean_run / "manifest.json").read_text(encoding="utf-8"))
    top_level_csvs = [p for p in manifest["artifacts"] if p.endswith(".csv") and "/" not in p]
    assert len(top_level_csvs) == 8
    for rel_path in top_level_csvs:
        copy = package_dir / "reports" / rel_path
        assert hashlib.sha256(copy.read_bytes()).hexdigest() == manifest["artifacts"][rel_path]


def test_evidence_index_lists_every_artifact_with_its_hash(clean_run: Path, tmp_path: Path) -> None:
    index = (build_package(clean_run, tmp_path).package_dir / "EVIDENCE_INDEX.md").read_text(
        encoding="utf-8"
    )
    manifest = json.loads((clean_run / "manifest.json").read_text(encoding="utf-8"))
    for rel_path, digest in manifest["artifacts"].items():
        assert f"| `{rel_path}` | `{digest}` |" in index, rel_path
    manifest_hash = hashlib.sha256((clean_run / "manifest.json").read_bytes()).hexdigest()
    assert f"| `manifest.json` | `{manifest_hash}` |" in index
    assert "Not mapped to an attribute." not in index


def test_every_mapped_attribute_is_defined_in_the_matrix() -> None:
    defined = _defined_attributes()
    for pattern, attributes, how in ARTIFACT_ATTRIBUTES:
        assert attributes and how, pattern
        assert set(attributes) <= defined, (pattern, set(attributes) - defined)


def test_every_run_artifact_maps_to_an_attribute(clean_run: Path) -> None:
    manifest = json.loads((clean_run / "manifest.json").read_text(encoding="utf-8"))
    for rel_path in [*manifest["artifacts"], "manifest.json", "run_log.jsonl"]:
        assert attributes_for(rel_path) is not None, rel_path


def test_memo_states_control_totals_exclusions_and_reconciliation(
    clean_run: Path, tmp_path: Path
) -> None:
    memo = (
        build_package(clean_run, tmp_path).package_dir / "completeness_accuracy_memo.md"
    ).read_text(encoding="utf-8")
    manifest = json.loads((clean_run / "manifest.json").read_text(encoding="utf-8"))
    assert "All 12 reconciliation hops across 3 populations agree" in memo
    for source in manifest["sources"]:
        assert f"### {source['system']}" in memo
        assert f"Independent control total: {source['control_total']}" in memo
        assert source["source_sha256"] in memo
    assert "Scoping filters (extraction parameters):" in memo
    assert "Records excluded by scoping filters:" in memo
    assert "department_entitlement_map | 1.0.0 | HR Director | 2026-01-15 | 2026-12-31" in memo
    assert "Independent verification at packaging: **PASS**" in memo


def test_packaging_is_deterministic(clean_run: Path, tmp_path: Path) -> None:
    first = build_package(clean_run, tmp_path / "a")
    second = build_package(clean_run, tmp_path / "b")
    assert first.files == second.files
    assert (first.package_dir / "PACKAGE_HASHES.json").read_bytes() == (
        second.package_dir / "PACKAGE_HASHES.json"
    ).read_bytes()


def test_packaging_never_writes_into_the_run_directory(clean_run: Path, tmp_path: Path) -> None:
    before = sorted(p.as_posix() for p in clean_run.rglob("*"))
    build_package(clean_run, tmp_path)
    assert sorted(p.as_posix() for p in clean_run.rglob("*")) == before
    assert verify_run(clean_run).passed


def test_refuses_to_package_a_run_that_fails_verify(clean_run: Path, tmp_path: Path) -> None:
    copy = tmp_path / clean_run.name
    shutil.copytree(clean_run, copy)
    (copy / "flags.csv").write_bytes((copy / "flags.csv").read_bytes() + b"\n")
    with pytest.raises(PackageError, match="hash mismatch: flags.csv"):
        build_package(copy, tmp_path / "packages")
    assert not (tmp_path / "packages").exists()


def test_refuses_to_overwrite_an_existing_package(clean_run: Path, tmp_path: Path) -> None:
    build_package(clean_run, tmp_path)
    with pytest.raises(PackageError, match="refusing to overwrite"):
        build_package(clean_run, tmp_path)


def test_cli_package(clean_run: Path, tmp_path: Path) -> None:
    result = runner.invoke(app, ["package", str(clean_run), "--out", str(tmp_path)])
    assert result.exit_code == 0, result.output
    assert "Package written" in result.output
    failed = runner.invoke(app, ["package", str(tmp_path / "nope"), "--out", str(tmp_path)])
    assert failed.exit_code == 1
