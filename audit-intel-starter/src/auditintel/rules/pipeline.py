"""Ties the connector (T1.5), matching (T1.7) and rule (T1.8) layers
together: pull every population a control needs, match, and evaluate.

This is the integration point `tests/test_rules.py` uses to prove flags
equal the answer key end to end. It is deliberately *not* yet the full
`auditintel run` pipeline -- it has no scoping-filter exclusion logging,
no reconciliation, and no evidence writing. Those exist already (T1.6,
T1.7) but wiring everything into one CLI command is still open; see
PROGRESS.md's T1.8 entry for that scope note.
"""

from __future__ import annotations

from pathlib import Path

from auditintel.connectors import CsvConnector, PullRequest, load_mapping
from auditintel.engine import (
    build_identity_index,
    ensure_no_ambiguous_matches,
    ensure_no_duplicate_identities,
    match_accounts,
)
from auditintel.model import Account, ControlConfig, Entitlement, Identity
from auditintel.rules.context import (
    build_rule_context,
    load_department_entitlement_map,
    load_privileged_catalog,
    load_service_account_register,
)
from auditintel.rules.flag import Flag
from auditintel.rules.uar_core import evaluate_all

ERP_ROLES_MAPPING_PATH = "config/mappings/erp_roles.yaml"


def _pull(repo_root: Path, system: str, file_path: Path, mapping_path: str) -> list:
    mapping = load_mapping(repo_root / mapping_path)
    result = CsvConnector().pull(PullRequest(system=system, file_path=file_path, mapping=mapping))
    return list(result.records)


def evaluate_control(config: ControlConfig, repo_root: Path, data_dir: Path) -> list[Flag]:
    """Pull P1 (and, for ERP entitlements, P0) data for every population
    in `config`, match accounts to identities, and evaluate the full
    `uar_core` rule pack. Fails closed exactly like the components it
    composes: a duplicate HRIS identity or an ambiguous match raises
    before any rule runs.
    """
    hris_population = next(p for p in config.populations if p.system == "hris")
    directory_population = next(p for p in config.populations if p.system == "directory")
    erp_population = next(p for p in config.populations if p.system == "erp")

    identities: list[Identity] = _pull(
        repo_root, "hris", data_dir / "hris" / "p1.csv", hris_population.mapping
    )
    ensure_no_duplicate_identities(identities)
    identity_index = build_identity_index(identities)

    directory_accounts: list[Account] = _pull(
        repo_root, "directory", data_dir / "directory" / "p1.csv", directory_population.mapping
    )
    erp_accounts: list[Account] = _pull(
        repo_root, "erp", data_dir / "erp" / "p1_accounts.csv", erp_population.mapping
    )
    erp_entitlements_p1: list[Entitlement] = _pull(
        repo_root, "erp", data_dir / "erp" / "p1_roles.csv", ERP_ROLES_MAPPING_PATH
    )
    erp_entitlements_p0: list[Entitlement] = _pull(
        repo_root, "erp", data_dir / "erp" / "p0_roles.csv", ERP_ROLES_MAPPING_PATH
    )

    match_records = match_accounts(
        "directory", directory_accounts, identity_index
    ) + match_accounts("erp", erp_accounts, identity_index)
    ensure_no_ambiguous_matches(match_records)

    privileged_catalog = load_privileged_catalog(
        repo_root / config.reference_data.privileged_catalog
    )
    service_register = load_service_account_register(
        repo_root / config.reference_data.service_account_register
    )
    department_entitlement_map = load_department_entitlement_map(
        repo_root / config.reference_data.department_entitlement_map
    )

    context = build_rule_context(
        as_of_date=config.as_of_date,
        dormant_days=config.rule_params["dormant_days"],
        identities=identities,
        accounts=directory_accounts + erp_accounts,
        match_records=match_records,
        entitlements_p1=erp_entitlements_p1,
        entitlements_p0=erp_entitlements_p0,
        privileged_catalog=privileged_catalog,
        service_register=service_register,
        department_entitlement_map=department_entitlement_map,
    )
    return evaluate_all(context)
