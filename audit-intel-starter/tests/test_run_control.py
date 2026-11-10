"""Tests for end-to-end control run orchestration (closes the CLI-wiring
gap flagged since T1.8): a clean run passes with all evidence present,
and a tampered control total fails closed, keeping the run directory and
its partial evidence.
"""

from __future__ import annotations

import json
from pathlib import Path

from auditintel.engine import ReconciliationError
from auditintel.engine.run_control import run_control
from auditintel.synthetic import generate, generate_decisions

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"


def test_clean_run_passes_with_full_evidence(tmp_path: Path) -> None:
    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    generate_decisions(seed=42, output_dir=data_dir)
    runs_dir = tmp_path / "runs"

    manifest = run_control(
        config_path=CONFIG_PATH, repo_root=REPO_ROOT, runs_dir=runs_dir, data_dir=data_dir
    )

    assert manifest.status == "PASSED"
    assert len(manifest.sources) == 3
    assert manifest.flags is not None and manifest.flags.flag_count == 16
    assert manifest.review_population is not None and manifest.review_population.item_count == 296
    assert manifest.review_ingestion is not None and manifest.review_ingestion.exception_count == 9

    run_dir = runs_dir / manifest.run_id
    for name in (
        "exclusions.csv", "match_report.csv", "reconciliation.csv", "flags.csv", "flags.parquet",
        "review_population.csv", "review_coverage.csv", "review_exceptions.csv", "remediation.csv",
        "manifest.json", "run_log.jsonl",
    ):
        assert (run_dir / name).exists(), f"missing {name}"


def test_clean_run_without_decisions_still_passes(tmp_path: Path) -> None:
    """Decision ingestion is optional -- a run can pass on extraction,
    reconciliation and rule evaluation alone."""
    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)  # no generate_decisions() call
    runs_dir = tmp_path / "runs"

    manifest = run_control(
        config_path=CONFIG_PATH, repo_root=REPO_ROOT, runs_dir=runs_dir, data_dir=data_dir
    )

    assert manifest.status == "PASSED"
    assert manifest.review_ingestion is None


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
