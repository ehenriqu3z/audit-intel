"""Tests for the pluggable rule-pack contract and registry (PLAN.md T2.2).

Done-when criteria covered here:
- `uar_core` flags are unchanged by the port and still match the answer key.
- A misspelled setting (`dormant_dayz`) fails config validation.
- A tiny test-only pack runs end to end with no edits to `engine/`,
  `evidence/` or `review/` (the pack lives entirely in this file).

Plus the contract's fail-closed edges: version mismatch, reference-data
keys that are missing, extra or colliding, duplicate registration, a
settings model that would ignore unknown keys, and a flag attributed to a
rule or version that did not produce it.
"""

from __future__ import annotations

import ast
import copy
import csv
import json
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest
import yaml
from pydantic import BaseModel, ConfigDict, ValidationError

from auditintel.engine.populations import load_control_data
from auditintel.engine.run_control import run_control
from auditintel.evidence.verify import verify_run
from auditintel.model import REVIEW_REFERENCE_DATA, ControlConfig, load_control_config
from auditintel.rules import (
    KNOWN_RULE_PACKS,
    UAR_CORE,
    Flag,
    RulePack,
    RulePackError,
    RulePackInputs,
    build_rule_context,
    evaluate_all,
    evaluate_rules,
    get_rule_pack,
    load_department_entitlement_map,
    load_privileged_catalog,
    load_service_account_register,
    register_rule_pack,
    unregister_rule_pack,
)
from auditintel.synthetic import generate
from tests.conftest import CONFIG_PATH, REPO_ROOT

SRC = REPO_ROOT / "src" / "auditintel"


def _config_dict() -> dict:
    return yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))


# --- A tiny, test-only rule pack -------------------------------------------


class TinySettings(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    account_status: str


@dataclass(frozen=True)
class TinyContext:
    account_status: str
    accounts: list
    register: frozenset[tuple[str, str]]


def _tiny_context(inputs: RulePackInputs) -> TinyContext:
    assert isinstance(inputs.settings, TinySettings)
    return TinyContext(
        account_status=inputs.settings.account_status,
        accounts=inputs.data.accounts,
        register=load_service_account_register(inputs.reference_paths["service_account_register"]),
    )


def _t001_registered_service_account_with_status(context: TinyContext) -> list[Flag]:
    return [
        Flag(
            rule_id="T001",
            rule_version="0.0.1",
            system=account.system,
            account_id=account.account_id,
            identity_id=None,
            inputs={"account_status": account.status, "registered": True},
        )
        for account in context.accounts
        if account.status == context.account_status
        and (account.system, account.account_id) in context.register
    ]


TINY_PACK = RulePack(
    name="test_only_pack",
    version="0.0.1",
    settings_model=TinySettings,
    reference_data=frozenset({"service_account_register"}),
    rules={"T001": _t001_registered_service_account_with_status},
    build_context=_tiny_context,
)


@pytest.fixture
def tiny_pack() -> Iterator[RulePack]:
    register_rule_pack(TINY_PACK)
    try:
        yield TINY_PACK
    finally:
        unregister_rule_pack(TINY_PACK.name)


def _tiny_config_dict() -> dict:
    data = _config_dict()
    data["rule_pack"] = TINY_PACK.name
    data["rule_pack_version"] = TINY_PACK.version
    data["rule_params"] = {"account_status": "active"}
    data["reference_data"] = {
        key: path
        for key, path in data["reference_data"].items()
        if key in REVIEW_REFERENCE_DATA | TINY_PACK.reference_data
    }
    return data


# --- uar_core unchanged ------------------------------------------------------


def test_uar_core_is_registered_and_known_packs_are_derived_from_the_registry(
    tiny_pack: RulePack,
) -> None:
    assert get_rule_pack("uar_core") is UAR_CORE
    assert "test_only_pack" in KNOWN_RULE_PACKS  # derived live, not hand-maintained
    unregister_rule_pack(tiny_pack.name)
    assert sorted(KNOWN_RULE_PACKS) == ["uar_core"]
    register_rule_pack(tiny_pack)  # restore for the fixture's teardown


def test_no_hand_maintained_rule_pack_list_remains_in_the_model() -> None:
    source = (SRC / "model" / "control_config.py").read_text(encoding="utf-8")
    assert "KNOWN_RULE_PACKS" not in source
    assert "uar_core" not in source


def test_uar_core_via_the_contract_equals_the_phase_1_evaluation(tmp_path: Path) -> None:
    """No logic change: the pack path and the direct `evaluate_all` path
    produce identical flags (including `inputs`) on the synthetic data, and
    both equal the answer key."""
    generate(seed=42, output_dir=tmp_path)
    config = load_control_config(CONFIG_PATH)
    data = load_control_data(config, REPO_ROOT, tmp_path)
    via_pack = evaluate_rules(config, REPO_ROOT, data)

    reference = config.reference_data
    direct = evaluate_all(
        build_rule_context(
            as_of_date=config.as_of_date,
            dormant_days=90,
            identities=data.identities,
            accounts=data.accounts,
            match_records=data.match_records,
            entitlements_p1=data.all_entitlements_p1(),
            entitlements_p0=data.all_entitlements_p0(),
            privileged_catalog=load_privileged_catalog(REPO_ROOT / reference["privileged_catalog"]),
            service_register=load_service_account_register(
                REPO_ROOT / reference["service_account_register"]
            ),
            department_entitlement_map=load_department_entitlement_map(
                REPO_ROOT / reference["department_entitlement_map"]
            ),
            entitlement_systems=frozenset({"erp"}),
        )
    )
    assert via_pack == direct

    expected = json.loads((tmp_path / "expected_flags.json").read_text(encoding="utf-8"))
    assert {(f.rule_id, f.system, f.account_id) for f in via_pack} == {
        (e["rule_id"], e["system"], e["account_id"]) for e in expected
    }


def test_rules_pipeline_names_no_pack_and_no_setting() -> None:
    path = SRC / "rules" / "pipeline.py"
    imports = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.ImportFrom) and node.module:
            imports.add(node.module)
        elif isinstance(node, ast.Import):
            imports.update(alias.name for alias in node.names)
    assert "auditintel.rules.uar_core" not in imports
    code = "\n".join(
        line for line in path.read_text(encoding="utf-8").splitlines()
        if not line.lstrip().startswith("#")
    )
    assert "dormant_days" not in code
    assert '"uar_core"' not in code


