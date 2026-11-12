"""Tests for remediation verification (PLAN.md T1.10)."""

from __future__ import annotations

from datetime import date, datetime

from auditintel.review import (
    ReviewerAssignment,
    ReviewItem,
    build_remediation,
)
from auditintel.review.decisions import Decision


def _item(system: str, account_id: str, identity_id: str) -> ReviewItem:
    return ReviewItem(
        system=system, account_id=account_id, identity_id=identity_id, account_type="standard",
        entitlements=(), is_privileged=False, flags=(),
        assignment=ReviewerAssignment(
            reviewer="e1000", escalated=False, escalation_reason=None, original_reviewer=None
        ),
    )


def _revoke(system: str, account_id: str, decided_on: datetime) -> Decision:
    return Decision(
        system=system, account_id=account_id, deciding_reviewer_id="e1000",
        decision="revoke", decision_timestamp=decided_on, comment="", outcome="remove",
    )


def test_revoke_absent_from_p2_is_remediated() -> None:
    items = [_item("directory", "A1", "e1")]
    decisions = [_revoke("directory", "A1", datetime(2026, 4, 5, 9, 0, 0))]
    rows = build_remediation(
        review_items=items, decisions=decisions,
        p2_account_ids_by_system={"directory": set()},
        evaluation_date=date(2026, 4, 20), remediation_sla_days=5,
    )
    assert rows[0].status == "remediated"


def test_revoke_present_past_sla_is_late() -> None:
    items = [_item("directory", "A1", "e1")]
    decisions = [_revoke("directory", "A1", datetime(2026, 4, 5, 9, 0, 0))]
    rows = build_remediation(
        review_items=items, decisions=decisions,
        p2_account_ids_by_system={"directory": {"A1"}},
        evaluation_date=date(2026, 4, 20), remediation_sla_days=5,  # deadline 2026-04-10
    )
    assert rows[0].status == "late"


def test_revoke_present_within_sla_is_open() -> None:
    items = [_item("directory", "A1", "e1")]
    decisions = [_revoke("directory", "A1", datetime(2026, 4, 5, 9, 0, 0))]
    rows = build_remediation(
        review_items=items, decisions=decisions,
        p2_account_ids_by_system={"directory": {"A1"}},
        evaluation_date=date(2026, 4, 8),  # deadline 2026-04-10, not yet due
        remediation_sla_days=5,
    )
    assert rows[0].status == "open"


def test_retain_decisions_are_not_remediation_candidates() -> None:
    items = [_item("directory", "A1", "e1")]
    decisions = [
        Decision(
            system="directory", account_id="A1", deciding_reviewer_id="e1000",
            decision="retain", decision_timestamp=datetime(2026, 4, 5, 9, 0, 0), comment="",
            outcome="keep",
        )
    ]
    rows = build_remediation(
        review_items=items, decisions=decisions,
        p2_account_ids_by_system={"directory": {"A1"}},
        evaluation_date=date(2026, 4, 20), remediation_sla_days=5,
    )
    assert rows == []
