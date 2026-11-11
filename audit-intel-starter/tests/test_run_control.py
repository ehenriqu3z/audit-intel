"""Tests for end-to-end control run orchestration.

Covers the prepare/ingest split and decision binding (PLAN.md T1.14.1,
finding H-01), config-driven extraction with no system names in engine
code (T1.14.2, H-02), retention of the control-total source (T1.14.4,
M-02), and fail-closed retention of a failed run.
"""

from __future__ import annotations

import ast
import csv
import json
import re
import shutil
from pathlib import Path

import yaml

from auditintel.engine import ReconciliationError
from auditintel.engine.run_control import run_control
from auditintel.evidence.verify import verify_run
from auditintel.synthetic import generate, generate_decisions
from tests.conftest import CONFIG_PATH, REPO_ROOT, prepare_and_ingest

SYSTEM_NAMES = ("hris", "directory", "erp")


def test_prepare_then_ingest_produces_full_bound_evidence(tmp_path: Path) -> None:
    reviewed = prepare_and_ingest(tmp_path)
    prepared = json.loads((reviewed.prepare_run / "manifest.json").read_text(encoding="utf-8"))
    ingested = json.loads((reviewed.ingest_run / "manifest.json").read_text(encoding="utf-8"))

    assert prepared["review_ingestion"] is None
    assert prepared["review_population"]["item_count"] == 296
    assert prepared["review_population"]["packet_count"] >= 2
    assert ingested["flags"]["flag_count"] == 16
    assert ingested["review_ingestion"]["exception_count"] == 9
    # The ingest run rebuilt exactly the population the packets came from.
    population_sha = prepared["review_population"]["review_population_csv_sha256"]
    assert ingested["review_population"]["review_population_csv_sha256"] == population_sha
    assert ingested["review_ingestion"]["decisions_bound_to"] == population_sha

    for name in (
        "exclusions.csv", "match_report.csv", "reconciliation.csv", "flags.csv", "flags.parquet",
        "review_population.csv", "review_coverage.csv", "review_exceptions.csv", "remediation.csv",
        "inputs/decisions.csv", "inputs/control_totals/hris/control_totals.json",
        "manifest.json", "run_log.jsonl",
    ):
        assert (reviewed.ingest_run / name).exists(), f"missing {name}"
    packets = sorted((reviewed.prepare_run / "review_packets").glob("*.csv"))
    assert sum(len(list(csv.DictReader(p.open(encoding="utf-8")))) for p in packets) == 296
    assert verify_run(reviewed.prepare_run).passed
    assert verify_run(reviewed.ingest_run).passed


def test_run_never_picks_up_a_decision_file_implicitly(tmp_path: Path) -> None:
    """Finding H-01: before T1.14.1 any `decisions_p1.csv` sitting in the
    data directory was ingested. Now only an explicit, bound file is."""
    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    generate_decisions(seed=42, output_dir=data_dir)  # present, but not passed
    manifest = run_control(
        config_path=CONFIG_PATH, repo_root=REPO_ROOT, runs_dir=tmp_path / "runs",
        data_dir=data_dir,
    )
    assert manifest.status == "PASSED"
    assert manifest.review_ingestion is None
    assert not (tmp_path / "runs" / manifest.run_id / "inputs" / "decisions.csv").exists()


def test_control_total_source_is_retained_and_tamper_evident(tmp_path: Path) -> None:
    """Finding M-02."""
    reviewed = prepare_and_ingest(tmp_path)
    copy = tmp_path / "copy"
    shutil.copytree(reviewed.prepare_run, copy)
    path = copy / "inputs" / "control_totals" / "erp" / "control_totals.json"
    totals = json.loads(path.read_text(encoding="utf-8"))
    totals["p1"] += 1
    path.write_text(json.dumps(totals), encoding="utf-8")
    failures = verify_run(copy).failures
    copied = "inputs/control_totals/erp/control_totals.json"
    assert any(f"hash mismatch: {copied}" in f for f in failures)
    assert any(f"does not match {copied}" in f for f in failures)


