"""Remediation verification (PLAN.md T1.10): every decision whose
configured label means the `remove` outcome (PLAN.md T2.3) is checked
against the P2 (follow-up) extract, never assumed closed just because a
decision was recorded. A removal absent from P2 is `remediated`;
present past the SLA deadline is `late`; present but still within the SLA
window is `open`.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

from auditintel.io_utils import write_csv
from auditintel.review.decisions import Decision
from auditintel.review.population import ReviewItem

REMOVE_OUTCOME = "remove"
"""The fixed outcome (`model.DECISION_OUTCOMES`) that requires access to be
taken away, and so remediated. An outcome, never a client's label."""

REMEDIATION_FIELDS = [
    "system", "account_id", "identity_id", "decision_timestamp", "sla_deadline", "status",
]


@dataclass(frozen=True)
class RemediationRow:
    system: str
    account_id: str
    identity_id: str | None
    decision_timestamp: str
    sla_deadline: str
    status: str  # "remediated" | "open" | "late"


def build_remediation(
    *,
    review_items: list[ReviewItem],
    decisions: list[Decision],
    p2_account_ids_by_system: dict[str, set[str]],
    evaluation_date: date,
    remediation_sla_days: int,
) -> list[RemediationRow]:
    items_by_key = {(item.system, item.account_id): item for item in review_items}
    rows = []
    for decision in decisions:
        if decision.outcome != REMOVE_OUTCOME:
            continue
        key = (decision.system, decision.account_id)
        item = items_by_key.get(key)
        sla_deadline = decision.decision_timestamp.date() + timedelta(days=remediation_sla_days)
        still_present = decision.account_id in p2_account_ids_by_system.get(decision.system, set())

        if not still_present:
            status = "remediated"
        elif evaluation_date > sla_deadline:
            status = "late"
        else:
            status = "open"

        rows.append(
            RemediationRow(
                system=decision.system,
                account_id=decision.account_id,
                identity_id=item.identity_id if item else None,
                decision_timestamp=decision.decision_timestamp.isoformat(),
                sla_deadline=sla_deadline.isoformat(),
                status=status,
            )
        )
    return sorted(rows, key=lambda row: (row.system, row.account_id))


def write_remediation_csv(path: Path, rows: list[RemediationRow]) -> None:
    dict_rows = [
        {
            "system": row.system, "account_id": row.account_id, "identity_id": row.identity_id,
            "decision_timestamp": row.decision_timestamp, "sla_deadline": row.sla_deadline,
            "status": row.status,
        }
        for row in rows
    ]
    write_csv(path, REMEDIATION_FIELDS, dict_rows)
