"""The full review population (PLAN.md T1.9): every in-scope account,
with its entitlements and any rule flags attached as prioritization only
-- never as scope. Reviewing only flagged items would fail the
management-review-control precision test (PCAOB Staff Audit Practice
Alert No. 11): the population here is every account T1.7's reconciliation
already confirmed is in scope, full stop.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from auditintel.engine import MATCHED, MatchRecord
from auditintel.io_utils import write_csv
from auditintel.model import Account, Entitlement, Identity, RoutingStep
from auditintel.review.reviewer import ReviewerAssignment, assign_reviewer

REVIEW_POPULATION_FIELDS = [
    "system", "account_id", "identity_id", "account_type", "entitlements",
    "is_privileged", "flags", "assigned_reviewer", "escalated", "escalation_reason",
    "original_reviewer",
]


@dataclass(frozen=True)
class ReviewItem:
    system: str
    account_id: str
    identity_id: str | None
    account_type: str
    entitlements: tuple[str, ...]
    is_privileged: bool
    flags: tuple[str, ...]
    assignment: ReviewerAssignment


def build_review_population(
    *,
    accounts: list[Account],
    match_by_key: dict[tuple[str, str], MatchRecord],
    identities_by_id: dict[str, Identity],
    entitlements_by_key: dict[tuple[str, str], list[Entitlement]],
    flags_by_key: dict[tuple[str, str], list[str]],
    routing: Sequence[RoutingStep],
    application_owner_map: Mapping[str, str],
    escalation_reviewer: str,
    field_owner_maps: Mapping[str, Mapping[str, str]] | None = None,
) -> list[ReviewItem]:
    """Build one review item per account. Deterministic: the output order
    and every assignment depend only on the inputs, never on dict
    iteration order or anything time-based.
    """
    items = []
    for account in accounts:
        key = (account.system, account.account_id)
        match = match_by_key.get(key)
        identity = None
        if match is not None and match.match_status == MATCHED and match.identity_id:
            identity = identities_by_id.get(match.identity_id)

        entitlements = entitlements_by_key.get(key, [])
        is_privileged = any(entitlement.privileged for entitlement in entitlements)
        assignment = assign_reviewer(
            account=account,
            identity=identity,
            is_privileged=is_privileged,
            routing=routing,
            application_owner_map=application_owner_map,
            escalation_reviewer=escalation_reviewer,
            field_owner_maps=field_owner_maps,
        )
        items.append(
            ReviewItem(
                system=account.system,
                account_id=account.account_id,
                identity_id=identity.identity_id if identity else None,
                account_type=account.account_type,
                entitlements=tuple(sorted(e.entitlement for e in entitlements)),
                is_privileged=is_privileged,
                flags=tuple(sorted(flags_by_key.get(key, []))),
                assignment=assignment,
            )
        )
    return sorted(items, key=lambda item: (item.system, item.account_id))


def _row(item: ReviewItem) -> dict[str, object]:
    return {
        "system": item.system,
        "account_id": item.account_id,
        "identity_id": item.identity_id,
        "account_type": item.account_type,
        "entitlements": ";".join(item.entitlements),
        "is_privileged": item.is_privileged,
        "flags": ";".join(item.flags),
        "assigned_reviewer": item.assignment.reviewer,
        "escalated": item.assignment.escalated,
        "escalation_reason": item.assignment.escalation_reason,
        "original_reviewer": item.assignment.original_reviewer,
    }


def write_review_population_csv(path: Path, items: list[ReviewItem]) -> None:
    write_csv(path, REVIEW_POPULATION_FIELDS, [_row(item) for item in items])


def _safe_filename(reviewer: str) -> str:
    return "".join(c if c.isalnum() or c in "-_" else "_" for c in reviewer)


def write_reviewer_packets(
    packets_dir: Path, items: list[ReviewItem], review_population_sha256: str | None = None
) -> dict[str, Path]:
    """One deterministic CSV per reviewer, so each reviewer gets exactly
    their own assigned items and nothing else. With
    `review_population_sha256`, every row also carries the hash of the
    population the packet was cut from, which each returned decision must
    cite (PLAN.md T1.14.1)."""
    by_reviewer: dict[str, list[ReviewItem]] = {}
    for item in items:
        by_reviewer.setdefault(item.assignment.reviewer, []).append(item)

    paths: dict[str, Path] = {}
    for reviewer in sorted(by_reviewer):
        reviewer_items = sorted(
            by_reviewer[reviewer], key=lambda item: (item.system, item.account_id)
        )
        path = packets_dir / f"{_safe_filename(reviewer)}.csv"
        if review_population_sha256 is None:
            write_review_population_csv(path, reviewer_items)
        else:
            write_csv(
                path,
                [*REVIEW_POPULATION_FIELDS, "review_population_sha256"],
                [
                    {**_row(item), "review_population_sha256": review_population_sha256}
                    for item in reviewer_items
                ],
            )
        paths[reviewer] = path
    return paths
