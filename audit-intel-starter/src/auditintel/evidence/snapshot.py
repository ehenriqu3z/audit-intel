"""Deterministic Parquet snapshots (PLAN.md T1.6).

A snapshot's hash is only evidence of anything if two independent writes
of equivalent data produce byte-identical files. That means: a fixed
column order and dtype per field (taken from the pydantic model, not
whatever order a dict happened to iterate in), rows sorted by their full
content rather than left in upstream iteration order, and no compression
or writer setting that embeds a wall-clock timestamp.
"""

from __future__ import annotations

import hashlib
import json
import types
from dataclasses import dataclass
from datetime import date as _date
from pathlib import Path
from typing import Literal, Union, get_args, get_origin, get_type_hints

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel

_PYARROW_TYPES: dict[type, pa.DataType] = {
    str: pa.string(),
    bool: pa.bool_(),
    int: pa.int64(),
    _date: pa.date32(),
}


def _pa_type_for(annotation: object) -> pa.DataType:
    origin = get_origin(annotation)
    if origin in (Union, types.UnionType):
        args = [a for a in get_args(annotation) if a is not type(None)]
        return _pa_type_for(args[0])
    if origin is Literal:
        # every Literal in this codebase enumerates str values (canonical
        # status/type vocabularies) -- stored as plain strings in Parquet.
        return pa.string()
    return _PYARROW_TYPES[annotation]


@dataclass(frozen=True)
class SnapshotResult:
    path: Path
    row_count: int
    sha256: str


def write_snapshot(
    records: list[BaseModel], record_model: type[BaseModel], path: Path
) -> SnapshotResult:
    """Write `records` (all instances of `record_model`) as a deterministic
    Parquet file at `path` and return its row count and content hash.
    """
    path.parent.mkdir(parents=True, exist_ok=True)

    field_names = list(record_model.model_fields.keys())
    hints = get_type_hints(record_model)
    schema = pa.schema([(name, _pa_type_for(hints[name])) for name in field_names])

    rows = [record.model_dump(mode="json") for record in records]
    rows.sort(key=lambda row: json.dumps(row, sort_keys=True))

    columns = []
    for name in field_names:
        field_type = schema.field(name).type
        if field_type == pa.date32():
            values = [
                _date.fromisoformat(row[name]) if row[name] is not None else None for row in rows
            ]
        else:
            values = [row[name] for row in rows]
        columns.append(pa.array(values, type=field_type))

    table = pa.Table.from_arrays(columns, schema=schema)
    pq.write_table(table, path, compression="snappy")

    return SnapshotResult(
        path=path,
        row_count=len(records),
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
