"""Tests for the connector + mapping layer (PLAN.md T1.5).

Proves the "Done when" criteria directly: all three systems load into the
common model, a temporary fourth system loads with only a new mapping
file (no code change), the unmapped-status fixture fails closed, and the
coverage report is deterministic.
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest
import yaml

from auditintel.connectors import (
    CsvConnector,
    MappingError,
    PullRequest,
    build_coverage_report,
    load_mapping,
)
from auditintel.model import Account, Entitlement, Identity
from auditintel.synthetic import generate

REPO_ROOT = Path(__file__).resolve().parents[1]
MAPPINGS_DIR = REPO_ROOT / "config" / "mappings"
FAULTS_DIR = Path(__file__).resolve().parent / "fixtures" / "faults"


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_hris_loads_into_identity_model(tmp_path: Path) -> None:
    summary = generate(seed=42, output_dir=tmp_path)
    mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    result = CsvConnector().pull(
        PullRequest(system="hris", file_path=tmp_path / "hris" / "p1.csv", mapping=mapping)
    )
    assert result.raw_row_count == summary.hris_counts["p1"]
    assert len(result.records) == result.raw_row_count
    assert all(isinstance(record, Identity) for record in result.records)
    assert result.source.system == "hris"
    assert result.source.connector_type == "csv"
    assert len(result.source.source_sha256) == 64
    assert result.started_at <= result.ended_at


def test_directory_loads_into_account_model(tmp_path: Path) -> None:
    summary = generate(seed=42, output_dir=tmp_path)
    mapping = load_mapping(MAPPINGS_DIR / "directory.yaml")
    result = CsvConnector().pull(
        PullRequest(
            system="directory", file_path=tmp_path / "directory" / "p1.csv", mapping=mapping
        )
    )
    assert result.raw_row_count == summary.directory_counts["p1"]
    assert all(isinstance(record, Account) for record in result.records)
    assert all(record.system == "directory" for record in result.records)


def test_erp_loads_into_account_model(tmp_path: Path) -> None:
    summary = generate(seed=42, output_dir=tmp_path)
    mapping = load_mapping(MAPPINGS_DIR / "erp.yaml")
    result = CsvConnector().pull(
        PullRequest(
            system="erp", file_path=tmp_path / "erp" / "p1_accounts.csv", mapping=mapping
        )
    )
    assert result.raw_row_count == summary.erp_counts["p1"]
    assert all(isinstance(record, Account) for record in result.records)


def test_status_synonym_noise_normalizes_correctly(tmp_path: Path) -> None:
    """E9062's HRIS status is recorded as the upper-case synonym 'ACTIVE'
    in P1 (synthetic noise, PLAN.md T1.4) -- it must still resolve to the
    canonical 'active', not fail or diverge."""
    generate(seed=42, output_dir=tmp_path)
    mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    result = CsvConnector().pull(
        PullRequest(system="hris", file_path=tmp_path / "hris" / "p1.csv", mapping=mapping)
    )
    # identity_id is an id_field, so it is normalized (lower-cased) like any other
    identity = next(record for record in result.records if record.identity_id == "e9062")
    assert identity.status == "active"


def test_directory_id_normalization_strips_case_and_whitespace(tmp_path: Path) -> None:
    """DIR-9060's upn_key is lower-cased noise and ERP-9061's emp_ref has
    leading whitespace (PLAN.md T1.4) -- id_fields normalization must
    produce the same clean key either way."""
    generate(seed=42, output_dir=tmp_path)
    directory_mapping = load_mapping(MAPPINGS_DIR / "directory.yaml")
    erp_mapping = load_mapping(MAPPINGS_DIR / "erp.yaml")

    directory_result = CsvConnector().pull(
        PullRequest(
            system="directory",
            file_path=tmp_path / "directory" / "p1.csv",
            mapping=directory_mapping,
        )
    )
    noisy_directory_account = next(
        record for record in directory_result.records if record.account_id == "DIR-9060"
    )
    assert noisy_directory_account.identity_key == "e9060"

    erp_result = CsvConnector().pull(
        PullRequest(
            system="erp", file_path=tmp_path / "erp" / "p1_accounts.csv", mapping=erp_mapping
        )
    )
    noisy_erp_account = next(
        record for record in erp_result.records if record.account_id == "ERP-9061"
    )
    assert noisy_erp_account.identity_key == "e9061"


def test_fourth_system_loads_with_only_a_new_mapping_file(tmp_path: Path) -> None:
    """Proves the adapter pattern: a brand new system with its own column
    names loads into the common model using nothing but a new mapping
    file -- no change to connectors/ or mapping.py."""
    csv_path = tmp_path / "contractor_portal.csv"
    csv_path.write_text(
        "contractor_ref,state,role_kind,portal_user,last_access,onboarded\n"
        "C-001,ACTIVE,STANDARD, c-001 ,2026-02-01,2025-06-01\n"
        "C-002,SUSPENDED,STANDARD,c-002,,2025-07-01\n",
        encoding="utf-8",
    )
    mapping_path = tmp_path / "contractor_portal.yaml"
    mapping_path.write_text(
        yaml.safe_dump(
            {
                "system": "contractor_portal",
                "target": "account",
                "columns": {
                    "account_id": "contractor_ref",
                    "status": "state",
                    "account_type": "role_kind",
                    "identity_key": "portal_user",
                    "last_login": "last_access",
                    "created_date": "onboarded",
                },
                "id_fields": ["identity_key"],
                "synonyms": {
                    "status": {"ACTIVE": "active", "SUSPENDED": "inactive"},
                    "account_type": {"STANDARD": "standard"},
                },
            }
        ),
        encoding="utf-8",
    )

    mapping = load_mapping(mapping_path)
    result = CsvConnector().pull(
        PullRequest(system="contractor_portal", file_path=csv_path, mapping=mapping)
    )

    assert len(result.records) == 2
    assert all(isinstance(record, Account) for record in result.records)
    first, second = result.records
    assert first.account_id == "C-001"
    assert first.status == "active"
    assert first.identity_key == "c-001"  # id normalization strips the surrounding whitespace
    assert second.status == "inactive"
    assert second.last_login is None  # blank field becomes None, not ""


def test_unmapped_status_fixture_fails_closed() -> None:
    mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    with pytest.raises(MappingError, match="Suspended"):
        CsvConnector().pull(
            PullRequest(
                system="hris", file_path=FAULTS_DIR / "unmapped_status.csv", mapping=mapping
            )
        )


def test_malformed_date_fixture_fails_closed() -> None:
    mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    with pytest.raises(MappingError, match="ISO 8601"):
        CsvConnector().pull(
            PullRequest(
                system="hris", file_path=FAULTS_DIR / "malformed_date.csv", mapping=mapping
            )
        )


def test_coverage_report_is_deterministic(tmp_path: Path) -> None:
    generate(seed=42, output_dir=tmp_path)
    mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    rows = _read_csv(tmp_path / "hris" / "p1.csv")

    first = build_coverage_report(mapping, rows)
    second = build_coverage_report(mapping, rows)
    assert first == second

    for entry in first:
        assert entry["count"] > 0
        assert entry["field"] in mapping.synonyms

    fields_seen = {entry["field"] for entry in first}
    assert fields_seen == set(mapping.synonyms)


def test_coverage_report_marks_truly_unmapped_values_without_raising() -> None:
    mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    rows = _read_csv(FAULTS_DIR / "unmapped_status.csv")
    report = build_coverage_report(mapping, rows)
    status_row = next(entry for entry in report if entry["field"] == "status")
    assert status_row["source_value"] == "Suspended"
    assert status_row["canonical_value"] == "<UNMAPPED>"


def test_entitlement_target_loads_from_a_roles_style_export(tmp_path: Path) -> None:
    """Target model dispatch works for 'entitlement' too, not just
    'identity'/'account' -- exercised here with a small inline fixture
    since no population wires an entitlement mapping yet (deferred to
    PLAN.md T1.7/T1.8, once rule logic needs it)."""
    csv_path = tmp_path / "roles.csv"
    csv_path.write_text(
        "erp_user_id,role_code\nERP-001,SYSTEM_ADMIN\nERP-002,AP_CLERK\n", encoding="utf-8"
    )
    mapping_path = tmp_path / "erp_roles.yaml"
    mapping_path.write_text(
        yaml.safe_dump(
            {
                "system": "erp",
                "target": "entitlement",
                "columns": {"account_id": "erp_user_id", "entitlement": "role_code"},
            }
        ),
        encoding="utf-8",
    )
    mapping = load_mapping(mapping_path)
    result = CsvConnector().pull(PullRequest(system="erp", file_path=csv_path, mapping=mapping))
    assert all(isinstance(record, Entitlement) for record in result.records)
    assert result.records[0].account_id == "ERP-001"
    assert result.records[0].privileged is False  # not supplied by this mapping; model default
