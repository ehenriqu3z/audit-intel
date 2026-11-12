"""Tests for the client customization layer (PLAN.md T2.3).

Phase 2 exit tests covered here:

1. A client-variant config (different decision labels, business-unit
   reviewer routing, an overridden threshold, a disabled rule with
   rationale) runs `review prepare`, `review ingest`, `verify` and
   `package` end to end.
2. DuckDB re-performance agrees under the variant config (the standard
   config's answer-key and re-performance tests are unchanged, in
   `test_rules_integration.py`, `test_reperform.py` and `test_verify.py`).
3. Every customization appears in the manifest and the evidence index.
4. Faults fail closed: an unknown rule setting, a rule disabled without
   rationale, a decision label not in the configured list, and a routing
   field value missing from the owner map.

Plus the task's own done-when: no decision label or routing field literal
remains in `review/` (a static test).
"""

from __future__ import annotations

import ast
import csv
import json
import shutil
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml
from pydantic import ValidationError

from auditintel.engine.run_control import run_control
from auditintel.evidence.package import build_package
from auditintel.evidence.verify import verify_run
from auditintel.model import ROUTING_FIELDS, ControlConfig, load_control_config
from auditintel.synthetic import generate, simulate_packet_decisions
from tests.conftest import CONFIG_PATH, REPO_ROOT

VARIANT_PATH = REPO_ROOT / "config" / "controls" / "uar_client_variant.yaml"
REVIEW_SRC = REPO_ROOT / "src" / "auditintel" / "review"
BU_OWNERS = REPO_ROOT / "config" / "reference" / "business_unit_owner_map.csv"


def _variant_dict() -> dict:
    return yaml.safe_load(VARIANT_PATH.read_text(encoding="utf-8"))


def _read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


@dataclass(frozen=True)
class VariantRun:
    data_dir: Path
    runs_dir: Path
    prepare_run: Path
    ingest_run: Path
    decisions_path: Path
    package_dir: Path


@pytest.fixture(scope="module")
def variant(tmp_path_factory: pytest.TempPathFactory) -> VariantRun:
    """Exit test 1, the CLI's path in-process: prepare, simulated reviewers
    answer the packets, ingest, verify (inside `build_package`), package."""
    root = tmp_path_factory.mktemp("client_variant")
    data_dir, runs_dir = root / "data", root / "runs"
    generate(seed=42, output_dir=data_dir)
    prepared = run_control(
        config_path=VARIANT_PATH, repo_root=REPO_ROOT, runs_dir=runs_dir, data_dir=data_dir
    )
    assert prepared.status == "PASSED"
    decisions_path = root / "decisions_variant.csv"
    simulate_packet_decisions(runs_dir / prepared.run_id, decisions_path)
    ingested = run_control(
        config_path=VARIANT_PATH, repo_root=REPO_ROOT, runs_dir=runs_dir, data_dir=data_dir,
        decisions_path=decisions_path,
    )
    assert ingested.status == "PASSED" and ingested.review_ingestion is not None
    package = build_package(runs_dir / ingested.run_id, root / "packages")
    return VariantRun(
        data_dir=data_dir, runs_dir=runs_dir, prepare_run=runs_dir / prepared.run_id,
        ingest_run=runs_dir / ingested.run_id, decisions_path=decisions_path,
        package_dir=package.package_dir,
    )


# --- Exit tests 1 and 2: end to end, re-performance agrees -------------------


def test_variant_config_differs_from_standard_in_config_only() -> None:
    variant, standard = _variant_dict(), yaml.safe_load(CONFIG_PATH.read_text("utf-8"))
    assert variant["rule_pack"] == standard["rule_pack"]
    assert variant["populations"] == standard["populations"] or all(
        v["current_path"] == s["current_path"]
        for v, s in zip(variant["populations"], standard["populations"], strict=True)
    )
    load_control_config(VARIANT_PATH)  # validates


def test_variant_ingest_run_verifies_with_reperformance(variant: VariantRun) -> None:
    result = verify_run(variant.ingest_run)
    assert result.passed, result.report()
    checks = " | ".join(result.checks_run)
    assert "rules R001, R002, R003, R004)" in checks  # R005 disabled, not re-performed
    assert "reviewer routing" in checks
    assert "customization matches the copied config" in checks
    assert "coverage rows" in checks


def test_variant_prepare_run_verifies(variant: VariantRun) -> None:
    result = verify_run(variant.prepare_run)
    assert result.passed, result.report()


def test_disabled_rule_produces_no_flags(variant: VariantRun) -> None:
    rule_ids = {row["rule_id"] for row in _read_csv(variant.ingest_run / "flags.csv")}
    assert "R005" not in rule_ids
    assert {"R001", "R002", "R003", "R004"} <= rule_ids


