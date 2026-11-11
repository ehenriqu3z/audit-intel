"""Tests for reviewer assignment (PLAN.md T1.9)."""

from __future__ import annotations

from datetime import date

from auditintel.model import Account, Identity
from auditintel.review import assign_reviewer

ESCALATION_REVIEWER = "escalation-test@example.com"

APP_OWNER_MAP = {"directory": "app-owner-directory@example.com", "erp": "app-owner-erp@example.com"}


def _identity(identity_id: str, manager: str | None) -> Identity:
    return Identity(
        identity_id=identity_id, status="active", hire_date=date(2020, 1, 1),
        department="IT", worker_type="employee", manager=manager,
    )


def _account(system: str, account_type: str = "standard") -> Account:
    return Account(
        system=system, account_id="A1", identity_key="e1", status="active",
        account_type=account_type, created_date=date(2020, 1, 1),
    )


def test_standard_account_assigned_to_manager() -> None:
    identity = _identity("e1", manager="e2")
    assignment = assign_reviewer(
        account=_account("directory"), identity=identity, is_privileged=False,
        application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer == "e2"
    assert not assignment.escalated


def test_privileged_account_goes_to_application_owner_even_if_identity_matched() -> None:
    identity = _identity("e1", manager="e2")
    assignment = assign_reviewer(
        account=_account("erp"), identity=identity, is_privileged=True,
        application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer == "app-owner-erp@example.com"
    assert not assignment.escalated


def test_service_account_goes_to_application_owner() -> None:
    assignment = assign_reviewer(
        account=_account("directory", account_type="service"), identity=None,
        is_privileged=False, application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer == "app-owner-directory@example.com"


def test_unmatched_account_goes_to_application_owner() -> None:
    assignment = assign_reviewer(
        account=_account("erp"), identity=None, is_privileged=False,
        application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer == "app-owner-erp@example.com"


def test_no_manager_on_file_escalates_to_fallback() -> None:
    identity = _identity("e1", manager=None)
    assignment = assign_reviewer(
        account=_account("directory"), identity=identity, is_privileged=False,
        application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer == ESCALATION_REVIEWER
    assert assignment.escalated
    assert assignment.escalation_reason == "no_manager"


def test_self_referential_manager_escalates_and_never_assigns_self() -> None:
    """A degenerate HRIS record where identity.manager == identity.identity_id
    must never result in the account holder reviewing their own account."""
    identity = _identity("e1", manager="e1")
    assignment = assign_reviewer(
        account=_account("directory"), identity=identity, is_privileged=False,
        application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer != "e1"
    assert assignment.reviewer == ESCALATION_REVIEWER
    assert assignment.escalated
    assert assignment.escalation_reason == "self_review"
    assert assignment.original_reviewer == "e1"