def test_run_control_takes_pack_name_and_version_from_the_registry() -> None:
    source = (SRC / "engine" / "run_control.py").read_text(encoding="utf-8")
    assert "RULE_PACK_NAME" not in source and "RULE_PACK_VERSION" not in source


# --- Config validation against the pack -------------------------------------


@pytest.mark.parametrize(
    "rule_params",
    [
        {"dormant_dayz": 90},  # misspelled
        {"dormant_days": 90, "dormant_dayz": 90},  # extra unknown setting
        {},  # missing
        {"dormant_days": "90"},  # wrong type (strict)
        {"dormant_days": 0},  # out of range
    ],
)
def test_invalid_uar_core_settings_fail_config_validation(rule_params: dict) -> None:
    data = _config_dict()
    data["rule_params"] = rule_params
    with pytest.raises(ValidationError, match="rule pack uar_core settings are invalid"):
        ControlConfig.model_validate(data)


def test_misspelled_setting_fails_loading_the_config_file(tmp_path: Path) -> None:
    text = CONFIG_PATH.read_text(encoding="utf-8")
    assert "dormant_days: 90" in text
    bad = tmp_path / "bad.yaml"
    bad.write_text(text.replace("dormant_days: 90", "dormant_dayz: 90"), encoding="utf-8")
    with pytest.raises(ValidationError, match="dormant_dayz"):
        load_control_config(bad)


def test_rule_pack_version_mismatch_fails_config_validation() -> None:
    data = _config_dict()
    data["rule_pack_version"] = "1.0.1"
    with pytest.raises(ValidationError, match="does not match rule pack uar_core"):
        ControlConfig.model_validate(data)


def test_missing_reference_data_key_fails_config_validation() -> None:
    data = _config_dict()
    del data["reference_data"]["department_entitlement_map"]
    with pytest.raises(ValidationError, match=r"missing \['department_entitlement_map'\]"):
        ControlConfig.model_validate(data)


def test_missing_review_reference_data_key_fails_config_validation() -> None:
    data = _config_dict()
    del data["reference_data"]["application_owner_map"]
    with pytest.raises(ValidationError, match=r"missing \['application_owner_map'\]"):
        ControlConfig.model_validate(data)


