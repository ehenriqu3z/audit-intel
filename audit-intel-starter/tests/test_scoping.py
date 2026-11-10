"""Tests for scoping filters and exclusion logging (PLAN.md T1.7)."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import pytest

from auditintel.engine import (
    UnsupportedFilterOperatorError,
    apply_scoping_filters,
    write_exclusions_csv,
)
from auditintel.model import Account, Identity, ScopingFilter


def _account(account_type: str, account_id: str = "ACC-1") -> Account:
    return Account(
        system="directory",
        account_id=account_id,
        identity_key="e1000",
        status="active",
        account_type=account_type,
        created_date=date(2020, 1, 1),
    )


def test_in_operator_excludes_records_outside_the_allowed_set() -> None:
    accounts = [_account("standard", "A1"), _account("service", "A2")]
    filters = [
        ScopingFilter(
            field="account_type", operator="in", value=["standard"], rationale="only standard"
        )
    ]
    in_scope, excluded = apply_scoping_filters("directory", accounts, filters)
    assert [a.account_id for a in in_scope] == ["A1"]
    assert len(excluded) == 1
    assert excluded[0].record_key == "A2"
    assert excluded[0].filter_field == "account_type"
    assert excluded[0].rationale == "only standard"


def test_not_in_operator_excludes_matching_records() -> None:
    accounts = [_account("standard", "A1"), _account("service", "A2")]
    filters = [
        ScopingFilter(
            field="account_type", operator="not_in", value=["service"], rationale="no service accts"
        )
    ]
    in_scope, excluded = apply_scoping_filters("directory", accounts, filters)
    assert [a.account_id for a in in_scope] == ["A1"]
    assert [e.record_key for e in excluded] == ["A2"]


def test_no_filters_means_nothing_is_excluded() -> None:
    accounts = [_account("standard", "A1"), _account("service", "A2")]
    in_scope, excluded = apply_scoping_filters("directory", accounts, [])
    assert len(in_scope) == 2
    assert excluded == []


def test_unsupported_operator_fails_closed() -> None:
    accounts = [_account("standard")]
    filters = [ScopingFilter(field="account_type", operator="contains", value="x", rationale="r")]
    with pytest.raises(UnsupportedFilterOperatorError):
        apply_scoping_filters("directory", accounts, filters)


def test_record_key_uses_identity_id_for_identities() -> None:
    identity = Identity(
        identity_id="E1001", status="active", hire_date=date(2020, 1, 1),
        department="IT", worker_type="employee",
    )
    filters = [
        ScopingFilter(field="worker_type", operator="in", value=["contractor"], rationale="r")
    ]
    _, excluded = apply_scoping_filters("hris", [identity], filters)
    assert excluded[0].record_key == "E1001"


def test_write_exclusions_csv_is_deterministic(tmp_path: Path) -> None:
    accounts = [_account("service", "A2"), _account("service", "A3"), _account("standard", "A1")]
    filters = [
        ScopingFilter(
            field="account_type", operator="in", value=["standard"], rationale="only standard"
        )
    ]
    _, excluded = apply_scoping_filters("directory", accounts, filters)

    path = tmp_path / "exclusions.csv"
    write_exclusions_csv(path, excluded)
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))

    assert [row["record_key"] for row in rows] == ["A2", "A3"]
    assert all(row["rationale"] == "only standard" for row in rows)
