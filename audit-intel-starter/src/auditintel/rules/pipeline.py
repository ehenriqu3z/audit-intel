"""Evaluate the rule pack over one control's loaded, reconciled data.

`evaluate_rules` is what a run calls: it takes the `ControlData` the run
already pulled, scoped, reconciled and snapshotted
(`engine.populations.load_control_data`), so the flags are computed from
exactly the records in the evidence (PLAN.md T1.14.2, findings H-02 and
L-05). `evaluate_control` is a convenience for tests and ad hoc use that
loads the data itself first.
"""

from __future__ import annotations

from pathlib import Path

from auditintel.engine.populations import ControlData, load_control_data
from auditintel.model import ControlConfig
from auditintel.rules.context import (
    build_rule_context,
    load_department_entitlement_map,
    load_privileged_catalog,
    load_service_account_register,
)
from auditintel.rules.flag import Flag
from auditintel.rules.uar_core import evaluate_all


def evaluate_rules(config: ControlConfig, repo_root: Path, data: ControlData) -> list[Flag]:
    """Evaluate the full `uar_core` rule pack over `data`."""
    reference = config.reference_data
    context = build_rule_context(
        as_of_date=config.as_of_date,
        dormant_days=config.rule_params["dormant_days"],
        identities=data.identities,
        accounts=data.accounts,
        match_records=data.match_records,
        entitlements_p1=data.all_entitlements_p1(),
        entitlements_p0=data.all_entitlements_p0(),
        privileged_catalog=load_privileged_catalog(repo_root / reference.privileged_catalog),
        service_register=load_service_account_register(
            repo_root / reference.service_account_register
        ),
        department_entitlement_map=load_department_entitlement_map(
            repo_root / reference.department_entitlement_map
        ),
        entitlement_systems=frozenset(
            p.system for p in config.populations if p.entitlements is not None
        ),
    )
    return evaluate_all(context)


def evaluate_control(config: ControlConfig, repo_root: Path, data_dir: Path) -> list[Flag]:
    """Load every population in `config` from `data_dir`, then evaluate.
    Fails closed exactly like `load_control_data`."""
    return evaluate_rules(config, repo_root, load_control_data(config, repo_root, data_dir))
