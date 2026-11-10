"""Tests for the review population builder (PLAN.md T1.9), including the
four "Done when" criteria against real synthetic data.
"""

from __future__ import annotations

import csv
from pathlib import Path

from auditintel.model import load_control_config
from auditintel.review import (
    build_review_population_for_control,
    write_review_population_csv,
    write_reviewer_packets,
)
from auditintel.synthetic import generate

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"


def _build(tmp_path: Path):
    generate(seed=42, output_dir=tmp_path)
    config = load_control_config(CONFIG_PATH)
    return build_review_population_for_control(config, REPO_ROOT, tmp_path), config


def test_review_population_equals_every_in_scope_account(tmp_path: Path) -> None:
    """Done when: the review population equals every in-scope account."""
    items, _ = _build(tmp_path)
    account_ids = [item.account_id for item in items]
    assert len(account_ids) == len(set(account_ids))  # no duplicates

    directory_count = sum(1 for item in items if item.system == "directory")
    erp_count = sum(1 for item in items if item.system == "erp")
    assert directory_count == 217
    assert erp_count == 79


def test_no_reviewer_is_assigned_their_own_account(tmp_path: Path) -> None:
    """Done when: no reviewer is assigned their own account."""
    items, _ = _build(tmp_path)
    for item in items:
        if item.identity_id is not None:
            assert item.assignment.reviewer != item.identity_id, (
                f"{item.account_id} assigned to its own holder {item.identity_id}"
            )


def test_every_privileged_account_goes_to_an_app_owner(tmp_path: Path) -> None:
    """Done when: every privileged account goes to an app owner."""
    items, _ = _build(tmp_path)
    app_owner_emails = {"app-owner-directory@example.com", "app-owner-erp@example.com"}
    privileged_items = [item for item in items if item.is_privileged]
    assert privileged_items  # sanity: the synthetic data actually has some
    for item in privileged_items:
        assert item.assignment.reviewer in app_owner_emails


def test_assignment_is_deterministic(tmp_path: Path) -> None:
    """Done when: assignment is deterministic."""
    items_a, _ = _build(tmp_path / "a")
    items_b, _ = _build(tmp_path / "b")
    rows_a = [(i.account_id, i.assignment.reviewer, i.assignment.escalated) for i in items_a]
    rows_b = [(i.account_id, i.assignment.reviewer, i.assignment.escalated) for i in items_b]
    assert rows_a == rows_b


def test_flags_are_attached_as_priority_not_scope(tmp_path: Path) -> None:
    """Every flagged account appears in the population with its flags
    listed; the population size is unaffected by which items are flagged."""
    items, _ = _build(tmp_path)
    flagged = [item for item in items if item.flags]
    assert len(flagged) == 16
    assert {rule_id for item in flagged for rule_id in item.flags} == {
        "R001", "R002", "R003", "R004", "R005",
    }


def test_privileged_accounts_are_identified_correctly(tmp_path: Path) -> None:
    items, _ = _build(tmp_path)
    privileged_account_ids = {item.account_id for item in items if item.is_privileged}
    assert {"ERP-9020", "ERP-9021", "ERP-9022", "ERP-9043"} <= privileged_account_ids


def test_write_review_population_csv_and_packets(tmp_path: Path) -> None:
    items, _ = _build(tmp_path)

    population_path = tmp_path / "review_population.csv"
    write_review_population_csv(population_path, items)
    with population_path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len(items)

    packets_dir = tmp_path / "packets"
    packets_dir.mkdir()
    paths = write_reviewer_packets(packets_dir, items)
    assert sum(1 for _ in packets_dir.glob("*.csv")) == len(paths)

    total_packeted_rows = 0
    for path in paths.values():
        with path.open(encoding="utf-8", newline="") as handle:
            total_packeted_rows += len(list(csv.DictReader(handle)))
    assert total_packeted_rows == len(items)  # every item is in exactly one packet
