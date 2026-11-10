"""Scoping filters: narrow a population per control config, and log every
exclusion with its filter and rationale (PLAN.md T1.7).

Filters apply to normalized (common-model) field values, not raw source
columns -- a filter written once in `config/controls/*.yaml` keeps
working no matter which system's raw column names it would otherwise
have had to track. Applying filters here, after mapping but before
matching/reconciliation, means an out-of-scope record's own data quality
never has a chance to fail the run closed for something that was never
going to be reviewed anyway.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from auditintel.io_utils import write_csv
from auditintel.model import ScopingFilter

EXCLUSION_FIELDS = ["system", "record_key", "filter_field", "filter_value", "rationale"]


class UnsupportedFilterOperatorError(ValueError):
    pass


@dataclass(frozen=True)
class ExclusionRecord:
    system: str
    record_key: str
    filter_field: str
    filter_value: Any
    rationale: str


def _record_key(record: BaseModel) -> str:
    """The identifier used for exclusion/reconciliation records -- an
    Identity's own id, or an Account/Entitlement's account id."""
    if hasattr(record, "identity_id"):
        return record.identity_id
    return record.account_id


def _matches_filter(record: BaseModel, scoping_filter: ScopingFilter) -> bool:
    """True if `record` satisfies the filter (i.e. stays in scope)."""
    value = getattr(record, scoping_filter.field)
    if scoping_filter.operator == "in":
        return value in scoping_filter.value
    if scoping_filter.operator == "not_in":
        return value not in scoping_filter.value
    raise UnsupportedFilterOperatorError(
        f"unsupported scoping filter operator {scoping_filter.operator!r} "
        f"for field {scoping_filter.field!r}"
    )


def apply_scoping_filters(
    system: str, records: list[BaseModel], filters: list[ScopingFilter]
) -> tuple[list[BaseModel], list[ExclusionRecord]]:
    """Split `records` into (in_scope, excluded). A record is excluded by
    the first filter it fails; later filters are not evaluated for it.
    """
    in_scope: list[BaseModel] = []
    excluded: list[ExclusionRecord] = []
    for record in records:
        failing_filter = next(
            (f for f in filters if not _matches_filter(record, f)), None
        )
        if failing_filter is None:
            in_scope.append(record)
        else:
            excluded.append(
                ExclusionRecord(
                    system=system,
                    record_key=_record_key(record),
                    filter_field=failing_filter.field,
                    filter_value=failing_filter.value,
                    rationale=failing_filter.rationale,
                )
            )
    return in_scope, excluded


def write_exclusions_csv(path: Path, exclusions: list[ExclusionRecord]) -> None:
    rows = [
        {
            "system": exclusion.system,
            "record_key": exclusion.record_key,
            "filter_field": exclusion.filter_field,
            "filter_value": exclusion.filter_value,
            "rationale": exclusion.rationale,
        }
        for exclusion in exclusions
    ]
    write_csv(path, EXCLUSION_FIELDS, rows)
