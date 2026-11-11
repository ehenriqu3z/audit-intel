"""End-to-end fault injection (attribute A16, PLAN.md T1.12).

The unit tests in `test_connectors.py`, `test_matching.py`,
`test_reconcile.py`, `test_config_schema.py` and `test_decisions.py` prove
each guard in isolation. This file proves the *whole run* honors them:
each fault is injected into otherwise-clean synthetic inputs, and the run
must fail closed -- raise, keep its directory, write a `FAILED` manifest
naming the cause -- and `auditintel verify` must refuse to pass it.

A dropped row (snapshot rows < raw rows) cannot be injected through input
files at all, because the connector reads every row it is given; that hop
is proven by `test_reconcile.py::test_dropped_row_fixture_fails_closed`.
"""

from __future__ import annotations

import csv
import json
import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from auditintel.engine.run_control import run_control
from auditintel.evidence.verify import verify_run
from tests.conftest import CONFIG_PATH, REPO_ROOT, prepare_and_ingest

DECISIONS = "decisions_p1.csv"


@pytest.fixture(scope="module")
def clean_data(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Synthetic data whose decision file is correctly bound to the
    prepared review population (PLAN.md T1.14.1)."""
    return prepare_and_ingest(tmp_path_factory.mktemp("fault_clean")).data_dir


def _rewrite_csv(path: Path, edit: Callable[[list[dict[str, str]]], list[dict[str, str]]]) -> None:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        fields = list(reader.fieldnames or [])
        rows = list(reader)
    rows = edit(rows)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _set_first(column: str, value: str) -> Callable[[list[dict[str, str]]], list[dict[str, str]]]:
    def edit(rows: list[dict[str, str]]) -> list[dict[str, str]]:
        rows[0][column] = value
        return rows

    return edit


def _bump_control_total(data: Path, by: int) -> None:
    path = data / "hris" / "control_totals.json"
    totals = json.loads(path.read_text(encoding="utf-8"))
    totals["p1"] += by
    path.write_text(json.dumps(totals), encoding="utf-8")


def _unmapped_status(data: Path, _: Path) -> Path:
    _rewrite_csv(data / "hris" / "p1.csv", _set_first("emp_status", "Retired"))
    return CONFIG_PATH


def _malformed_date(data: Path, _: Path) -> Path:
    _rewrite_csv(data / "hris" / "p1.csv", _set_first("hire_dt", "03/01/2016"))
    return CONFIG_PATH


def _ambiguous_identity(data: Path, _: Path) -> Path:
    _rewrite_csv(data / "hris" / "p1.csv", lambda rows: rows + [dict(rows[1])])
    _bump_control_total(data, 1)  # keep the control total honest: isolate the duplicate
    return CONFIG_PATH


def _control_total_mismatch(data: Path, _: Path) -> Path:
    _bump_control_total(data, 1)
    return CONFIG_PATH


def _stale_reference_data(_: Path, tmp: Path) -> Path:
    text = CONFIG_PATH.read_text(encoding="utf-8")
    for old, new in (
        ('as_of_date: "2026-03-31"', 'as_of_date: "2027-01-15"'),
        ('review_window_start: "2026-04-01"', 'review_window_start: "2027-01-16"'),
        ('review_window_end: "2026-04-14"', 'review_window_end: "2027-01-29"'),
    ):
        assert old in text
        text = text.replace(old, new)
    config = tmp / "uar_quarterly_stale.yaml"
    config.write_text(text, encoding="utf-8")
    return config


def _blank_reviewer_identity(data: Path, _: Path) -> Path:
    _rewrite_csv(data / DECISIONS, _set_first("deciding_reviewer_id", ""))
    return CONFIG_PATH


def _unbound_decisions(data: Path, _: Path) -> Path:
    """Finding H-01: a decision file that cites no review population."""
    _rewrite_csv(data / DECISIONS, _set_first("review_population_sha256", ""))
    return CONFIG_PATH


def _decisions_for_another_population(data: Path, _: Path) -> Path:
    """Finding H-01: decisions made against a different population. The
    sources changed after the packets went out, so the population this run
    rebuilds no longer matches the
    hash the decisions cite. Here E1001's manager changes, so DIR-1001
    is now assigned to a different reviewer than the packets showed."""
    def reassign(rows: list[dict[str, str]]) -> list[dict[str, str]]:
        assert rows[1]["emp_id"] == "E1001"
        rows[1]["mgr_emp_id"] = "E1999"
        return rows

    _rewrite_csv(data / "hris" / "p1.csv", reassign)
    return CONFIG_PATH


def _missing_approval_sidecar(_: Path, tmp: Path) -> Path:
    """Finding M-01: a failure while copying inputs, before any population
    is read, must still leave a FAILED manifest."""
    text = CONFIG_PATH.read_text(encoding="utf-8")
    old = "config/reference/service_account_register.csv"
    assert old in text
    config = tmp / "uar_quarterly_no_sidecar.yaml"
    config.write_text(
        text.replace(old, "tests/fixtures/reference_data/no_metadata_register.csv"),
        encoding="utf-8",
    )
    return config


FAULTS = {
    "unmapped_status": (_unmapped_status, "Retired"),
    "malformed_date": (_malformed_date, "03/01/2016"),
    "ambiguous_identity": (_ambiguous_identity, "duplicate"),
    "control_total_mismatch": (_control_total_mismatch, "control_total_vs_raw_count"),
    "stale_reference_data": (_stale_reference_data, "stale"),
    "blank_reviewer_identity": (_blank_reviewer_identity, "deciding_reviewer_id"),
    "unbound_decisions": (_unbound_decisions, "cites review population '(blank)'"),
    "decisions_for_another_population": (
        _decisions_for_another_population, "but this run's review population is",
    ),
    "missing_approval_sidecar": (_missing_approval_sidecar, "copying run inputs failed"),
}
DECISION_FAULTS = {
    "blank_reviewer_identity", "unbound_decisions", "decisions_for_another_population",
}


@pytest.mark.parametrize("fault", sorted(FAULTS))
def test_each_fault_fails_closed(fault: str, clean_data: Path, tmp_path: Path) -> None:
    inject, expected_reason = FAULTS[fault]
    data = tmp_path / "data"
    shutil.copytree(clean_data, data)
    config_path = inject(data, tmp_path)
    runs_dir = tmp_path / "runs"

    with pytest.raises(Exception) as excinfo:  # noqa: PT011 - each fault has its own error type
        run_control(
            config_path=config_path, repo_root=REPO_ROOT, runs_dir=runs_dir, data_dir=data,
            decisions_path=data / DECISIONS if fault in DECISION_FAULTS else None,
        )

    (run_dir,) = runs_dir.iterdir()  # the failed run is kept, never deleted
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "FAILED"
    assert expected_reason.lower() in manifest["failure_reason"].lower(), (
        f"{fault}: failure_reason {manifest['failure_reason']!r} ({excinfo.type.__name__})"
    )
    log = (run_dir / "run_log.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(log[-1])["status"] == "FAILED"

    result = verify_run(run_dir)
    assert not result.passed
    assert any(f.startswith("run status is FAILED") for f in result.failures)


def test_clean_data_still_passes(clean_data: Path, tmp_path: Path) -> None:
    """Control for the test above: the untouched inputs pass, so each
    failure is caused by its injected fault and nothing else."""
    manifest = run_control(
        config_path=CONFIG_PATH, repo_root=REPO_ROOT, runs_dir=tmp_path / "runs",
        data_dir=clean_data, decisions_path=clean_data / DECISIONS,
    )
    assert manifest.status == "PASSED"
    assert manifest.review_ingestion is not None
