"""End-to-end control run orchestration: pulls every population, matches,
reconciles, evaluates the rule pack, builds the review population, and
ingests decisions if present -- one control, start to finish, PASSED or
FAILED.

This closes the CLI-wiring gap flagged repeatedly since T1.8: every piece
below (extraction, matching, reconciliation, rules, review population,
decision ingestion) was already built and individually tested; this
module is the first thing that calls them all in sequence. T1.11
(`auditintel verify`) needs an actual run directory to verify against,
which is what makes wiring this now, rather than deferring further, the
right call.

Scope note: for Phase 1, population data always lives under
`data/synthetic/` in the fixed layout `auditintel generate` produces
(`<system>/p1.csv`, except ERP's `p1_accounts.csv`) -- this does not yet
honor a `PopulationConfig.current_path` that points elsewhere. Real API
connectors (Phase 4) will need that; synthetic-only Phase 1 does not.
"""

from __future__ import annotations

import json
from pathlib import Path

from auditintel.connectors import CsvConnector, PullRequest, load_mapping
from auditintel.engine.matching import (
    build_identity_index,
    ensure_no_ambiguous_matches,
    ensure_no_duplicate_identities,
    match_accounts,
    write_match_report_csv,
)
from auditintel.engine.reconcile import ensure_reconciled, reconcile, write_reconciliation_csv
from auditintel.engine.scoping import ExclusionRecord, apply_scoping_filters, write_exclusions_csv
from auditintel.evidence import Manifest, RunContext
from auditintel.model import Account, ControlConfig, Identity, load_control_config
from auditintel.review import build_review_population_for_control, ingest_decisions_for_control
from auditintel.rules import ERP_ROLES_MAPPING_PATH, RULE_PACK_NAME, RULE_PACK_VERSION, evaluate_control


def _resolve_population_file(data_dir: Path, system: str) -> tuple[Path, type]:
    if system == "hris":
        return data_dir / "hris" / "p1.csv", Identity
    if system == "directory":
        return data_dir / "directory" / "p1.csv", Account
    if system == "erp":
        return data_dir / "erp" / "p1_accounts.csv", Account
    raise ValueError(f"unknown population system: {system!r}")


def _read_control_total(data_dir: Path, system: str) -> int:
    """Control totals, like population files, live under `data_dir` in
    the fixed layout the generator produces -- not at
    `population.control_total_path` resolved against `repo_root`, which
    would silently read stale or unrelated data (see the scope note
    above: Phase 1 doesn't yet honor arbitrary per-population paths)."""
    path = data_dir / system / "control_totals.json"
    return json.loads(path.read_text(encoding="utf-8"))["p1"]


def run_control(
    *,
    config_path: Path,
    repo_root: Path,
    runs_dir: Path,
    data_dir: Path | None = None,
    run_id: str | None = None,
) -> Manifest:
    """Run one control end to end. Always returns a `Manifest` -- PASSED
    or FAILED -- and always re-raises the underlying exception on
    failure, so a caller (the CLI) can still exit non-zero, without ever
    losing the evidence already written for the manifest and log.
    """
    config: ControlConfig = load_control_config(config_path)
    data_dir = data_dir or (repo_root / "data" / "synthetic")
    ctx = RunContext.start(
        runs_dir=runs_dir, repo_root=repo_root, control_config=config, config_path=config_path,
        run_id=run_id,
    )

    try:
        identity_index: dict[str, list[Identity]] = {}
        all_match_records = []
        all_excluded: list[ExclusionRecord] = []
        reconciliation_results = []

        for population in config.populations:
            system = population.system
            file_path, record_model = _resolve_population_file(data_dir, system)
            mapping = load_mapping(repo_root / population.mapping)
            pull = CsvConnector().pull(
                PullRequest(
                    system=system, file_path=file_path, mapping=mapping,
                    filters=tuple(population.scoping_filters),
                )
            )
            control_total = _read_control_total(data_dir, system)
            ctx.add_source(pull_result=pull, control_total=control_total, record_model=record_model)

            records = list(pull.records)
            if system == "hris":
                ensure_no_duplicate_identities(records)
                identity_index = build_identity_index(records)
            else:
                all_match_records.extend(match_accounts(system, records, identity_index))

            in_scope, excluded = apply_scoping_filters(system, records, population.scoping_filters)
            all_excluded.extend(excluded)
            reconciliation_results.append(
                reconcile(
                    system=system, control_total=control_total, raw_row_count=pull.raw_row_count,
                    snapshot_row_count=len(records), in_scope_count=len(in_scope),
                    excluded_count=len(excluded), normalized_count=len(in_scope),
                )
            )

        ensure_no_ambiguous_matches(all_match_records)
        for result in reconciliation_results:
            ensure_reconciled(result)

        write_exclusions_csv(ctx.run_dir / "exclusions.csv", all_excluded)
        write_match_report_csv(ctx.run_dir / "match_report.csv", all_match_records)
        write_reconciliation_csv(ctx.run_dir / "reconciliation.csv", reconciliation_results)

        flags = evaluate_control(config, repo_root, data_dir)
        erp_roles_mapping = load_mapping(repo_root / ERP_ROLES_MAPPING_PATH)
        erp_entitlements_p0 = CsvConnector().pull(
            PullRequest(
                system="erp", file_path=data_dir / "erp" / "p0_roles.csv", mapping=erp_roles_mapping
            )
        ).records
        erp_entitlements_p1 = CsvConnector().pull(
            PullRequest(
                system="erp", file_path=data_dir / "erp" / "p1_roles.csv", mapping=erp_roles_mapping
            )
        ).records
        ctx.add_flags(
            flags=flags,
            rule_pack=RULE_PACK_NAME,
            rule_pack_version=RULE_PACK_VERSION,
            erp_entitlements_p0=list(erp_entitlements_p0),
            erp_entitlements_p1=list(erp_entitlements_p1),
        )

        review_items = build_review_population_for_control(config, repo_root, data_dir)
        ctx.add_review_population(items=review_items)

        if (data_dir / "decisions_p1.csv").exists():
            _, coverage, exceptions, remediation = ingest_decisions_for_control(
                config, repo_root, data_dir
            )
            ctx.add_review_ingestion(
                coverage=coverage, exceptions=exceptions, remediation=remediation
            )

        return ctx.finalize(status="PASSED")
    except Exception as exc:
        ctx.finalize(status="FAILED", failure_reason=str(exc))
        raise
