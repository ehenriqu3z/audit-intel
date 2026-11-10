"""System-specific mapping: column renames, value synonym tables, and ID
normalization, all declared in YAML (CLAUDE.md rule 8: system-specific
detail lives in config, not code).

Strict mode is the point of this module: a raw value not present in a
field's synonym table fails the pull with the value, field, row and file
named, rather than silently defaulting (CLAUDE.md rule 6). A silent
default is the classic IPE failure this guards against -- for example an
unrecognized ERP status code 'L' quietly treated as active because of a
fallback somewhere, instead of being investigated.
"""

from __future__ import annotations

import re
import types
from datetime import date
from pathlib import Path
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

import yaml
from pydantic import BaseModel, ConfigDict, Field

from auditintel.model import Account, Entitlement, Identity

TARGET_MODELS: dict[str, type[BaseModel]] = {
    "identity": Identity,
    "account": Account,
    "entitlement": Entitlement,
}
"""Which target model a mapping with target='account' (etc.) produces."""

_ISO_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


class MappingError(ValueError):
    """Raised when a mapping cannot resolve a raw value, a raw date, or a
    raw column -- always fail closed, never fall back to a default."""


class Mapping(BaseModel):
    """One system's mapping file: how to turn its raw export rows into
    common-model records."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    system: str
    target: Literal["identity", "account", "entitlement"]
    columns: dict[str, str]
    """target field name -> raw source column name."""
    id_fields: list[str] = Field(default_factory=list)
    """Target fields normalized (stripped, lower-cased) for cross-system
    identity matching, e.g. 'identity_key', 'manager'."""
    synonyms: dict[str, dict[str, str]] = Field(default_factory=dict)
    """target field name -> {raw source value: canonical value}. Any raw
    value for one of these fields that isn't a key here fails closed."""


def load_mapping(path: Path) -> Mapping:
    """Load and validate a mapping YAML file."""
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return Mapping.model_validate(raw)


def _date_field_names(model_cls: type[BaseModel]) -> set[str]:
    """Which of a target model's fields are date-typed, so the mapping
    layer knows to parse them rather than pass the raw string through."""
    hints = get_type_hints(model_cls)
    names = set()
    for field_name, annotation in hints.items():
        if annotation is date:
            names.add(field_name)
            continue
        origin = get_origin(annotation)
        if origin in (Union, types.UnionType) and date in get_args(annotation):
            names.add(field_name)
    return names


def _parse_date(raw_value: str, *, field: str, row_index: int, file_path: Path) -> date:
    if not _ISO_DATE.match(raw_value):
        raise MappingError(
            f"{file_path}:{row_index}: field '{field}' is not ISO 8601 (YYYY-MM-DD): {raw_value!r}"
        )
    return date.fromisoformat(raw_value)


def apply_mapping(
    mapping: Mapping, raw_row: dict[str, str], *, row_index: int, file_path: Path
) -> BaseModel:
    """Turn one raw CSV row into a validated common-model record.

    Fails closed (raises MappingError) on a missing source column, an
    unrecognized synonym value, or a malformed date -- never silently
    defaults any of them.
    """
    target_model = TARGET_MODELS[mapping.target]
    date_field_names = _date_field_names(target_model)
    values: dict[str, Any] = {}
    if mapping.target in ("account", "entitlement"):
        values["system"] = mapping.system  # not a mapped column: the system is the mapping's own

    for target_field, source_column in mapping.columns.items():
        if source_column not in raw_row:
            raise MappingError(
                f"{file_path}:{row_index}: mapping for system '{mapping.system}' expects column "
                f"'{source_column}' (for target field '{target_field}') but the row has none"
            )
        raw_value = raw_row[source_column]
        if raw_value == "":
            values[target_field] = None
            continue
        if target_field in mapping.id_fields:
            values[target_field] = raw_value.strip().lower()
        elif target_field in mapping.synonyms:
            synonym_map = mapping.synonyms[target_field]
            if raw_value not in synonym_map:
                raise MappingError(
                    f"{file_path}:{row_index}: unmapped value {raw_value!r} for field "
                    f"'{target_field}' in system '{mapping.system}'"
                )
            values[target_field] = synonym_map[raw_value]
        elif target_field in date_field_names:
            values[target_field] = _parse_date(
                raw_value, field=target_field, row_index=row_index, file_path=file_path
            )
        else:
            values[target_field] = raw_value

    return target_model.model_validate(values)


def build_coverage_report(
    mapping: Mapping, raw_rows: list[dict[str, str]]
) -> list[dict[str, Any]]:
    """Deterministic report: every raw value seen for every synonym-mapped
    field, its canonical value (or '<UNMAPPED>'), and its count. Lenient
    by design -- unlike `apply_mapping`, this never raises, so it can
    diagnose a mapping gap in data that would otherwise fail closed.
    """
    counts: dict[tuple[str, str], int] = {}
    for row in raw_rows:
        for target_field, source_column in mapping.columns.items():
            if target_field not in mapping.synonyms:
                continue
            raw_value = row.get(source_column, "")
            key = (target_field, raw_value)
            counts[key] = counts.get(key, 0) + 1

    report = [
        {
            "field": field,
            "source_value": source_value,
            "canonical_value": mapping.synonyms[field].get(source_value, "<UNMAPPED>"),
            "count": count,
        }
        for (field, source_value), count in counts.items()
    ]
    return sorted(report, key=lambda row: (row["field"], row["source_value"]))
