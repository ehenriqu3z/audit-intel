"""Reconciliation: four named hops per system, each comparing a count
derived one way against the same population counted another way
(PLAN.md T1.7). Any break fails the run closed and names exactly which
hop broke -- reconciling a pull to itself (comparing the engine's own
count against its own count) would be circular and prove nothing; every
hop here crosses an independent source: an externally reported control
total, the raw extract, the written snapshot, the scoping decision, and
the normalized result.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from auditintel.io_utils import write_csv

RECONCILIATION_FIELDS = [
    "system", "hop", "left_label", "left_value", "right_label", "right_value", "status",
]


class ReconciliationError(ValueError):
    pass


@dataclass(frozen=True)
class ReconciliationHop:
    name: str
    left_label: str
    left_value: int
    right_label: str
    right_value: int

    @property
    def ok(self) -> bool:
        return self.left_value == self.right_value


@dataclass(frozen=True)
class ReconciliationResult:
    system: str
    hops: tuple[ReconciliationHop, ...]

    @property
    def ok(self) -> bool:
        return all(hop.ok for hop in self.hops)

    @property
    def first_failing_hop(self) -> ReconciliationHop | None:
        return next((hop for hop in self.hops if not hop.ok), None)


def reconcile(
    *,
    system: str,
    control_total: int,
    raw_row_count: int,
    snapshot_row_count: int,
    in_scope_count: int,
    excluded_count: int,
    normalized_count: int,
) -> ReconciliationResult:
    """The four hops, in order:

    1. An independent control total must equal the raw extract count.
    2. The raw extract count must equal what the snapshot actually holds.
    3. The snapshot must equal in-scope plus excluded (nothing unaccounted
       for once scoping filters are applied).
    4. The in-scope count must equal what was actually normalized and
       carried forward -- an explicit check, even though it is structurally
       guaranteed by this pipeline's own construction, because an auditor
       re-performing wants to see the check was made, not assume the code
       is right.
    """
    hops = (
        ReconciliationHop(
            "control_total_vs_raw_count", "control_total", control_total,
            "raw_row_count", raw_row_count,
        ),
        ReconciliationHop(
            "raw_count_vs_snapshot_rows", "raw_row_count", raw_row_count,
            "snapshot_row_count", snapshot_row_count,
        ),
        ReconciliationHop(
            "snapshot_rows_vs_in_scope_plus_excluded", "snapshot_row_count", snapshot_row_count,
            "in_scope_plus_excluded", in_scope_count + excluded_count,
        ),
        ReconciliationHop(
            "in_scope_vs_normalized", "in_scope_count", in_scope_count,
            "normalized_count", normalized_count,
        ),
    )
    return ReconciliationResult(system=system, hops=hops)


def ensure_reconciled(result: ReconciliationResult) -> None:
    hop = result.first_failing_hop
    if hop is not None:
        raise ReconciliationError(
            f"reconciliation failed for system '{result.system}' at hop '{hop.name}': "
            f"{hop.left_label}={hop.left_value} != {hop.right_label}={hop.right_value}"
        )


def write_reconciliation_csv(path: Path, results: list[ReconciliationResult]) -> None:
    rows = [
        {
            "system": result.system,
            "hop": hop.name,
            "left_label": hop.left_label,
            "left_value": hop.left_value,
            "right_label": hop.right_label,
            "right_value": hop.right_value,
            "status": "OK" if hop.ok else "BREAK",
        }
        for result in results
        for hop in result.hops
    ]
    write_csv(path, RECONCILIATION_FIELDS, rows)
