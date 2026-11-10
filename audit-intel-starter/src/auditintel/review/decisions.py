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


def load_decisions(path: Path) -> list[Decision]:
    """Fails closed on an unrecognized `decision` value or a malformed
    timestamp, naming the row and file -- the same strict-mode discipline
    as the connector mapping layer (T1.5)."""
    decisions = []
    with path.open(encoding="utf-8", newline="") as handle:
        for row_index, row in enumerate(csv.DictReader(handle), start=1):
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
