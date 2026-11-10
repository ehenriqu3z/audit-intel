"""Review coverage and exception detection (PLAN.md T1.10): every item in
the review population is either decided or marked non-response,
timeliness is checked against the window, and self-review, wrong-reviewer
and rubber-stamp patterns are detected.

"Coverage reconciles to the review population" is structural here, not a
separate check bolted on afterward: `build_review_coverage` iterates the
review population itself and produces exactly one coverage row per item,
so the row count can never silently diverge from the population size.
"""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from auditintel.io_utils import write_csv
from auditintel.review.decisions import Decision
from auditintel.review.population import ReviewItem

COVERAGE_FIELDS = [
    "system", "account_id", "identity_id", "assigned_reviewer", "status",
    "decided_by", "decision", "decision_timestamp", "timely",
]
EXCEPTION_FIELDS = ["exception_type", "details_json"]


@dataclass(frozen=True)
class CoverageRow:
    system: str
    account_id: str
    identity_id: str | None
    assigned_reviewer: str
    status: str  # "decided" | "non_response"
    decided_by: str | None
    decision: str | None
    decision_timestamp: str | None
    timely: bool | None


@dataclass(frozen=True)
class ReviewException:
    exception_type: str
    details: dict[str, Any]


def build_review_coverage(
    *,
    review_items: list[ReviewItem],
    decisions: list[Decision],
    review_window_end: date,
    rubber_stamp_min_items: int,
    rubber_stamp_max_median_seconds: float,
) -> tuple[list[CoverageRow], list[ReviewException]]:
    decisions_by_key = {(d.system, d.account_id): d for d in decisions}
    coverage: list[CoverageRow] = []
    exceptions: list[ReviewException] = []

    for item in review_items:
        key = (item.system, item.account_id)
        decision = decisions_by_key.get(key)

        if decision is None:
            coverage.append(
                CoverageRow(
                    system=item.system, account_id=item.account_id, identity_id=item.identity_id,
                    assigned_reviewer=item.assignment.reviewer, status="non_response",
                    decided_by=None, decision=None, decision_timestamp=None, timely=None,
                )
            )
            exceptions.append(
                ReviewException(
                    "non_response", {"system": item.system, "account_id": item.account_id}
                )
            )
            continue

        timely = decision.decision_timestamp.date() <= review_window_end
        coverage.append(
            CoverageRow(
                system=item.system, account_id=item.account_id, identity_id=item.identity_id,
                assigned_reviewer=item.assignment.reviewer, status="decided",
                decided_by=decision.deciding_reviewer_id, decision=decision.decision,
                decision_timestamp=decision.decision_timestamp.isoformat(), timely=timely,
            )
        )

        if not timely:
            days_late = (decision.decision_timestamp.date() - review_window_end).days
            exceptions.append(
                ReviewException(
                    "late",
                    {"system": item.system, "account_id": item.account_id, "days_late": days_late},
                )
            )

        if item.identity_id is not None and decision.deciding_reviewer_id == item.identity_id:
            exceptions.append(
                ReviewException(
                    "self_review",
                    {
                        "system": item.system,
                        "account_id": item.account_id,
                        "reviewer_id": decision.deciding_reviewer_id,
                    },
                )
            )
        elif decision.deciding_reviewer_id != item.assignment.reviewer:
            exceptions.append(
                ReviewException(
                    "wrong_reviewer",
                    {
                        "system": item.system,
                        "account_id": item.account_id,
                        "assigned_reviewer_id": item.assignment.reviewer,
                        "deciding_reviewer_id": decision.deciding_reviewer_id,
                    },
                )
            )

    exceptions.extend(
        _detect_rubber_stamping(decisions, rubber_stamp_min_items, rubber_stamp_max_median_seconds)
    )
    return coverage, exceptions


def _detect_rubber_stamping(
    decisions: list[Decision], min_items: int, max_median_seconds: float
) -> list[ReviewException]:
    by_reviewer: dict[str, list[Decision]] = {}
    for decision in decisions:
        by_reviewer.setdefault(decision.deciding_reviewer_id, []).append(decision)

    flagged = []
    for reviewer in sorted(by_reviewer):
        reviewer_decisions = by_reviewer[reviewer]
        if len(reviewer_decisions) < min_items:
            continue
        timestamps = sorted(d.decision_timestamp for d in reviewer_decisions)
        pairs = zip(timestamps, timestamps[1:], strict=False)
        intervals = [(later - earlier).total_seconds() for earlier, later in pairs]
        if not intervals:
            continue
        median_interval = statistics.median(intervals)
        if median_interval < max_median_seconds:
            flagged.append(
                ReviewException(
                    "rubber_stamp",
                    {
                        "reviewer_id": reviewer,
                        "item_count": len(reviewer_decisions),
                        "seconds_between_decisions": median_interval,
                    },
                )
            )
    return flagged


def write_review_coverage_csv(path: Path, rows: list[CoverageRow]) -> None:
    dict_rows = [
        {
            "system": row.system, "account_id": row.account_id, "identity_id": row.identity_id,
            "assigned_reviewer": row.assigned_reviewer, "status": row.status,
            "decided_by": row.decided_by, "decision": row.decision,
            "decision_timestamp": row.decision_timestamp, "timely": row.timely,
        }
        for row in rows
    ]
    write_csv(path, COVERAGE_FIELDS, dict_rows)


def write_review_exceptions_csv(path: Path, exceptions: list[ReviewException]) -> None:
    dict_rows = [
        {
            "exception_type": exception.exception_type,
            "details_json": json.dumps(exception.details, sort_keys=True, default=str),
        }
        for exception in exceptions
    ]
    write_csv(path, EXCEPTION_FIELDS, dict_rows)
