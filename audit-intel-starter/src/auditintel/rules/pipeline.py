"""Evaluate a control's rule pack over its loaded, reconciled data.

`evaluate_rules` is what a run calls: it takes the `ControlData` the run
already pulled, scoped, reconciled and snapshotted
(`engine.populations.load_control_data`), so the flags are computed from
exactly the records in the evidence (PLAN.md T1.14.2, findings H-02 and
L-05). `evaluate_control` is a convenience for tests and ad hoc use that
loads the data itself first.

The pack is looked up by the name in the control config (PLAN.md T2.2).
This module knows no pack and no setting by name: settings are validated
by the pack's own settings model, and the pack receives only the
reference-data paths it declared.
"""

from __future__ import annotations

from pathlib import Path

from auditintel.engine.populations import ControlData, load_control_data
from auditintel.model import ControlConfig
from auditintel.rules.flag import Flag
from auditintel.rules.pack import RulePackInputs
from auditintel.rules.registry import get_rule_pack


def evaluate_rules(config: ControlConfig, repo_root: Path, data: ControlData) -> list[Flag]:
    """Evaluate the control config's rule pack over `data`."""
    pack = get_rule_pack(config.rule_pack)
    disabled = frozenset(config.disabled_rules())
    inputs = RulePackInputs(
        as_of_date=config.as_of_date,
        settings=pack.resolve_settings(
            config.rule_params, config.rule_overrides(), disabled=disabled
        ),
        data=data,
        reference_paths={
            key: repo_root / config.reference_data[key] for key in sorted(pack.reference_data)
        },
        entitlement_systems=frozenset(
            p.system for p in config.populations if p.entitlements is not None
        ),
    )
    return pack.evaluate(inputs, disabled=disabled)


def evaluate_control(config: ControlConfig, repo_root: Path, data_dir: Path) -> list[Flag]:
    """Load every population in `config` from `data_dir`, then evaluate.
    Fails closed exactly like `load_control_data`."""
    return evaluate_rules(config, repo_root, load_control_data(config, repo_root, data_dir))
