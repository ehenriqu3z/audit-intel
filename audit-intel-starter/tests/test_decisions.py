"""Tests for decision ingestion schema validation (PLAN.md T1.10)."""

from __future__ import annotations

from pathlib import Path

import pytest

from auditintel.review import DecisionSchemaError, load_decisions, normalize_reviewer_id

STANDARD_LABELS = {"retain": "keep", "revoke": "remove", "modify": "change"}
"""The standard config's decision labels (config/controls/uar_quarterly.yaml)."""


def _write(path: Path, content: str) -> Path:
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_a_well_formed_decision_file(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "decisions.csv",
        "system,account_id,assigned_reviewer_id,deciding_reviewer_id,reviewer_email,decision,"
        "decision_timestamp,comment\n"
        "directory,DIR-1,E1000,E1000,e1000@example.com,retain,2026-04-02T09:00:00,\n",
    )
    decisions = load_decisions(path, STANDARD_LABELS)
    assert len(decisions) == 1
    assert decisions[0].decision == "retain"
    assert decisions[0].deciding_reviewer_id == "e1000"  # normalized to lower case


def test_rejects_an_unrecognized_decision_value(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "decisions.csv",
        "system,account_id,assigned_reviewer_id,deciding_reviewer_id,reviewer_email,decision,"
        "decision_timestamp,comment\n"
        "directory,DIR-1,E1000,E1000,e1000@example.com,approve,2026-04-02T09:00:00,\n",
    )
    with pytest.raises(Exception, match="unrecognized decision"):
        load_decisions(path, STANDARD_LABELS)


def test_rejects_a_malformed_timestamp(tmp_path: Path) -> None:
    path = _write(
        tmp_path / "decisions.csv",
        "system,account_id,assigned_reviewer_id,deciding_reviewer_id,reviewer_email,decision,"
        "decision_timestamp,comment\n"
        "directory,DIR-1,E1000,E1000,e1000@example.com,retain,not-a-timestamp,\n",
    )
    with pytest.raises(Exception, match="malformed decision_timestamp"):
        load_decisions(path, STANDARD_LABELS)


def test_decision_schema_error_is_a_value_error() -> None:
    assert issubclass(DecisionSchemaError, ValueError)


def test_normalize_reviewer_id_lowercases_identity_ids_but_not_emails() -> None:
    assert normalize_reviewer_id(" E1000 ") == "e1000"
    assert normalize_reviewer_id("app-owner-erp@example.com") == "app-owner-erp@example.com"


@pytest.mark.parametrize(
    "row",
    [
        "directory,DIR-1,E1000,,e1000@example.com,retain,2026-04-02T09:00:00,",
        "directory,DIR-1,E1000,  ,e1000@example.com,retain,2026-04-02T09:00:00,",
        "directory,,E1000,E1000,e1000@example.com,retain,2026-04-02T09:00:00,",
        "directory,DIR-1,E1000,E1000,e1000@example.com,retain,,",
    ],
)
def test_decision_schema_complete(tmp_path: Path, row: str) -> None:
    """Attribute A09: a decision with no reviewer identity, item or
    timestamp is not evidence of review and fails closed."""
    path = _write(
        tmp_path / "decisions.csv",
        "system,account_id,assigned_reviewer_id,deciding_reviewer_id,reviewer_email,decision,"
        "decision_timestamp,comment\n" + row + "\n",
    )
    with pytest.raises(DecisionSchemaError, match="blank or missing"):
        load_decisions(path, STANDARD_LABELS)