def test_overridden_threshold_is_the_one_applied(variant: VariantRun) -> None:
    r003 = [r for r in _read_csv(variant.ingest_run / "flags.csv") if r["rule_id"] == "R003"]
    assert r003
    assert all('"dormant_days_threshold": 60' in r["inputs_json"] for r in r003)


def test_standard_accounts_route_to_the_business_unit_owner(variant: VariantRun) -> None:
    owners = {row["owner_email"] for row in _read_csv(BU_OWNERS)}
    population = _read_csv(variant.ingest_run / "review_population.csv")
    standard = [
        r for r in population
        if r["identity_id"] and r["is_privileged"] == "False" and r["account_type"] != "service"
    ]
    assert standard
    assert all(r["assigned_reviewer"] in owners for r in standard)
    privileged = [r for r in population if r["is_privileged"] == "True"]
    assert privileged and all(r["assigned_reviewer"].startswith("app-owner-") for r in privileged)


def test_client_labels_drive_remediation(variant: VariantRun) -> None:
    decisions = {
        (r["system"], r["account_id"]): r["decision"] for r in _read_csv(variant.decisions_path)
    }
    remediation = _read_csv(variant.ingest_run / "remediation.csv")
    assert remediation
    assert {decisions[(r["system"], r["account_id"])] for r in remediation} == {"Remove access"}
    coverage = _read_csv(variant.ingest_run / "review_coverage.csv")
    assert {r["decision"] for r in coverage} <= {"Approve", "Remove access", "Change access"}


# --- Exit test 3: every customization in the manifest and evidence index -----


def test_manifest_records_every_customization(variant: VariantRun) -> None:
    manifest = json.loads((variant.ingest_run / "manifest.json").read_text(encoding="utf-8"))
    custom = manifest["customization"]
    assert custom["rule_settings"] == {"dormant_days": 60}
    assert custom["rule_overrides"] == {"R003": {"dormant_days": 60}}
    assert custom["rules_enabled"] == ["R001", "R002", "R003", "R004"]
    assert [d["rule_id"] for d in custom["rules_disabled"]] == ["R005"]
    assert "access-request control" in custom["rules_disabled"][0]["rationale"]
    assert custom["decision_labels"] == [
        {"label": "Approve", "outcome": "keep"},
        {"label": "Remove access", "outcome": "remove"},
        {"label": "Change access", "outcome": "change"},
    ]
    assert [s["strategy"] for s in custom["reviewer_routing"]] == [
        "application_owner", "field_owner", "manager", "escalation",
    ]
    assert custom["reviewer_routing"][1]["field"] == "department"


def test_evidence_index_lists_every_customization(variant: VariantRun) -> None:
    index = (variant.package_dir / "EVIDENCE_INDEX.md").read_text(encoding="utf-8")
    section = index[index.index("## Client customization") : index.index("## Artifacts")]
    for expected in (
        "Rules run: R001, R002, R003, R004",
        "`dormant_days` = 60",
        "Per-rule override: R003",
        "**R005**: The client provisions",
        "`Remove access` = remove",
        "field_owner (department via business_unit_owner_map)",
    ):
        assert expected in section, expected


def test_tampered_customization_record_fails_verify(variant: VariantRun, tmp_path: Path) -> None:
    """`manifest.json` is not in its own artifact map, so its customization
    record is checked against the copied config instead."""
    copy = tmp_path / variant.ingest_run.name
    shutil.copytree(variant.ingest_run, copy)
    path = copy / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    manifest["customization"]["rules_disabled"] = []
    path.write_text(json.dumps(manifest), encoding="utf-8")
    result = verify_run(copy)
    assert not result.passed
    assert any("customization.rules_disabled" in f for f in result.failures)


def test_disabled_rule_flags_injected_into_evidence_fail_verify(
    variant: VariantRun, tmp_path: Path
) -> None:
    """If the copied config re-enabled R005 after the fact, re-performance
    would run R005 and disagree with flags.csv (and the hash check fails)."""
    copy = tmp_path / variant.ingest_run.name
    shutil.copytree(variant.ingest_run, copy)
    config_path = copy / "inputs" / "control_config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    del config["rules"]["R005"]
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    result = verify_run(copy)
    assert not result.passed


