"""Tests for the four reconciliation hops (PLAN.md T1.7), including the
dropped-row and control-total-mismatch fixtures failing closed, each
naming its specific failing hop.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

import pytest

from auditintel.connectors import CsvConnector, PullRequest, load_mapping
from auditintel.engine import (
    ReconciliationError,
    ensure_reconciled,
    reconcile,
    write_reconciliation_csv,
)
from auditintel.synthetic import generate

REPO_ROOT = Path(__file__).resolve().parents[1]
MAPPINGS_DIR = REPO_ROOT / "config" / "mappings"
FAULTS_DIR = Path(__file__).resolve().parent / "fixtures" / "faults"


def _clean_counts(n: int) -> dict:
    return dict(
        control_total=n, raw_row_count=n, snapshot_row_count=n,
        in_scope_count=n, excluded_count=0, normalized_count=n,
    )


def test_all_hops_pass_for_consistent_counts() -> None:
    result = reconcile(system="hris", **_clean_counts(10))
    assert result.ok
    assert result.first_failing_hop is None


def test_control_total_mismatch_fails_at_the_first_hop() -> None:
    result = reconcile(
        system="erp", control_total=5, raw_row_count=2, snapshot_row_count=2,
        in_scope_count=2, excluded_count=0, normalized_count=2,
    )
    assert not result.ok
    assert result.first_failing_hop.name == "control_total_vs_raw_count"
    with pytest.raises(ReconciliationError, match="control_total_vs_raw_count"):
        ensure_reconciled(result)


def test_dropped_row_fails_at_the_second_hop() -> None:
    """A row present in the raw extract but absent from the snapshot --
    the first hop (control total vs. raw count) can still agree; the
    second hop (raw count vs. snapshot rows) is what catches this."""
    result = reconcile(
        system="hris", control_total=5, raw_row_count=5, snapshot_row_count=4,
        in_scope_count=4, excluded_count=0, normalized_count=4,
    )
    assert not result.ok
    assert result.first_failing_hop.name == "raw_count_vs_snapshot_rows"
    with pytest.raises(ReconciliationError, match="raw_count_vs_snapshot_rows"):
        ensure_reconciled(result)


def test_scoping_miscount_fails_at_the_third_hop() -> None:
    result = reconcile(
        system="directory", control_total=10, raw_row_count=10, snapshot_row_count=10,
        in_scope_count=7, excluded_count=2, normalized_count=7,  # 7+2 != 10
    )
    assert result.first_failing_hop.name == "snapshot_rows_vs_in_scope_plus_excluded"


def test_normalization_miscount_fails_at_the_fourth_hop() -> None:
    result = reconcile(
        system="directory", control_total=10, raw_row_count=10, snapshot_row_count=10,
        in_scope_count=8, excluded_count=2, normalized_count=7,
    )
    assert result.first_failing_hop.name == "in_scope_vs_normalized"


def test_control_total_mismatch_fixture_fails_closed() -> None:
    directory = FAULTS_DIR / "control_total_mismatch"
    mapping = load_mapping(MAPPINGS_DIR / "erp.yaml")
    pull = CsvConnector().pull(
        PullRequest(system="erp", file_path=directory / "p1.csv", mapping=mapping)
    )
    control_total = json.loads((directory / "control_totals.json").read_text())["p1"]

    result = reconcile(
        system="erp", control_total=control_total, raw_row_count=pull.raw_row_count,
        snapshot_row_count=len(pull.records), in_scope_count=len(pull.records),
        excluded_count=0, normalized_count=len(pull.records),
    )
    with pytest.raises(ReconciliationError, match="control_total_vs_raw_count"):
        ensure_reconciled(result)


def test_dropped_row_fixture_fails_closed() -> None:
    """PLAN.md T1.7 done-when: the dropped-row fixture fails closed,
    naming the hop. Simulates a snapshot that silently lost one row
    relative to the raw extract (control total agrees with the raw
    count, since that's independently reported -- only the snapshot
    itself is short)."""
    mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    pull = CsvConnector().pull(
        PullRequest(
            system="hris", file_path=FAULTS_DIR / "dropped_row" / "raw.csv", mapping=mapping
        )
    )
    assert pull.raw_row_count == 5
    simulated_snapshot_count = pull.raw_row_count - 1

    result = reconcile(
        system="hris", control_total=pull.raw_row_count, raw_row_count=pull.raw_row_count,
        snapshot_row_count=simulated_snapshot_count, in_scope_count=simulated_snapshot_count,
        excluded_count=0, normalized_count=simulated_snapshot_count,
    )
    with pytest.raises(ReconciliationError, match="raw_count_vs_snapshot_rows"):
        ensure_reconciled(result)


def test_clean_synthetic_run_reconciles_for_all_three_systems(tmp_path: Path) -> None:
    """PLAN.md T1.7 done-when: a clean run reconciles."""
    from auditintel.engine import apply_scoping_filters
    from auditintel.model import load_control_config

    generate(seed=42, output_dir=tmp_path)
    config = load_control_config(REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml")

    file_by_system = {
        "hris": tmp_path / "hris" / "p1.csv",
        "directory": tmp_path / "directory" / "p1.csv",
        "erp": tmp_path / "erp" / "p1_accounts.csv",
    }
    control_totals_file_by_system = {
        "hris": tmp_path / "hris" / "control_totals.json",
        "directory": tmp_path / "directory" / "control_totals.json",
        "erp": tmp_path / "erp" / "control_totals.json",
    }

    results = []
    for population in config.populations:
        mapping = load_mapping(REPO_ROOT / population.mapping)
        pull = CsvConnector().pull(
            PullRequest(
                system=population.system,
                file_path=file_by_system[population.system],
                mapping=mapping,
            )
        )
        records = list(pull.records)
        totals_path = control_totals_file_by_system[population.system]
        control_total = json.loads(totals_path.read_text())["p1"]
        in_scope, excluded = apply_scoping_filters(
            population.system, records, population.scoping_filters
        )
        results.append(
            reconcile(
                system=population.system,
                control_total=control_total,
                raw_row_count=pull.raw_row_count,
                snapshot_row_count=len(records),
                in_scope_count=len(in_scope),
                excluded_count=len(excluded),
                normalized_count=len(in_scope),
            )
        )

    for result in results:
        ensure_reconciled(result)  # must not raise for any of the three systems

    path = tmp_path / "reconciliation.csv"
    write_reconciliation_csv(path, results)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 4 * 3  # 4 hops x 3 systems
    assert all(row["status"] == "OK" for row in rows)
