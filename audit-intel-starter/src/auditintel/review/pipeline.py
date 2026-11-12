"""Build the review population and ingest decisions for one control.

The run-level functions take data the run has already loaded and
reconciled (`ControlData`) and the flags it already evaluated, so the
review population is built from exactly the records in the evidence
(PLAN.md T1.14.2). The `*_for_control(config, repo_root, data_dir)`
functions are conveniences for tests and ad hoc use that load first.

Binding decisions to the population they were made against (finding
H-01) is enforced by the run (`engine.run_control`), via
`review.decisions.ensure_decisions_bound`. These functions compute
coverage for whatever decisions they are given.
"""

from __future__ import annotations

from datetime import timedelta
from pathlib import Path

from auditintel.engine.populations import (
    ControlData,
    load_control_data,
    load_follow_up_accounts,
)
from auditintel.model import Account, ControlConfig
from auditintel.review.coverage import CoverageRow, ReviewException, build_review_coverage
from auditintel.review.decisions import Decision, load_decisions
from auditintel.review.population import ReviewItem, build_review_population
from auditintel.review.remediation import RemediationRow, build_remediation
from auditintel.review.reviewer import load_application_owner_map, load_field_owner_map
from auditintel.rules import Flag, evaluate_rules
from auditintel.rules.context import enrich_privileged, load_privileged_catalog


def build_review_population_from(
    config: ControlConfig, repo_root: Path, data: ControlData, flags: list[Flag]
) -> list[ReviewItem]:
    """Every in-scope account, with its reviewer and any flags attached as
    priority only (never as a filter)."""
    identities_by_id = {identity.identity_id: identity for identity in data.identities}
    match_by_key = {(m.system, m.account_id): m for m in data.match_records}

    privileged_catalog = load_privileged_catalog(
        repo_root / config.reference_data["privileged_catalog"]
    )
    entitlements_by_key: dict[tuple[str, str], list] = {}
    for entitlement in enrich_privileged(data.all_entitlements_p1(), privileged_catalog):
        entitlements_by_key.setdefault((entitlement.system, entitlement.account_id), []).append(
            entitlement
        )

    flags_by_key: dict[tuple[str, str], list[str]] = {}
    for flag in flags:
        flags_by_key.setdefault((flag.system, flag.account_id), []).append(flag.rule_id)

    return build_review_population(
        accounts=data.accounts,
        match_by_key=match_by_key,
        identities_by_id=identities_by_id,
        entitlements_by_key=entitlements_by_key,
        flags_by_key=flags_by_key,
        routing=config.reviewer_routing,
        application_owner_map=load_application_owner_map(
            repo_root / config.reference_data["application_owner_map"]
        ),
        escalation_reviewer=config.escalation_reviewer,
        field_owner_maps={
            key: load_field_owner_map(repo_root / config.reference_data[key])
            for key in sorted(config.routing_references())
        },
    )


def build_review_population_for_control(
    config: ControlConfig, repo_root: Path, data_dir: Path
) -> list[ReviewItem]:
    data = load_control_data(config, repo_root, data_dir)
    return build_review_population_from(
        config, repo_root, data, evaluate_rules(config, repo_root, data)
    )


def ingest_decisions(
    config: ControlConfig,
    review_items: list[ReviewItem],
    decisions: list[Decision],
    follow_up_accounts: dict[str, list[Account]],
) -> tuple[list[CoverageRow], list[ReviewException], list[RemediationRow]]:
    """Coverage, review exceptions and remediation for one decision set.

    The P2 extract's own pull date isn't tracked in `ControlConfig` yet, so
    remediation timeliness uses a conservative stand-in: one day past the
    latest possible SLA deadline for any decision made within the review
    window (AUDIT_REVIEW.md L-01). This never under-calls a late
    remediation, and is config-derived, never a wall-clock read.
    """
    coverage, exceptions = build_review_coverage(
        review_items=review_items,
        decisions=decisions,
        review_window_end=config.review_window_end,
        rubber_stamp_min_items=config.review_thresholds["rubber_stamp_min_items"],
        rubber_stamp_max_median_seconds=config.review_thresholds["rubber_stamp_max_median_seconds"],
    )
    evaluation_date = config.review_window_end + timedelta(days=config.remediation_sla_days + 1)
    remediation = build_remediation(
        review_items=review_items,
        decisions=decisions,
        p2_account_ids_by_system={
            system: {account.account_id for account in accounts}
            for system, accounts in follow_up_accounts.items()
        },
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
    return coverage, exceptions, remediation


def ingest_decisions_for_control(
    config: ControlConfig, repo_root: Path, data_dir: Path, decisions_path: Path | None = None
) -> tuple[list[ReviewItem], list[CoverageRow], list[ReviewException], list[RemediationRow]]:
    """Load, build the population, and ingest `decisions_path` (default
    `data_dir/decisions_p1.csv`), end to end for one control."""
    review_items = build_review_population_for_control(config, repo_root, data_dir)
    decisions = load_decisions(
        decisions_path or data_dir / "decisions_p1.csv", config.decision_outcomes()
    )
    coverage, exceptions, remediation = ingest_decisions(
        config, review_items, decisions, load_follow_up_accounts(config, repo_root, data_dir)
    )
    return review_items, coverage, exceptions, remediation