@pytest.mark.parametrize("key", ["decision_labels", "reviewer_routing"])
def test_reperformance_never_falls_back_to_phase1_behaviour_for_a_v3_run(
    variant: VariantRun, tmp_path: Path, key: str
) -> None:
    """The Phase 1 vocabulary and routing are re-performed only for runs
    whose manifest predates customization (schema 1 or 2)."""
    copy = tmp_path / variant.ingest_run.name
    shutil.copytree(variant.ingest_run, copy)
    config_path = copy / "inputs" / "control_config.yaml"
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    del config[key]
    config_path.write_text(yaml.safe_dump(config), encoding="utf-8")
    result = verify_run(copy)
    assert not result.passed
    expected = f"no '{key}', which manifest schema version 3 requires"
    assert any(expected in f for f in result.failures)


# --- Exit test 4: faults fail closed ------------------------------------------


@pytest.mark.parametrize(
    ("rules", "match"),
    [
        ({"R003": {"params": {"dormant_dayz": 60}}}, "'dormant_dayz' is not a setting of rule"),
        ({"R001": {"params": {"dormant_days": 60}}}, "not a setting of rule R001"),
        ({"R099": {"enabled": False, "rationale": "x"}}, r"no rule\(s\) \['R099'\]"),
        ({"R003": {"enabled": True, "threshold": 60}}, "Extra inputs are not permitted"),
        ({"R003": {"params": {"dormant_days": "60"}}}, "dormant_days"),
    ],
)
def test_unknown_rule_setting_fails_config(rules: dict, match: str) -> None:
    data = _variant_dict()
    data["rules"] = rules
    data["rule_params"] = {"dormant_days": 90} if "R003" not in rules else {}
    with pytest.raises(ValidationError, match=match):
        ControlConfig.model_validate(data)


def test_setting_given_pack_wide_and_per_rule_fails_config() -> None:
    data = _variant_dict()
    data["rule_params"] = {"dormant_days": 90}
    with pytest.raises(ValidationError, match="both in rule_params and under rule R003"):
        ControlConfig.model_validate(data)


@pytest.mark.parametrize("rationale", [None, "", "   "])
def test_rule_disabled_without_rationale_fails_config(rationale: str | None) -> None:
    data = _variant_dict()
    data["rules"]["R005"] = {"enabled": False, "rationale": rationale}
    with pytest.raises(ValidationError, match="disabled rule needs a non-blank rationale"):
        ControlConfig.model_validate(data)


def test_disabled_rule_with_params_fails_config() -> None:
    data = _variant_dict()
    data["rules"]["R003"] = {"enabled": False, "rationale": "x", "params": {"dormant_days": 1}}
    with pytest.raises(ValidationError, match="disabled rule cannot set params"):
        ControlConfig.model_validate(data)


def test_disabling_every_rule_fails_config() -> None:
    data = _variant_dict()
    data["rule_params"] = {"dormant_days": 90}
    data["rules"] = {
        rule_id: {"enabled": False, "rationale": "x"}
        for rule_id in ("R001", "R002", "R003", "R004", "R005")
    }
    with pytest.raises(ValidationError, match="every rule is disabled"):
        ControlConfig.model_validate(data)


