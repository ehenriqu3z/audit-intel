"""Tests for ControlConfig and reference-data governance (PLAN.md T1.3).

Referenced from docs/audit/attribute-matrix.md as the test for A12
(reference data carries approval metadata and is rejected once stale).
"""

from __future__ import annotations

import copy
from datetime import date
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from auditintel.model import (
    ControlConfig,
    ensure_reference_data_effective,
    load_control_config,
    load_reference_data_metadata,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"
REFERENCE_FIXTURES = Path(__file__).resolve().parent / "fixtures" / "reference_data"


def _sample_config_dict() -> dict:
    return yaml.safe_load(SAMPLE_CONFIG_PATH.read_text(encoding="utf-8"))


def test_sample_config_file_is_accepted() -> None:
    """The committed sample config loads and validates as-is."""
    config = load_control_config(SAMPLE_CONFIG_PATH)
    assert config.control_id == "UAR-Q"
    assert config.rule_pack == "uar_core"
    assert len(config.populations) == 3


def test_sample_config_dict_is_accepted() -> None:
    """Sanity check that the dict-mutation tests below start from a config
    that is valid before any field is removed or corrupted."""
    ControlConfig.model_validate(_sample_config_dict())


def test_missing_field_is_rejected() -> None:
    data = _sample_config_dict()
    del data["as_of_date"]
    with pytest.raises(ValidationError):
        ControlConfig.model_validate(data)


def test_unknown_rule_pack_is_rejected() -> None:
    data = _sample_config_dict()
    data["rule_pack"] = "totally_made_up_pack"
    with pytest.raises(ValidationError):
        ControlConfig.model_validate(data)


def test_filter_without_rationale_is_rejected() -> None:
    data = copy.deepcopy(_sample_config_dict())
    data["populations"][0]["scoping_filters"][0]["rationale"] = "   "
    with pytest.raises(ValidationError):
        ControlConfig.model_validate(data)


def test_review_window_ending_before_as_of_date_is_rejected() -> None:
    data = _sample_config_dict()
    data["as_of_date"] = "2026-03-31"
    data["review_window_start"] = "2026-01-01"
    data["review_window_end"] = "2026-01-15"  # before as_of_date
    with pytest.raises(ValidationError):
        ControlConfig.model_validate(data)


def test_reference_data_with_full_approval_metadata_is_accepted() -> None:
    config = load_control_config(SAMPLE_CONFIG_PATH)
    # Since T2.2 `reference_data` is a name-to-path map checked against the
    # rule pack's declared keys; the four Phase 1 files are all still here.
    assert sorted(config.reference_data) == [
        "application_owner_map",
        "department_entitlement_map",
        "privileged_catalog",
        "service_account_register",
    ]
    for ref_path in config.reference_data.values():
        metadata = load_reference_data_metadata(REPO_ROOT / ref_path)
        ensure_reference_data_effective(metadata, as_of_date=config.as_of_date)


def test_reference_data_missing_approval_metadata_is_rejected() -> None:
    with pytest.raises(FileNotFoundError):
        load_reference_data_metadata(REFERENCE_FIXTURES / "no_metadata_register.csv")


def test_reference_data_past_effective_through_is_rejected() -> None:
    metadata = load_reference_data_metadata(REFERENCE_FIXTURES / "stale_register.csv")
    with pytest.raises(ValueError, match="stale"):
        ensure_reference_data_effective(metadata, as_of_date=date(2026, 3, 31))


def test_reference_data_approved_after_as_of_date_is_rejected() -> None:
    """Approval granted after the period it is used for is not approval
    that was in force when the population was determined."""
    metadata = load_reference_data_metadata(
        REPO_ROOT / "config" / "reference" / "privileged_entitlement_catalog.csv"
    )
    with pytest.raises(ValueError, match="not yet approved"):
        ensure_reference_data_effective(metadata, as_of_date=date(2026, 1, 14))
    ensure_reference_data_effective(metadata, as_of_date=metadata.approved_on)  # boundary passes
