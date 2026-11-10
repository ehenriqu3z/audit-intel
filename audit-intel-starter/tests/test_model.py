"""Tests for the common data model (PLAN.md T1.3): Identity, Account and
Entitlement. These prove the schemas themselves fail closed on an invalid
canonical value -- a cheap, structural form of CLAUDE.md rule 6 that holds
even before any connector or mapping file exists.
"""

from __future__ import annotations

from datetime import date

import pytest
from pydantic import ValidationError

from auditintel.model import Account, Entitlement, Identity


def test_identity_accepts_valid_record() -> None:
    identity = Identity(
        identity_id="E1001",
        status="active",
        hire_date=date(2020, 1, 6),
        department="Finance",
        worker_type="employee",
    )
    assert identity.termination_date is None
    assert identity.manager is None


def test_identity_rejects_unmapped_status() -> None:
    with pytest.raises(ValidationError):
        Identity(
            identity_id="E1001",
            status="on_leave",  # not a canonical value -- must come from a mapping, not here
            hire_date=date(2020, 1, 6),
            department="Finance",
            worker_type="employee",
        )


def test_identity_is_frozen() -> None:
    identity = Identity(
        identity_id="E1001",
        status="active",
        hire_date=date(2020, 1, 6),
        department="Finance",
        worker_type="employee",
    )
    with pytest.raises(ValidationError):
        identity.status = "terminated"


def test_account_accepts_valid_record() -> None:
    account = Account(
        system="erp",
        account_id="ERP-001",
        identity_key="e1001",
        status="active",
        account_type="standard",
        created_date=date(2020, 1, 6),
    )
    assert account.last_login is None


def test_account_rejects_unmapped_account_type() -> None:
    with pytest.raises(ValidationError):
        Account(
            system="erp",
            account_id="ERP-001",
            identity_key="e1001",
            status="active",
            account_type="privileged",  # privilege lives on Entitlement, not Account
            created_date=date(2020, 1, 6),
        )


def test_entitlement_accepts_valid_record() -> None:
    entitlement = Entitlement(
        system="erp", account_id="ERP-001", entitlement="FINANCE_APPROVER", privileged=True
    )
    assert entitlement.privileged is True
