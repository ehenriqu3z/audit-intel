"""Tests for reviewer assignment (PLAN.md T1.9; configurable routing T2.3)."""

from __future__ import annotations

from datetime import date

import pytest

from auditintel.model import Account, Identity, RoutingStep
from auditintel.review import ReviewerAssignment, RoutingError, assign_reviewer

ESCALATION_REVIEWER = "escalation-test@example.com"

STANDARD_ROUTING = [
    RoutingStep(strategy="application_owner"),
    RoutingStep(strategy="manager"),
    RoutingStep(strategy="escalation"),
]
"""The standard config's routing (config/controls/uar_quarterly.yaml), which
reproduces the Phase 1 assignment these tests were written against."""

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
        routing=STANDARD_ROUTING, application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer == "e2"
    assert not assignment.escalated


def test_privileged_account_goes_to_application_owner_even_if_identity_matched() -> None:
    identity = _identity("e1", manager="e2")
    assignment = assign_reviewer(
        account=_account("erp"), identity=identity, is_privileged=True,
        routing=STANDARD_ROUTING, application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer == "app-owner-erp@example.com"
    assert not assignment.escalated


def test_service_account_goes_to_application_owner() -> None:
    assignment = assign_reviewer(
        account=_account("directory", account_type="service"), identity=None,
        is_privileged=False, routing=STANDARD_ROUTING, application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer == "app-owner-directory@example.com"


def test_unmatched_account_goes_to_application_owner() -> None:
    assignment = assign_reviewer(
        account=_account("erp"), identity=None, is_privileged=False,
        routing=STANDARD_ROUTING, application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer == "app-owner-erp@example.com"


def test_no_manager_on_file_escalates_to_fallback() -> None:
    identity = _identity("e1", manager=None)
    assignment = assign_reviewer(
        account=_account("directory"), identity=identity, is_privileged=False,
        routing=STANDARD_ROUTING, application_owner_map=APP_OWNER_MAP,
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
        routing=STANDARD_ROUTING, application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER,
    )
    assert assignment.reviewer != "e1"
    assert assignment.reviewer == ESCALATION_REVIEWER
    assert assignment.escalated
    assert assignment.escalation_reason == "self_review"
    assert assignment.original_reviewer == "e1"


# --- Configurable routing (PLAN.md T2.3) ---------------------------------------

BU_ROUTING = [
    RoutingStep(strategy="application_owner"),
    RoutingStep(strategy="field_owner", field="department", reference="bu_owners"),
    RoutingStep(strategy="manager"),
    RoutingStep(strategy="escalation"),
]
BU_OWNERS = {"bu_owners": {"IT": "bu-owner-it@example.com"}}


def _assign(
    identity: Identity | None,
    owners: dict[str, dict[str, str]] = BU_OWNERS,
    escalation_reviewer: str = ESCALATION_REVIEWER,
) -> ReviewerAssignment:
    return assign_reviewer(
        account=_account("directory"), identity=identity, is_privileged=False,
        routing=BU_ROUTING, application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=escalation_reviewer, field_owner_maps=owners,
    )


def test_field_owner_strategy_routes_to_the_business_unit_owner() -> None:
    assignment = _assign(_identity("e1", manager="e2"))
    assert assignment.reviewer == "bu-owner-it@example.com"
    assert not assignment.escalated


def test_privileged_access_still_goes_to_the_application_owner_first() -> None:
    assignment = assign_reviewer(
        account=_account("erp"), identity=_identity("e1", manager="e2"), is_privileged=True,
        routing=BU_ROUTING, application_owner_map=APP_OWNER_MAP,
        escalation_reviewer=ESCALATION_REVIEWER, field_owner_maps=BU_OWNERS,
    )
    assert assignment.reviewer == "app-owner-erp@example.com"


def test_value_missing_from_owner_map_fails_closed_instead_of_falling_through() -> None:
    identity = Identity(
        identity_id="e1", status="active", hire_date=date(2020, 1, 1),
        department="Legal", worker_type="employee", manager="e2",
    )
    with pytest.raises(RoutingError, match="value 'Legal' .* missing from owner map bu_owners"):
        _assign(identity)


def test_self_review_is_prevented_after_every_strategy() -> None:
    """A business-unit owner who is the account holder is skipped; the next
    strategy (manager) reviews, and the assignment is marked escalated."""
    assignment = _assign(_identity("e1", manager="e2"), owners={"bu_owners": {"IT": "e1"}})
    assert assignment.reviewer == "e2"
    assert assignment.escalated
    assert assignment.escalation_reason == "self_review"
    assert assignment.original_reviewer == "e1"


def test_no_sound_reviewer_at_all_fails_closed() -> None:
    """If even the escalation reviewer is the account holder, nobody can review."""
    with pytest.raises(RoutingError, match="no reviewer"):
        _assign(
            _identity("e1", manager="e1"), owners={"bu_owners": {"IT": "e1"}},
            escalation_reviewer="e1",
        )
