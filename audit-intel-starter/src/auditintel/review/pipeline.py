"""Composes the connector, matching, rule and review-population layers
for one control: pulls every population, evaluates the rule pack for
priority flags, and builds the full review population (PLAN.md T1.9),
plus decision ingestion, coverage and remediation against the follow-up
extract (PLAN.md T1.10).
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from auditintel.connectors import CsvConnector, PullRequest, load_mapping
from auditintel.engine import build_identity_index, ensure_no_ambiguous_matches, match_accounts
from auditintel.model import ControlConfig
from auditintel.review.coverage import CoverageRow, ReviewException, build_review_coverage
from auditintel.review.decisions import Decision, load_decisions
from auditintel.review.population import ReviewItem, build_review_population
from auditintel.review.remediation import RemediationRow, build_remediation
from auditintel.review.reviewer import load_application_owner_map
from auditintel.rules.context import enrich_privileged, load_privileged_catalog
from auditintel.rules.pipeline import ERP_ROLES_MAPPING_PATH, evaluate_control


def _pull(repo_root: Path, system: str, file_path: Path, mapping_path: str) -> list:
    mapping = load_mapping(repo_root / mapping_path)
    result = CsvConnector().pull(PullRequest(system=system, file_path=file_path, mapping=mapping))
    return list(result.records)


def build_review_population_for_control(
    config: ControlConfig, repo_root: Path, data_dir: Path
) -> list[ReviewItem]:
    hris_population = next(p for p in config.populations if p.system == "hris")
    directory_population = next(p for p in config.populations if p.system == "directory")
    erp_population = next(p for p in config.populations if p.system == "erp")

    identities = _pull(repo_root, "hris", data_dir / "hris" / "p1.csv", hris_population.mapping)
    identity_index = build_identity_index(identities)
    identities_by_id = {identity.identity_id: identity for identity in identities}

    directory_accounts = _pull(
        repo_root, "directory", data_dir / "directory" / "p1.csv", directory_population.mapping
    )
    erp_accounts = _pull(
        repo_root, "erp", data_dir / "erp" / "p1_accounts.csv", erp_population.mapping
    )
    erp_entitlements_p1 = _pull(
        repo_root, "erp", data_dir / "erp" / "p1_roles.csv", ERP_ROLES_MAPPING_PATH
    )

    match_records = match_accounts(
        "directory", directory_accounts, identity_index
    ) + match_accounts("erp", erp_accounts, identity_index)
    ensure_no_ambiguous_matches(match_records)
    match_by_key = {(m.system, m.account_id): m for m in match_records}

    privileged_catalog = load_privileged_catalog(
        repo_root / config.reference_data.privileged_catalog
    )
    enriched_entitlements = enrich_privileged(erp_entitlements_p1, privileged_catalog)
    entitlements_by_key: dict[tuple[str, str], list] = {}
    for entitlement in enriched_entitlements:
        entitlements_by_key.setdefault((entitlement.system, entitlement.account_id), []).append(
            entitlement
        )

    flags = evaluate_control(config, repo_root, data_dir)
    flags_by_key: dict[tuple[str, str], list[str]] = {}
    for flag in flags:
        flags_by_key.setdefault((flag.system, flag.account_id), []).append(flag.rule_id)

    application_owner_map = load_application_owner_map(
        repo_root / config.reference_data.application_owner_map
    )

    return build_review_population(
        accounts=directory_accounts + erp_accounts,
        match_by_key=match_by_key,
        identities_by_id=identities_by_id,
        entitlements_by_key=entitlements_by_key,
        flags_by_key=flags_by_key,
        application_owner_map=application_owner_map,
    )


def ingest_decisions_for_control(
    config: ControlConfig, repo_root: Path, data_dir: Path
) -> tuple[list[ReviewItem], list[CoverageRow], list[ReviewException], list[RemediationRow]]:
    """Build the review population, ingest the P1 decision file, and
    produce coverage, exceptions and remediation -- end to end for one
    control (PLAN.md T1.10).

    The P2 extract's own pull date isn't tracked anywhere in
    `ControlConfig` yet, so remediation timeliness uses a conservative
    stand-in: one day past the latest possible SLA deadline for any
    decision made within the review window. This never under-calls a
    late remediation, and is itself config-derived (window end + SLA
    days), never a wall-clock read.
    """
    review_items = build_review_population_for_control(config, repo_root, data_dir)

    decisions: list[Decision] = load_decisions(data_dir / "decisions_p1.csv")

    coverage, exceptions = build_review_coverage(
        review_items=review_items,
        decisions=decisions,
        review_window_end=config.review_window_end,
        rubber_stamp_min_items=config.review_thresholds["rubber_stamp_min_items"],
        rubber_stamp_max_median_seconds=config.review_thresholds["rubber_stamp_max_median_seconds"],
    )

    directory_population = next(p for p in config.populations if p.system == "directory")
    erp_population = next(p for p in config.populations if p.system == "erp")
    p2_directory_accounts = _pull(
        repo_root, "directory", data_dir / "directory" / "p2.csv", directory_population.mapping
    )
    p2_erp_accounts = _pull(
        repo_root, "erp", data_dir / "erp" / "p2_accounts.csv", erp_population.mapping
    )
    p2_account_ids_by_system = {
        "directory": {account.account_id for account in p2_directory_accounts},
        "erp": {account.account_id for account in p2_erp_accounts},
    }

    evaluation_date = config.review_window_end + timedelta(days=config.remediation_sla_days + 1)
    remediation = build_remediation(
        review_items=review_items,
        decisions=decisions,
        p2_account_ids_by_system=p2_account_ids_by_system,
        evaluation_date=evaluation_date,
        remediation_sla_days=config.remediation_sla_days,
    )
    exceptions = exceptions + [
        ReviewException(
            "unremediated_revoke",
            {"system": row.system, "account_id": row.account_id, "identity_key": row.identity_id},
        )
        for row in remediation
        if row.status != "remediated"
    ]

    return review_items, coverage, exceptions, remediation
