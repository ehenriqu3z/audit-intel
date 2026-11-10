"""Tests for the synthetic generator, answer key and decision simulator
(PLAN.md T1.4).

These prove the generator's own "Done when" criteria: the same seed
produces byte-identical output, the answer-key counts match the spec
exactly, every email ends in @example.com, and no generated file contains
a wall-clock timestamp.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from auditintel.model import load_control_config
from auditintel.synthetic import generate, generate_decisions
from auditintel.synthetic import plan as synthetic_plan

REPO_ROOT = Path(__file__).resolve().parents[1]
SAMPLE_CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"


def _generate_all(seed: int, output_dir: Path):
    generate(seed=seed, output_dir=output_dir)
    generate_decisions(seed=seed, output_dir=output_dir)


def _hash_tree(directory: Path) -> dict[str, str]:
    return {
        str(path.relative_to(directory)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def test_synthetic_constants_match_sample_control_config() -> None:
    """The generator's dates/thresholds don't silently drift from T1.3's
    sample config -- both should describe the same control."""
    config = load_control_config(SAMPLE_CONFIG_PATH)
    assert synthetic_plan.AS_OF_DATE == config.as_of_date
    assert synthetic_plan.REVIEW_WINDOW_START == config.review_window_start
    assert synthetic_plan.REVIEW_WINDOW_END == config.review_window_end
    assert synthetic_plan.REMEDIATION_SLA_DAYS == config.remediation_sla_days
    assert synthetic_plan.DORMANT_DAYS == config.rule_params["dormant_days"]


def test_same_seed_produces_byte_identical_output(tmp_path: Path) -> None:
    first = tmp_path / "run1"
    second = tmp_path / "run2"
    _generate_all(seed=42, output_dir=first)
    _generate_all(seed=42, output_dir=second)

    first_hashes = _hash_tree(first)
    second_hashes = _hash_tree(second)
    assert first_hashes.keys() == second_hashes.keys()
    assert first_hashes == second_hashes


def test_different_seeds_vary_filler_data_but_not_the_plan(tmp_path: Path) -> None:
    """The seed changes cosmetic filler content, but never the planted
    anomalies or the answer key -- a different seed must not invalidate
    expected_flags.json or expected_review_exceptions.json."""
    first = tmp_path / "seedA"
    second = tmp_path / "seedB"
    _generate_all(seed=1, output_dir=first)
    _generate_all(seed=2, output_dir=second)

    assert _hash_tree(first) != _hash_tree(second)

    flags_a = json.loads((first / "expected_flags.json").read_text(encoding="utf-8"))
    flags_b = json.loads((second / "expected_flags.json").read_text(encoding="utf-8"))
    assert flags_a == flags_b

    exceptions_a = _read_json(first / "expected_review_exceptions.json")
    exceptions_b = _read_json(second / "expected_review_exceptions.json")
    assert exceptions_a == exceptions_b


def test_expected_flags_counts_match_spec(tmp_path: Path) -> None:
    generate(seed=42, output_dir=tmp_path)
    flags = json.loads((tmp_path / "expected_flags.json").read_text(encoding="utf-8"))

    by_rule: dict[str, int] = {}
    for flag in flags:
        by_rule[flag["rule_id"]] = by_rule.get(flag["rule_id"], 0) + 1

    assert by_rule == {"R001": 5, "R002": 3, "R003": 2, "R004": 2, "R005": 4}
    assert len(flags) == 16


def test_expected_review_exceptions_counts_match_spec(tmp_path: Path) -> None:
    generate(seed=42, output_dir=tmp_path)
    generate_decisions(seed=42, output_dir=tmp_path)
    exceptions = _read_json(tmp_path / "expected_review_exceptions.json")

    by_type: dict[str, int] = {}
    for exception in exceptions:
        by_type[exception["exception_type"]] = by_type.get(exception["exception_type"], 0) + 1

    assert by_type == {
        "self_review": 1,
        "late": 2,
        "non_response": 3,
        "rubber_stamp": 1,
        "unremediated_revoke": 1,
        "wrong_reviewer": 1,
    }
    rubber_stamp = next(e for e in exceptions if e["exception_type"] == "rubber_stamp")
    # 45 identities x both a directory and an ERP account each = 90 decisions.
    assert rubber_stamp["item_count"] == 90
    assert rubber_stamp["seconds_between_decisions"] < 5


def test_population_counts_are_in_the_right_ballpark(tmp_path: Path) -> None:
    """PLAN.md T1.4: 'about 200' HRIS, 'about 220' directory, 'about 80' ERP."""
    summary = generate(seed=42, output_dir=tmp_path)
    assert 190 <= summary.hris_counts["p1"] <= 210
    assert 200 <= summary.directory_counts["p1"] <= 240
    assert 70 <= summary.erp_counts["p1"] <= 90


def test_revoked_accounts_resolve_in_p2_as_planted(tmp_path: Path) -> None:
    """2 revokes removed by P2 (remediated), 1 still present (unremediated)."""
    generate(seed=42, output_dir=tmp_path)
    p1_directory_ids = {row["guid"] for row in _read_csv(tmp_path / "directory" / "p1.csv")}
    p2_directory_ids = {row["guid"] for row in _read_csv(tmp_path / "directory" / "p2.csv")}
    p1_erp_ids = {row["erp_user_id"] for row in _read_csv(tmp_path / "erp" / "p1_accounts.csv")}
    p2_erp_ids = {row["erp_user_id"] for row in _read_csv(tmp_path / "erp" / "p2_accounts.csv")}

    assert "DIR-9001" in p1_directory_ids and "DIR-9001" not in p2_directory_ids  # remediated
    assert "ERP-9005" in p1_erp_ids and "ERP-9005" not in p2_erp_ids  # remediated
    assert "DIR-9002" in p1_directory_ids and "DIR-9002" in p2_directory_ids  # unremediated


def test_all_emails_end_in_example_com(tmp_path: Path) -> None:
    generate(seed=42, output_dir=tmp_path)
    generate_decisions(seed=42, output_dir=tmp_path)

    email_pattern = re.compile(r"[\w.+-]+@[\w.-]+")
    emails_found = 0
    for row in _read_csv(tmp_path / "decisions_p1.csv"):
        for value in row.values():
            for match in email_pattern.findall(value):
                emails_found += 1
                assert match.endswith("@example.com"), f"non-synthetic email: {match}"

    for ref_file in (REPO_ROOT / "config" / "reference").glob("*.csv"):
        for row in _read_csv(ref_file):
            for value in row.values():
                for match in email_pattern.findall(value):
                    emails_found += 1
                    assert match.endswith("@example.com"), f"non-synthetic email: {match}"

    assert emails_found > 0, "expected at least one email to actually check"


def test_generator_never_reads_the_system_clock() -> None:
    """Static guard for CLAUDE.md rule 4: no wall-clock timestamp may enter
    a generated file. Since every date in the generator comes from
    `synthetic.plan`'s fixed constants, the generator source itself should
    never call the clock -- if it did, output would stop being
    reproducible across days, which the byte-identical test above would
    eventually catch, but this catches it immediately and names the line.
    """
    generator_source = (REPO_ROOT / "src" / "auditintel" / "synthetic" / "generator.py").read_text(
        encoding="utf-8"
    )
    forbidden = ["datetime.now(", "date.today(", "time.time(", "utcnow("]
    for marker in forbidden:
        assert marker not in generator_source, f"generator.py reads the system clock via {marker!r}"


def _read_csv(path: Path) -> list[dict[str, str]]:
    import csv

    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _read_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))
