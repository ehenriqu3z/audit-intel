"""Tests for independent re-performance (PLAN.md T1.11, attribute A05).

Re-performance is only worth anything if it is independent of the engine:
the import scan below proves `reperform/` shares no loaders, models or
rule code with `engine/`, `rules/`, `review/`, `connectors/` or `model/`.
The rest proves the SQL, written from `docs/audit/rule-specifications.md`,
lands on the same answers as the engine, and on the answer key.
"""

from __future__ import annotations

import ast
import csv
import json
import shutil
from pathlib import Path

import pytest

from auditintel.reperform import (
    RULE_SQL_FILES,
    ReperformanceError,
    read_sql,
    reperform_review,
    reperform_rules,
)
from tests.conftest import prepare_and_ingest

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"
REPERFORM_DIR = REPO_ROOT / "src" / "auditintel" / "reperform"
FORBIDDEN_PACKAGES = ("engine", "rules", "review", "connectors", "model")


@pytest.fixture(scope="module")
def clean_run(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """(run_dir, data_dir) for one clean seed-42 run with ingested decisions."""
    reviewed = prepare_and_ingest(tmp_path_factory.mktemp("reperform"))
    return reviewed.ingest_run, reviewed.data_dir


def _imported_modules(path: Path) -> set[str]:
    modules: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_reperform_imports_nothing_from_the_engine() -> None:
    """Independence boundary: shared code would mean shared bugs."""
    for path in sorted(REPERFORM_DIR.glob("*.py")):
        for module in _imported_modules(path):
            for package in FORBIDDEN_PACKAGES:
                assert not module.startswith(f"auditintel.{package}"), (
                    f"{path.name} imports {module}: re-performance must not share engine code"
                )


def test_every_rule_sql_file_cites_the_specification() -> None:
    """Traceability: each query names the spec it was written from."""
    for name in RULE_SQL_FILES:
        assert "rule-specifications.md" in read_sql(name), name


def test_reperform_matches_flags(clean_run: tuple[Path, Path]) -> None:
    """Attribute A05: the SQL re-performance equals the engine's flags.csv
    and the synthetic answer key, with 0 missed and 0 extra."""
    run_dir, data_dir = clean_run
    reperformed = reperform_rules(run_dir).flags

    with (run_dir / "flags.csv").open(encoding="utf-8", newline="") as handle:
        engine = {
            (r["rule_id"], r["system"], r["account_id"], r["identity_id"] or None)
            for r in csv.DictReader(handle)
        }
    assert reperformed == engine
    assert len(reperformed) == 16

    answer_key = json.loads((data_dir / "expected_flags.json").read_text(encoding="utf-8"))
    expected = {(f["rule_id"], f["system"], f["account_id"]) for f in answer_key}
    assert {(r, s, a) for r, s, a, _ in reperformed} == expected


def test_reperform_review_matches_the_answer_key(clean_run: tuple[Path, Path]) -> None:
    run_dir, _ = clean_run
    review = reperform_review(run_dir)
    assert len(review.coverage) == 296
    counts: dict[str, int] = {}
    for kind, _, _ in review.exceptions:
        counts[kind] = counts.get(kind, 0) + 1
    assert counts == {
        "late": 2,
        "non_response": 3,
        "rubber_stamp": 1,
        "self_review": 1,
        "unremediated_revoke": 1,
        "wrong_reviewer": 1,
    }
    assert sorted(status for *_, status in review.remediation) == [
        "late", "remediated", "remediated",
    ]


@pytest.mark.parametrize(
    ("dormant_days", "engine_only", "reperform_only"),
    [
        (89, set(), {("R003", "erp", "ERP-9022", "e9022")}),
        (91, {("R003", "erp", "ERP-9020", "e9020")}, set()),
    ],
)
def test_altered_threshold_changes_reperformed_flags(
    clean_run: tuple[Path, Path],
    dormant_days: int,
    engine_only: set,
    reperform_only: set,
) -> None:
    """A threshold one day either side of the configured 90 moves exactly
    the planted R003 boundary accounts, so re-performance is sensitive to
    the parameter, not merely agreeing by coincidence."""
    run_dir, _ = clean_run
    baseline = reperform_rules(run_dir).flags
    altered = reperform_rules(run_dir, overrides={"dormant_days": dormant_days}).flags
    assert baseline - altered == engine_only
    assert altered - baseline == reperform_only


def test_unknown_override_is_rejected(clean_run: tuple[Path, Path]) -> None:
    run_dir, _ = clean_run
    with pytest.raises(ReperformanceError, match="unknown re-performance parameter"):
        reperform_rules(run_dir, overrides={"dormnat_days": 90})


def test_missing_snapshot_fails_rather_than_skipping(
    clean_run: tuple[Path, Path], tmp_path: Path
) -> None:
    """Fail closed: a missing population is an error, never an empty table."""
    run_dir, _ = clean_run
    copy = tmp_path / run_dir.name
    shutil.copytree(run_dir, copy)
    (copy / "snapshots" / "directory.parquet").unlink()
    with pytest.raises(ReperformanceError, match="missing re-performance input"):
        reperform_rules(copy)