def test_decision_label_not_in_configured_list_fails_ingest(
    variant: VariantRun, tmp_path: Path
) -> None:
    """A standard-vocabulary `retain` is not one of this client's labels."""
    rows = _read_csv(variant.decisions_path)
    rows[0]["decision"] = "retain"
    bad = tmp_path / "decisions_bad_label.csv"
    with bad.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    with pytest.raises(ValueError, match="unrecognized decision 'retain'"):
        run_control(
            config_path=VARIANT_PATH, repo_root=REPO_ROOT, runs_dir=tmp_path / "runs",
            data_dir=variant.data_dir, decisions_path=bad,
        )
    (failed,) = (tmp_path / "runs").iterdir()
    manifest = json.loads((failed / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "FAILED"
    assert "unrecognized decision 'retain'" in manifest["failure_reason"]


def test_routing_field_value_missing_from_owner_map_fails_run(
    variant: VariantRun, tmp_path: Path
) -> None:
    owner_map = tmp_path / "bu_owners_without_hr.csv"
    lines = BU_OWNERS.read_text(encoding="utf-8").splitlines()
    owner_map.write_text(
        "\n".join(line for line in lines if not line.startswith("HR,")) + "\n", encoding="utf-8"
    )
    shutil.copyfile(
        BU_OWNERS.with_suffix(".meta.yaml"), tmp_path / "bu_owners_without_hr.meta.yaml"
    )
    data = _variant_dict()
    data["reference_data"]["business_unit_owner_map"] = str(owner_map)
    config_path = tmp_path / "variant_missing_hr.yaml"
    config_path.write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    with pytest.raises(ValueError, match="value 'HR' .* is missing from owner map"):
        run_control(
            config_path=config_path, repo_root=REPO_ROOT, runs_dir=tmp_path / "runs",
            data_dir=variant.data_dir,
        )
    (failed,) = (tmp_path / "runs").iterdir()
    manifest = json.loads((failed / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "FAILED"


@pytest.mark.parametrize(
    ("routing", "match"),
    [
        ([{"strategy": "manager"}, {"strategy": "escalation"}], "start with application_owner"),
        ([{"strategy": "application_owner"}, {"strategy": "manager"}], "must end with escalation"),
        (
            [{"strategy": "application_owner"}, {"strategy": "manager"},
             {"strategy": "manager"}, {"strategy": "escalation"}],
            "repeats a step",
        ),
        (
            [{"strategy": "application_owner"},
             {"strategy": "field_owner", "field": "cost_center", "reference": "x"},
             {"strategy": "escalation"}],
            "'cost_center' is not an identity attribute",
        ),
        (
            [{"strategy": "application_owner"}, {"strategy": "field_owner", "field": "department"},
             {"strategy": "escalation"}],
            "needs both field and reference",
        ),
        (
            [{"strategy": "application_owner"}, {"strategy": "manager", "field": "department"},
             {"strategy": "escalation"}],
            "takes no field or reference",
        ),
    ],
)
def test_invalid_routing_fails_config(routing: list, match: str) -> None:
    data = _variant_dict()
    data["reviewer_routing"] = routing
    with pytest.raises(ValidationError, match=match):
        ControlConfig.model_validate(data)


def test_routing_owner_map_must_be_listed_in_reference_data() -> None:
    data = _variant_dict()
    del data["reference_data"]["business_unit_owner_map"]
    with pytest.raises(ValidationError, match=r"missing \['business_unit_owner_map'\]"):
        ControlConfig.model_validate(data)


@pytest.mark.parametrize(
    ("labels", "match"),
    [
        (
            [{"label": "Approve", "outcome": "keep"}, {"label": "approve", "outcome": "remove"}],
            "must be unique",
        ),
        ([{"label": "Approve", "outcome": "keep"}], r"no label to outcome\(s\) \['remove'\]"),
        ([{"label": "Approve", "outcome": "approve"}], "outcome"),
        ([{"label": " Approve", "outcome": "keep"}], "no edge spaces"),
        ([], "at least 1"),
    ],
)
def test_invalid_decision_labels_fail_config(labels: list, match: str) -> None:
    data = _variant_dict()
    data["decision_labels"] = labels
    with pytest.raises(ValidationError, match=match):
        ControlConfig.model_validate(data)


@pytest.mark.parametrize("key", ["decision_labels", "reviewer_routing"])
def test_labels_and_routing_are_required(key: str) -> None:
    """No built-in vocabulary or routing to fall back on (CLAUDE.md rule 6)."""
    data = _variant_dict()
    del data[key]
    with pytest.raises(ValidationError, match=key):
        ControlConfig.model_validate(data)


# --- Static: no label or routing-field literal in review/ ---------------------

FORBIDDEN_REVIEW_LITERALS = frozenset({"retain", "revoke", "modify"}) | ROUTING_FIELDS
"""The Phase 1 decision labels, and every identity attribute a routing step
could name. Wording and routing are config; `review/` names neither."""


def _string_literals(tree: ast.AST) -> list[str]:
    """Every string constant that is not a docstring. A bare string
    statement (module, class, function or attribute docstring) is prose,
    not logic, so it is skipped."""
    docstrings = set()
    for node in ast.walk(tree):
        for field in ("body", "orelse", "finalbody"):
            statements = getattr(node, field, None)
            if not isinstance(statements, list):  # e.g. a lambda's body is one expression
                continue
            for stmt in statements:
                if isinstance(stmt, ast.Expr) and isinstance(stmt.value, ast.Constant):
                    docstrings.add(id(stmt.value))
    return [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
        and id(node) not in docstrings
    ]


def test_no_decision_label_or_routing_field_literal_in_review() -> None:
    files = sorted(REVIEW_SRC.glob("*.py"))
    assert files
    offenders = {
        f"{path.name}: {literal!r}"
        for path in files
        for literal in _string_literals(ast.parse(path.read_text(encoding="utf-8")))
        if literal.strip().lower() in FORBIDDEN_REVIEW_LITERALS
    }
    assert not offenders, sorted(offenders)


def test_static_scan_would_catch_a_label_literal() -> None:
    """Guards the scanner itself: a hard-coded label is found, a docstring is not."""
    tree = ast.parse('"""Mentions revoke."""\nif x == "revoke":\n    pass\n')
    assert _string_literals(tree) == ["revoke"]
