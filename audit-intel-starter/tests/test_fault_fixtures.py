"""Sanity checks over the fault-injection fixtures (PLAN.md T1.4, T1.7).

These only prove the fixtures exist and contain the poison value each is
named for. The actual "fails closed" proof lives next to the component
each fixture targets: `tests/test_matching.py` (ambiguous identity) and
`tests/test_reconcile.py` (control-total mismatch, dropped row) -- see
also docs/audit/test-program.md steps 9, 10 and 18.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

FAULTS_DIR = Path(__file__).resolve().parent / "fixtures" / "faults"


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_unmapped_status_fixture_contains_an_unrecognized_value() -> None:
    rows = _read_csv(FAULTS_DIR / "unmapped_status.csv")
    assert rows
    known_statuses = {"Active", "Terminated", "LOA", "ACTIVE"}
    assert all(row["emp_status"] not in known_statuses for row in rows)


def test_ambiguous_identity_fixture_has_a_duplicate_key() -> None:
    rows = _read_csv(FAULTS_DIR / "ambiguous_identity.csv")
    emp_ids = [row["emp_id"] for row in rows]
    assert len(emp_ids) != len(set(emp_ids))


def test_control_total_mismatch_fixture_does_not_reconcile() -> None:
    directory = FAULTS_DIR / "control_total_mismatch"
    rows = _read_csv(directory / "p1.csv")
    control_totals = json.loads((directory / "control_totals.json").read_text(encoding="utf-8"))
    assert len(rows) != control_totals["p1"]


def test_stale_register_fixture_is_expired_relative_to_as_of_date() -> None:
    import yaml

    from auditintel.synthetic.plan import AS_OF_DATE

    metadata = yaml.safe_load((FAULTS_DIR / "stale_register.meta.yaml").read_text(encoding="utf-8"))
    effective_through = metadata["effective_through"]
    assert str(effective_through) < AS_OF_DATE.isoformat()


def test_malformed_date_fixture_is_not_iso_8601() -> None:
    import re

    rows = _read_csv(FAULTS_DIR / "malformed_date.csv")
    iso_date = re.compile(r"^\d{4}-\d{2}-\d{2}$")
    assert not iso_date.match(rows[0]["hire_dt"])


def test_dropped_row_fixture_has_the_expected_row_count() -> None:
    """5 rows, matched by test_reconcile.py's simulated snapshot of 4 --
    the fixture itself is just a normal, valid raw extract; "dropping" one
    row is simulated in the reconciliation test, not baked into this file.
    """
    rows = _read_csv(FAULTS_DIR / "dropped_row" / "raw.csv")
    assert len(rows) == 5