def _engine_string_literals() -> list[tuple[str, int, str]]:
    found = []
    for package in ("engine", "rules", "review"):
        for path in sorted((REPO_ROOT / "src" / "auditintel" / package).glob("*.py")):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Constant) and isinstance(node.value, str):
                    found.append((f"{package}/{path.name}", node.lineno, node.value))
    return found


def test_no_system_names_in_engine_code() -> None:
    """Finding H-02 / CLAUDE.md rule 8: engine, rules and review code never
    names a source system. Docstrings may mention one as an example; a
    string literal that *is* a system name, or a path built from one, may
    not appear."""
    offenders = []
    for location, line, value in _engine_string_literals():
        if "\n" in value or len(value) > 60:
            continue  # docstrings and messages
        if any(re.search(rf"(^|[/_.\b]){name}($|[/_.])", value) for name in SYSTEM_NAMES):
            offenders.append(f"{location}:{line}: {value!r}")
    assert not offenders, offenders


def test_a_renamed_system_runs_with_config_changes_only(tmp_path: Path) -> None:
    """Finding H-02's acceptance test: rename `directory` to
    `corp_directory` in the data layout, mapping, reference data and
    control config, with no code change, and get the same results."""
    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    (data_dir / "directory").rename(data_dir / "corp_directory")

    mapping = yaml.safe_load((REPO_ROOT / "config/mappings/directory.yaml").read_text("utf-8"))
    mapping["system"] = "corp_directory"
    mapping_path = tmp_path / "corp_directory.yaml"
    mapping_path.write_text(yaml.safe_dump(mapping), encoding="utf-8")

    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    for name, rel_path in list(config["reference_data"].items()):
        source = REPO_ROOT / rel_path
        text = source.read_text(encoding="utf-8")
        target = tmp_path / "reference" / source.name
        target.parent.mkdir(exist_ok=True)
        target.write_text(re.sub(r"(?m)^directory,", "corp_directory,", text), encoding="utf-8")
        meta = source.with_name(source.stem + ".meta.yaml")
        shutil.copyfile(meta, target.with_name(meta.name))
        config["reference_data"][name] = target.as_posix()
    for population in config["populations"]:
        if population["system"] == "directory":
            population["system"] = "corp_directory"
            population["mapping"] = mapping_path.as_posix()
            for key in ("current_path", "prior_path", "follow_up_path", "control_total_path"):
                population[key] = population[key].replace("directory/", "corp_directory/", 1)
    config_path = tmp_path / "renamed.yaml"
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")

    manifest = run_control(
        config_path=config_path, repo_root=REPO_ROOT, runs_dir=tmp_path / "runs",
        data_dir=data_dir,
    )
    assert manifest.status == "PASSED"
    assert {s.system for s in manifest.sources} == {"hris", "corp_directory", "erp"}
    assert manifest.flags.flag_count == 16
    assert manifest.review_population.item_count == 296
    run_dir = tmp_path / "runs" / manifest.run_id
    systems = {r["system"] for r in csv.DictReader((run_dir / "flags.csv").open(encoding="utf-8"))}
    assert "corp_directory" in systems and "directory" not in systems
    assert verify_run(run_dir).passed, verify_run(run_dir).report()


def test_tampered_control_total_fails_closed_and_keeps_the_run(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    totals_path = data_dir / "hris" / "control_totals.json"
    totals = json.loads(totals_path.read_text(encoding="utf-8"))
    totals["p1"] += 5
    totals_path.write_text(json.dumps(totals), encoding="utf-8")

    runs_dir = tmp_path / "runs"
    try:
        run_control(
            config_path=CONFIG_PATH, repo_root=REPO_ROOT, runs_dir=runs_dir, data_dir=data_dir
        )
        raise AssertionError("expected run_control to raise ReconciliationError")
    except ReconciliationError:
        pass

    run_id = next(runs_dir.iterdir()).name
    run_dir = runs_dir / run_id
    assert run_dir.exists()  # failed runs are kept

    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "FAILED"
    assert "control_total_vs_raw_count" in manifest["failure_reason"]
    assert (run_dir / "snapshots" / "hris.parquet").exists()  # the hris snapshot was still written
