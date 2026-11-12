"""Tests for review coverage and exception detection (PLAN.md T1.10),
using hand-built fixtures for each exception type in isolation.
"""

from __future__ import annotations

from datetime import date, datetime

from auditintel.review import (
    ReviewerAssignment,
    ReviewItem,
    build_review_coverage,
)
from auditintel.review.decisions import Decision

REVIEW_WINDOW_END = date(2026, 4, 14)


def _item(
    system: str, account_id: str, identity_id: str | None, reviewer: str = "e1000"
) -> ReviewItem:
    return ReviewItem(
        system=system, account_id=account_id, identity_id=identity_id, account_type="standard",
        entitlements=(), is_privileged=False, flags=(),
        assignment=ReviewerAssignment(
            reviewer=reviewer, escalated=False, escalation_reason=None, original_reviewer=None
        ),
    )


def _decision(
    system: str,
    account_id: str,
    deciding_reviewer_id: str,
    timestamp: datetime,
    decision: str = "retain",
) -> Decision:
    return Decision(
        system=system, account_id=account_id, deciding_reviewer_id=deciding_reviewer_id,
        decision=decision, decision_timestamp=timestamp, comment="",
        outcome={"retain": "keep", "revoke": "remove", "modify": "change"}[decision],
    )


def _coverage(items, decisions, min_items=40, max_median=5):
    return build_review_coverage(
        review_items=items, decisions=decisions, review_window_end=REVIEW_WINDOW_END,
        rubber_stamp_min_items=min_items, rubber_stamp_max_median_seconds=max_median,
    )


def test_decided_item_is_covered_with_no_exception() -> None:
    items = [_item("directory", "A1", "e1")]
    decisions = [_decision("directory", "A1", "e1000", datetime(2026, 4, 5, 9, 0, 0))]
    coverage, exceptions = _coverage(items, decisions)
    assert coverage[0].status == "decided"
    assert exceptions == []


def test_non_response_is_covered_and_flagged() -> None:
    items = [_item("directory", "A1", "e1")]
    coverage, exceptions = _coverage(items, [])
    assert coverage[0].status == "non_response"
    assert len(exceptions) == 1
    assert exceptions[0].exception_type == "non_response"


def test_late_decision_is_flagged_with_days_late() -> None:
    items = [_item("directory", "A1", "e1")]
    decisions = [_decision("directory", "A1", "e1000", datetime(2026, 4, 16, 9, 0, 0))]
    _, exceptions = _coverage(items, decisions)
    assert exceptions[0].exception_type == "late"
    assert exceptions[0].details["days_late"] == 2


def test_self_review_is_flagged_even_if_also_the_assigned_reviewer_happens_to_match() -> None:
    """If the decider equals the account holder, it's self_review --
    never also double-counted as wrong_reviewer."""
    items = [_item("directory", "A1", "e1", reviewer="e2")]
    decisions = [_decision("directory", "A1", "e1", datetime(2026, 4, 5, 9, 0, 0))]
    _, exceptions = _coverage(items, decisions)
    types = {e.exception_type for e in exceptions}
    assert types == {"self_review"}


def test_wrong_reviewer_is_flagged_when_decider_is_neither_assigned_nor_holder() -> None:
    items = [_item("directory", "A1", "e1", reviewer="e2")]
    decisions = [_decision("directory", "A1", "e3", datetime(2026, 4, 5, 9, 0, 0))]
    _, exceptions = _coverage(items, decisions)
    assert exceptions[0].exception_type == "wrong_reviewer"
    assert exceptions[0].details["assigned_reviewer_id"] == "e2"
    assert exceptions[0].details["deciding_reviewer_id"] == "e3"


def test_rubber_stamp_detected_above_threshold() -> None:
    from datetime import timedelta

    items = [_item("directory", f"A{i}", f"e{i}", reviewer="e1000") for i in range(45)]
    decisions = [
        _decision(
            "directory", f"A{i}", "e1000", datetime(2026, 4, 2, 9, 0, 0) + timedelta(seconds=3 * i)
        )
        for i in range(45)
    ]
    _, exceptions = _coverage(items, decisions, min_items=40, max_median=5)
    rubber_stamp = [e for e in exceptions if e.exception_type == "rubber_stamp"]
    assert len(rubber_stamp) == 1
    assert rubber_stamp[0].details["item_count"] == 45


def test_rubber_stamp_not_flagged_below_threshold() -> None:
    items = [_item("directory", f"A{i}", f"e{i}", reviewer="e1000") for i in range(10)]
    from datetime import timedelta

    decisions = [
        _decision(
            "directory", f"A{i}", "e1000", datetime(2026, 4, 2, 9, 0, 0) + timedelta(seconds=3 * i)
        )
        for i in range(10)
    ]
    _, exceptions = _coverage(items, decisions, min_items=40, max_median=5)
    assert not any(e.exception_type == "rubber_stamp" for e in exceptions)


def test_coverage_reconciles_to_the_review_population() -> None:
    items = [_item("directory", f"A{i}", f"e{i}") for i in range(5)]
    decisions = [_decision("directory", "A0", "e1000", datetime(2026, 4, 5, 9, 0, 0))]
    coverage, _ = _coverage(items, decisions)
    assert len(coverage) == len(items)
    assert {row.account_id for row in coverage} == {item.account_id for item in items}
