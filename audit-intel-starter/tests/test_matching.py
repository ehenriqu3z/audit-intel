"""Tests for identity matching (PLAN.md T1.7), including the
ambiguous-identity fault fixture failing closed."""

from __future__ import annotations

from pathlib import Path

import pytest

from auditintel.connectors import CsvConnector, PullRequest, load_mapping
from auditintel.engine import (
    AMBIGUOUS,
    MATCHED,
    UNMATCHED,
    AmbiguousIdentityError,
    build_identity_index,
    ensure_no_ambiguous_matches,
    ensure_no_duplicate_identities,
    match_accounts,
)
from auditintel.model import Account, Identity
from auditintel.synthetic import generate

REPO_ROOT = Path(__file__).resolve().parents[1]
MAPPINGS_DIR = REPO_ROOT / "config" / "mappings"
FAULTS_DIR = Path(__file__).resolve().parent / "fixtures" / "faults"


def _identity(identity_id: str) -> Identity:
    from datetime import date

    return Identity(
        identity_id=identity_id, status="active", hire_date=date(2020, 1, 1),
        department="IT", worker_type="employee",
    )


def _account(identity_key: str, account_id: str = "A1") -> Account:
    from datetime import date

    return Account(
        system="directory", account_id=account_id, identity_key=identity_key,
        status="active", account_type="standard", created_date=date(2020, 1, 1),
    )


def test_matched_account_resolves_to_its_identity() -> None:
    index = build_identity_index([_identity("e1001")])
    records = match_accounts("directory", [_account("e1001")], index)
    assert records[0].match_status == MATCHED
    assert records[0].identity_id == "e1001"


def test_unmatched_account_has_no_identity() -> None:
    index = build_identity_index([_identity("e1001")])
    records = match_accounts("directory", [_account("e9999")], index)
    assert records[0].match_status == UNMATCHED
    assert records[0].identity_id is None


def test_duplicate_identity_source_is_caught_before_any_account_matching() -> None:
    with pytest.raises(AmbiguousIdentityError, match="e1001"):
        ensure_no_duplicate_identities([_identity("e1001"), _identity("e1001")])


def test_ensure_no_ambiguous_matches_passes_when_clean() -> None:
    index = build_identity_index([_identity("e1001")])
    records = match_accounts("directory", [_account("e1001")], index)
    ensure_no_ambiguous_matches(records)  # must not raise


def test_ensure_no_ambiguous_matches_raises_when_a_record_is_ambiguous() -> None:
    bad_record = match_accounts(
        "directory", [_account("e1001")], {"e1001": [_identity("e1001"), _identity("e1001")]}
    )
    assert bad_record[0].match_status == AMBIGUOUS
    with pytest.raises(AmbiguousIdentityError):
        ensure_no_ambiguous_matches(bad_record)


def test_ambiguous_identity_fixture_fails_closed() -> None:
    """PLAN.md T1.7 done-when: the ambiguous-match fixture fails closed."""
    mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    result = CsvConnector().pull(
        PullRequest(system="hris", file_path=FAULTS_DIR / "ambiguous_identity.csv", mapping=mapping)
    )
    with pytest.raises(AmbiguousIdentityError, match="e5002"):
        ensure_no_duplicate_identities(list(result.records))


def test_directory_against_real_synthetic_data_has_exactly_the_expected_unmatched(
    tmp_path: Path,
) -> None:
    """DIR-ORPHAN-01, DIR-ORPHAN-02 (true orphans) and svc-backup-01 (a
    registered service account with no HRIS identity) are legitimately
    unmatched -- 'unmatched' is a real, expected category, not an error."""
    generate(seed=42, output_dir=tmp_path)
    hris_mapping = load_mapping(MAPPINGS_DIR / "hris.yaml")
    directory_mapping = load_mapping(MAPPINGS_DIR / "directory.yaml")

    hris_result = CsvConnector().pull(
        PullRequest(system="hris", file_path=tmp_path / "hris" / "p1.csv", mapping=hris_mapping)
    )
    ensure_no_duplicate_identities(list(hris_result.records))
    index = build_identity_index(list(hris_result.records))

    directory_result = CsvConnector().pull(
        PullRequest(
            system="directory",
            file_path=tmp_path / "directory" / "p1.csv",
            mapping=directory_mapping,
        )
    )
    records = match_accounts("directory", list(directory_result.records), index)
    ensure_no_ambiguous_matches(records)

    unmatched_ids = {r.account_id for r in records if r.match_status == UNMATCHED}
    assert unmatched_ids == {"DIR-ORPHAN-01", "DIR-ORPHAN-02", "svc-backup-01"}
