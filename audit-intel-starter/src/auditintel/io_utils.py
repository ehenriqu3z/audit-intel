"""Deterministic CSV/JSON writers shared across the engine, evidence and
synthetic-generator modules.

Byte-for-byte reproducibility depends on: a fixed column order, rows
sorted by a stable key rather than written in whatever order they were
built, `\\n` line endings regardless of platform, and no wall-clock
timestamp ever entering a generated file (CLAUDE.md rule 4).
"""

from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any


def write_csv(path: Path, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    """Write rows as CSV, sorted by fieldnames (full-row order) for a
    stable, deterministic byte sequence regardless of build order."""
    path.parent.mkdir(parents=True, exist_ok=True)
    sorted_rows = sorted(rows, key=lambda row: tuple(_sort_key(row[name]) for name in fieldnames))
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames, lineterminator="\n")
        writer.writeheader()
        for row in sorted_rows:
            writer.writerow({name: _csv_value(row[name]) for name in fieldnames})


def write_json(path: Path, data: Any) -> None:
    """Write JSON with sorted keys and a trailing newline, no timestamps."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(data, handle, indent=2, sort_keys=True, default=str)
        handle.write("\n")


def _sort_key(value: Any) -> str:
    return "" if value is None else str(value)


def _csv_value(value: Any) -> str:
    return "" if value is None else str(value)
