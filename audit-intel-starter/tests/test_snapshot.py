"""Tests for deterministic Parquet snapshots (PLAN.md T1.6)."""

from __future__ import annotations

from pathlib import Path

import pyarrow.parquet as pq

from auditintel.connectors import CsvConnector, PullRequest, load_mapping
from auditintel.evidence import write_snapshot
from auditintel.model import Identity
from auditintel.synthetic import generate

REPO_ROOT = Path(__file__).resolve().parents[1]


def _pull_hris(output_dir: Path):
    generate(seed=42, output_dir=output_dir)
    mapping = load_mapping(REPO_ROOT / "config" / "mappings" / "hris.yaml")
    return CsvConnector().pull(
        PullRequest(system="hris", file_path=output_dir / "hris" / "p1.csv", mapping=mapping)
    )


def test_identical_inputs_produce_identical_snapshot_hashes(tmp_path: Path) -> None:
    result = _pull_hris(tmp_path / "data")
    records = list(result.records)

    first = write_snapshot(records, Identity, tmp_path / "a.parquet")
    second = write_snapshot(records, Identity, tmp_path / "b.parquet")

    assert first.sha256 == second.sha256
    assert first.row_count == second.row_count == len(records)


def test_snapshot_row_order_does_not_affect_the_hash(tmp_path: Path) -> None:
    result = _pull_hris(tmp_path / "data")
    records = list(result.records)
    reversed_records = list(reversed(records))

    forward = write_snapshot(records, Identity, tmp_path / "forward.parquet")
    backward = write_snapshot(reversed_records, Identity, tmp_path / "backward.parquet")

    assert forward.sha256 == backward.sha256


def test_snapshot_has_a_fixed_column_order_and_date_dtype(tmp_path: Path) -> None:
    import pyarrow as pa

    result = _pull_hris(tmp_path / "data")
    write_snapshot(list(result.records), Identity, tmp_path / "out.parquet")

    schema = pq.read_schema(tmp_path / "out.parquet")
    assert schema.names == list(Identity.model_fields.keys())
    assert schema.field("hire_date").type == pa.date32()
    assert schema.field("identity_id").type == pa.string()


def test_snapshot_file_has_no_embedded_wall_clock_difference(tmp_path: Path) -> None:
    """Two writes separated by real wall-clock time must still be
    byte-identical -- nothing about Parquet's own metadata may encode
    when the file was written."""
    import time

    result = _pull_hris(tmp_path / "data")
    records = list(result.records)

    first = write_snapshot(records, Identity, tmp_path / "t1.parquet")
    time.sleep(1.1)
    second = write_snapshot(records, Identity, tmp_path / "t2.parquet")

    assert first.sha256 == second.sha256
