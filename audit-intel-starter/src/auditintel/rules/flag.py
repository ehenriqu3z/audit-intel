"""A Flag: one rule's determination about one account, with exactly the
field values used to derive it (PLAN.md T1.8).

`inputs` is what answers the accuracy assertion -- an auditor (or this
project's own DuckDB re-performance, T1.11) must be able to look at a
flag and re-derive it by hand from `inputs` alone, without re-running any
Python.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pyarrow as pa
import pyarrow.parquet as pq
from pydantic import BaseModel, ConfigDict

from auditintel.io_utils import write_csv

FLAG_FIELDS = ["rule_id", "rule_version", "system", "account_id", "identity_id", "inputs_json"]


class Flag(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")

    rule_id: str
    rule_version: str
    system: str
    account_id: str
    identity_id: str | None
    inputs: dict[str, Any]


def _sort_key(flag: Flag) -> tuple[str, str, str]:
    return (flag.rule_id, flag.system, flag.account_id)


def _flag_row(flag: Flag) -> dict[str, str | None]:
    return {
        "rule_id": flag.rule_id,
        "rule_version": flag.rule_version,
        "system": flag.system,
        "account_id": flag.account_id,
        "identity_id": flag.identity_id,
        "inputs_json": json.dumps(flag.inputs, sort_keys=True, default=str),
    }


def write_flags_csv(path: Path, flags: list[Flag]) -> None:
    rows = [_flag_row(flag) for flag in sorted(flags, key=_sort_key)]
    write_csv(path, FLAG_FIELDS, rows)


@dataclass(frozen=True)
class FlagsParquetResult:
    path: Path
    row_count: int
    sha256: str


def write_flags_parquet(path: Path, flags: list[Flag]) -> FlagsParquetResult:
    path.parent.mkdir(parents=True, exist_ok=True)
    sorted_flags = sorted(flags, key=_sort_key)
    rows = [_flag_row(flag) for flag in sorted_flags]

    schema = pa.schema([(name, pa.string()) for name in FLAG_FIELDS])
    columns = [pa.array([row[name] for row in rows], type=pa.string()) for name in FLAG_FIELDS]
    table = pa.Table.from_arrays(columns, schema=schema)
    pq.write_table(table, path, compression="snappy")

    return FlagsParquetResult(
        path=path, row_count=len(flags), sha256=hashlib.sha256(path.read_bytes()).hexdigest()
    )
