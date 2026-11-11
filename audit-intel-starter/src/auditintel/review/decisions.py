"""Decision ingestion (PLAN.md T1.10): validates the P1 reviewer decision
file's schema -- reviewer identity, decision, timestamp, comment -- and
normalizes reviewer identifiers the same way the mapping layer normalizes
identity keys (CLAUDE.md rule 8's consistency extended to review data),
so a decision file's reviewer references compare correctly against the
independently-computed review population from T1.9.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

DECISION_VALUES = {"retain", "revoke", "modify"}


class DecisionSchemaError(ValueError):
    pass


class DecisionBindingError(DecisionSchemaError):
    """The decision file was not made against this run's review population."""


BINDING_FIELD = "review_population_sha256"


def ensure_decisions_bound(path: Path, review_population_sha256: str) -> None:
    """Fail closed unless every decision row cites `review_population_sha256`,
    the hash of the review population this run built (PLAN.md T1.14.1,
    finding H-01).

    Reviewers decide on packets cut from one review population; each
    packet row carries that population's hash, and so must each decision.
    A decision file made against any other population (an earlier
    extract, a different scope, a different rule pack) cites a different
    hash and is rejected outright, rather than being matched on account
    keys and reported as if it covered this population.
    """
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        if BINDING_FIELD not in (reader.fieldnames or []):
            raise DecisionBindingError(
                f"{path}: no {BINDING_FIELD} column; decisions must cite the review "
                "population they were made against"
            )
        for row_index, row in enumerate(reader, start=1):
            cited = (row.get(BINDING_FIELD) or "").strip()
            if cited != review_population_sha256:
                raise DecisionBindingError(
                    f"{path}:{row_index}: decision cites review population {cited or '(blank)'!r}, "
                    f"but this run's review population is {review_population_sha256!r}"
                )


@dataclass(frozen=True)
class Decision:
    system: str
    account_id: str
    deciding_reviewer_id: str
    decision: str
    decision_timestamp: datetime
    comment: str


def normalize_reviewer_id(value: str) -> str:
    """Identity-id-style reviewers are normalized like any other identity
    key (stripped, lower-cased); an email (an application owner or the
    fallback reviewer) is left as-is."""
    return value if "@" in value else value.strip().lower()


REQUIRED_DECISION_FIELDS = (
    "system", "account_id", "deciding_reviewer_id", "decision", "decision_timestamp",
)
"""Attribute A09: evidence of review needs the item, who decided, what
they decided and when. A row missing any of these is not evidence of
review, so it fails the load rather than becoming a default."""


def load_decisions(path: Path) -> list[Decision]:
    """Fails closed on a blank required field, an unrecognized `decision`
    value or a malformed timestamp, naming the row and file -- the same strict-mode discipline
    as the connector mapping layer (T1.5)."""
    decisions = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row_index, row in enumerate(csv.DictReader(handle), start=1):
            blank = [f for f in REQUIRED_DECISION_FIELDS if not (row.get(f) or "").strip()]
            if blank:
                raise DecisionSchemaError(
                    f"{path}:{row_index}: required decision field(s) blank or missing: {blank}"
                )
            decision_value = row["decision"]
            if decision_value not in DECISION_VALUES:
                raise DecisionSchemaError(
                    f"{path}:{row_index}: unrecognized decision {decision_value!r} "
                    f"(expected one of {sorted(DECISION_VALUES)})"
                )
            try:
                timestamp = datetime.fromisoformat(row["decision_timestamp"])
            except ValueError as exc:
                raise DecisionSchemaError(
                    f"{path}:{row_index}: malformed decision_timestamp "
                    f"{row['decision_timestamp']!r}"
                ) from exc
            decisions.append(
                Decision(
                    system=row["system"],
                    account_id=row["account_id"],
                    deciding_reviewer_id=normalize_reviewer_id(row["deciding_reviewer_id"]),
                    decision=decision_value,
                    decision_timestamp=timestamp,
                    comment=row["comment"],
                )
            )
    return decisions
