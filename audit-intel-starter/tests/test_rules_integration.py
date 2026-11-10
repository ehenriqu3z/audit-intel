"""End-to-end rule evaluation against real synthetic data (PLAN.md T1.8).

Proves the "Done when" criteria that unit tests with hand-built fixtures
can't: that the full pull -> match -> evaluate pipeline produces exactly
the answer key (0 missed, 0 extra) on real generated data, that specific
named boundary identities from the synthetic plan land exactly where
PLAN.md T1.4 says they should, and that a flag's `inputs` alone are
enough to re-derive it by hand.
"""

from __future__ import annotations

import json
from pathlib import Path

from auditintel.model import load_control_config
from auditintel.rules import evaluate_control, write_flags_csv, write_flags_parquet

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"


def _evaluate(tmp_path: Path):
    from auditintel.synthetic import generate

    generate(seed=42, output_dir=tmp_path)
    config = load_control_config(CONFIG_PATH)
    flags = evaluate_control(config, REPO_ROOT, tmp_path)
    expected = json.loads((tmp_path / "expected_flags.json").read_text(encoding="utf-8"))
    return flags, expected


def test_end_to_end_flags_exactly_equal_the_answer_key(tmp_path: Path) -> None:
    flags, expected = _evaluate(tmp_path)

    actual_keys = {(f.rule_id, f.system, f.account_id) for f in flags}
    expected_keys = {(e["rule_id"], e["system"], e["account_id"]) for e in expected}

    assert actual_keys - expected_keys == set(), "extra flags not in the answer key"
    assert expected_keys - actual_keys == set(), "expected flags that were missed"
    assert len(flags) == 16


def test_boundary_identities_land_exactly_where_the_plan_says(tmp_path: Path) -> None:
    flags, _ = _evaluate(tmp_path)
    flagged_account_ids = {f.account_id for f in flags}

    # must flag
    assert "DIR-9003" in flagged_account_ids  # terminated exactly on as_of_date
    assert "ERP-9020" in flagged_account_ids  # privileged, dormant_days + 1
    assert "ERP-9021" in flagged_account_ids  # privileged, never logged in

    # must not flag
    assert "DIR-9004" not in flagged_account_ids  # rehire before as_of_date
    assert "ERP-9022" not in flagged_account_ids  # privileged, dormant exactly dormant_days
    assert "svc-backup-01" not in flagged_account_ids  # registered service account
    assert "svc-integration-01" not in flagged_account_ids  # registered service account
    assert "DIR-9050" not in flagged_account_ids  # contractor, future end date
    assert "DIR-9051" not in flagged_account_ids  # leave of absence
    assert "DIR-9060" not in flagged_account_ids  # ID noise: lower-case upn_key
    assert "ERP-9061" not in flagged_account_ids  # ID noise: whitespace-padded emp_ref


def test_r003_never_logged_in_boundary_has_correct_inputs(tmp_path: Path) -> None:
    flags, _ = _evaluate(tmp_path)
    flag = next(f for f in flags if f.account_id == "ERP-9021")
    assert flag.rule_id == "R003"
    assert flag.inputs["last_login"] is None
    assert flag.inputs["days_since_login"] is None


def test_flag_inputs_are_sufficient_to_rederive_r001_by_hand(tmp_path: Path) -> None:
    """The accuracy assertion: given only a flag's `inputs`, rule_id and
    rule_version, you can confirm the rule's own logic without consulting
    anything else about the original records."""
    flags, _ = _evaluate(tmp_path)
    r001_flag = next(f for f in flags if f.rule_id == "R001")
    assert r001_flag.inputs["account_status"] == "active"
    assert r001_flag.inputs["identity_status"] == "terminated"
    # re-deriving R001's logic by hand from inputs alone:
    assert r001_flag.inputs["account_status"] == "active" and r001_flag.inputs[
        "identity_status"
    ] == "terminated"


def test_flag_inputs_are_sufficient_to_rederive_r003_by_hand(tmp_path: Path) -> None:
    flags, _ = _evaluate(tmp_path)
    r003_flag = next(f for f in flags if f.rule_id == "R003" and f.account_id == "ERP-9020")
    inputs = r003_flag.inputs
    assert inputs["privileged_entitlements"]
    # re-derive by hand: dormant if never logged in, or days since login > threshold
    rederived_dormant = inputs["last_login"] is None or (
        inputs["days_since_login"] > inputs["dormant_days_threshold"]
    )
    assert rederived_dormant is True


def test_flags_csv_and_parquet_are_written_and_hashable(tmp_path: Path) -> None:
    flags, _ = _evaluate(tmp_path)
    write_flags_csv(tmp_path / "flags.csv", flags)
    parquet_result = write_flags_parquet(tmp_path / "flags.parquet", flags)

    assert (tmp_path / "flags.csv").exists()
    assert parquet_result.row_count == len(flags)
    assert len(parquet_result.sha256) == 64

    # determinism: re-writing produces identical bytes
    second = write_flags_parquet(tmp_path / "flags2.parquet", flags)
    assert parquet_result.sha256 == second.sha256
