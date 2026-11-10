"""End-to-end decision ingestion against real synthetic data (PLAN.md
T1.10). Proves the "Done when" criteria: detected review exceptions
exactly equal expected_review_exceptions.json, and coverage reconciles to
the review population.
"""

from __future__ import annotations

import json
from pathlib import Path

from auditintel.model import load_control_config
from auditintel.review import ingest_decisions_for_control

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"


def _run(tmp_path: Path):
    from auditintel.synthetic import generate, generate_decisions

    generate(seed=42, output_dir=tmp_path)
    generate_decisions(seed=42, output_dir=tmp_path)
    config = load_control_config(CONFIG_PATH)
    return ingest_decisions_for_control(config, REPO_ROOT, tmp_path), tmp_path


def _normalize(value):
    return value.lower() if isinstance(value, str) and "@" not in value else value


def _exception_key(exception_type: str, details: dict) -> tuple:
    if exception_type == "rubber_stamp":
        return (exception_type, _normalize(details["reviewer_id"]))
    return (exception_type, details.get("system"), details.get("account_id"))


def test_detected_exceptions_exactly_equal_the_answer_key(tmp_path: Path) -> None:
    (items, coverage, exceptions, remediation), data_dir = _run(tmp_path)
    expected = json.loads((data_dir / "expected_review_exceptions.json").read_text())

    actual_keys = {_exception_key(e.exception_type, e.details) for e in exceptions}
    expected_keys = {_exception_key(e["exception_type"], e) for e in expected}

    assert actual_keys - expected_keys == set(), "extra exceptions not in the answer key"
    assert expected_keys - actual_keys == set(), "expected exceptions that were missed"
    assert len(exceptions) == 9


def test_exception_counts_by_type_match_the_answer_key(tmp_path: Path) -> None:
    (items, coverage, exceptions, remediation), data_dir = _run(tmp_path)
    by_type: dict[str, int] = {}
    for exception in exceptions:
        by_type[exception.exception_type] = by_type.get(exception.exception_type, 0) + 1
    assert by_type == {
        "self_review": 1,
        "late": 2,
        "non_response": 3,
        "rubber_stamp": 1,
        "unremediated_revoke": 1,
        "wrong_reviewer": 1,
    }


def test_coverage_reconciles_to_the_review_population(tmp_path: Path) -> None:
    (items, coverage, exceptions, remediation), _ = _run(tmp_path)
    assert len(coverage) == len(items) == 296
    assert {(row.system, row.account_id) for row in coverage} == {
        (item.system, item.account_id) for item in items
    }
    non_response_count = sum(1 for row in coverage if row.status == "non_response")
    assert non_response_count == 3


def test_remediation_statuses_match_the_plan(tmp_path: Path) -> None:
    (items, coverage, exceptions, remediation), _ = _run(tmp_path)
    by_account = {row.account_id: row.status for row in remediation}
    assert by_account == {
        "DIR-9001": "remediated",
        "ERP-9005": "remediated",
        "DIR-9002": "late",
    }


def test_rubber_stamp_reviewer_and_item_count_match_the_plan(tmp_path: Path) -> None:
    (items, coverage, exceptions, remediation), _ = _run(tmp_path)
    rubber_stamp = next(e for e in exceptions if e.exception_type == "rubber_stamp")
    # 45 identities x both a directory and an ERP account each = 90 decisions.
    assert rubber_stamp.details["item_count"] == 90
    assert rubber_stamp.details["seconds_between_decisions"] < 5