def test_extra_reference_data_key_fails_config_validation() -> None:
    data = copy.deepcopy(_config_dict())
    data["reference_data"]["unused_register"] = "config/reference/unused.csv"
    with pytest.raises(ValidationError, match=r"unexpected \['unused_register'\]"):
        ControlConfig.model_validate(data)


def test_reference_data_files_with_the_same_name_fail_config_validation() -> None:
    data = copy.deepcopy(_config_dict())
    data["reference_data"]["privileged_catalog"] = "elsewhere/service_account_register.csv"
    with pytest.raises(ValidationError, match="file names must be unique"):
        ControlConfig.model_validate(data)


def test_pack_specific_validation_uses_the_named_pack(tiny_pack: RulePack) -> None:
    ControlConfig.model_validate(_tiny_config_dict())
    data = _tiny_config_dict()
    data["rule_params"] = {"dormant_days": 90}  # uar_core's setting, not this pack's
    with pytest.raises(ValidationError, match="rule pack test_only_pack settings are invalid"):
        ControlConfig.model_validate(data)


# --- The contract itself ----------------------------------------------------


def test_a_pack_name_cannot_be_registered_twice() -> None:
    with pytest.raises(ValueError, match="already registered"):
        register_rule_pack(UAR_CORE)


def test_a_settings_model_that_ignores_unknown_keys_is_rejected() -> None:
    class LooseSettings(BaseModel):
        dormant_days: int = 90

    with pytest.raises(RulePackError, match="extra='forbid'"):
        RulePack(
            name="loose", version="1", settings_model=LooseSettings,
            reference_data=frozenset(), rules={"X": lambda _: []}, build_context=lambda _: None,
        )


def test_a_flag_attributed_to_another_version_fails_closed() -> None:
    def wrong_version(_: object) -> list[Flag]:
        return [Flag(rule_id="X001", rule_version="9.9.9", system="s", account_id="a",
                     identity_id=None, inputs={})]

    pack = RulePack(
        name="liar", version="1.0.0", settings_model=TinySettings,
        reference_data=frozenset(), rules={"X001": wrong_version}, build_context=lambda _: None,
    )
    with pytest.raises(RulePackError, match="attributed to X001 9.9.9"):
        pack.evaluate(None)  # type: ignore[arg-type]


# --- A test-only pack, end to end -------------------------------------------


def test_a_test_only_pack_runs_end_to_end(tiny_pack: RulePack, tmp_path: Path) -> None:
    """The pack above is defined only in this test file: no edit to
    `engine/`, `evidence/` or `review/` is needed for the run to use it."""
    data_dir = tmp_path / "data"
    generate(seed=42, output_dir=data_dir)
    config_path = tmp_path / "tiny_control.yaml"
    config_path.write_text(yaml.safe_dump(_tiny_config_dict(), sort_keys=True), encoding="utf-8")

    manifest = run_control(
        config_path=config_path, repo_root=REPO_ROOT, runs_dir=tmp_path / "runs",
        data_dir=data_dir,
    )
    assert manifest.status == "PASSED"
    assert manifest.flags is not None
    flags_evidence = manifest.flags
    assert (flags_evidence.rule_pack, flags_evidence.rule_pack_version) == (
        "test_only_pack",
        "0.0.1",
    )
    assert sorted(manifest.reference_data_sha256) == sorted(
        REVIEW_REFERENCE_DATA | tiny_pack.reference_data
    )

    run_dir = tmp_path / "runs" / manifest.run_id
    with (run_dir / "flags.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    register = load_service_account_register(
        REPO_ROOT / "config" / "reference" / "service_account_register.csv"
    )
    assert rows, "the tiny pack should flag the registered, active service accounts"
    assert manifest.flags.flag_count == len(rows)
    assert {row["rule_id"] for row in rows} == {"T001"}
    assert all((row["system"], row["account_id"]) in register for row in rows)
    # The whole population is still reviewed, flagged or not.
    assert manifest.review_population is not None and manifest.review_population.item_count == 296

    # No independent re-performance exists for this pack, so verify must
    # say so and FAIL rather than pass a run it cannot re-perform.
    result = verify_run(run_dir)
    assert not result.passed
    assert any(
        "no independent re-performance exists for rule pack test_only_pack 0.0.1" in failure
        for failure in result.failures
    )
