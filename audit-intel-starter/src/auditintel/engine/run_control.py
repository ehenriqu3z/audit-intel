"""End-to-end control run orchestration: one control, start to finish,
PASSED or FAILED.

Every source path, control-total file and entitlement export comes from
the control config, resolved against the run's data root
(`engine.populations`). Nothing here names a system or a file layout
(PLAN.md T1.14.2, finding H-02).

Two kinds of run share this function (PLAN.md T1.14.1, finding H-01):

- **Prepare** (`decisions_path=None`; `auditintel run` and
  `auditintel review prepare`): extraction, reconciliation, rules, the
  review population, and one packet per reviewer. Every packet row
  cites the review population's SHA-256.
- **Ingest** (`decisions_path` given; `auditintel review ingest`): all of
  the above from the same inputs, then the decision file is copied into
  the run and accepted **only** if every row cites the SHA-256 of the
  review population this run rebuilt. A decision file made against any
  other population (changed sources, scope, rules or reference data)
  fails the run closed instead of being matched on account keys.

A decision file is never picked up implicitly from the data directory.
"""

from __future__ import annotations

from pathlib import Path

from auditintel.engine.matching import write_match_report_csv
from auditintel.engine.populations import (
    LoadedPopulation,
    assemble_control_data,
    load_follow_up_accounts,
    load_populations,
    resolve_data_path,
)
from auditintel.engine.reconcile import write_reconciliation_csv
from auditintel.engine.scoping import write_exclusions_csv
from auditintel.evidence import INPUTS_DIR, Manifest, RunContext
from auditintel.model import Account, ControlConfig, load_control_config
from auditintel.review import (
    build_review_population_from,
    ensure_decisions_bound,
    ingest_decisions,
    load_decisions,
)
from auditintel.rules import evaluate_rules, get_rule_pack

DECISIONS_INPUT = "decisions.csv"
CONTROL_TOTALS_INPUT_DIR = "control_totals"


def _copy_control_totals(ctx: RunContext, config: ControlConfig, data_dir: Path) -> None:
    """Copy each population's control-total file into the run before any
    population is read (finding M-02): the independent completeness
    source is retained even if the run later fails."""
    copied: set[str] = set()
    for population in config.populations:
        if population.control_total_path in copied:
            continue
        ctx.add_input_file(
            source=resolve_data_path(data_dir, population.control_total_path),
            name=f"{CONTROL_TOTALS_INPUT_DIR}/{population.control_total_path}",
        )
        copied.add(population.control_total_path)


def _snapshot(ctx: RunContext, population: LoadedPopulation) -> None:
    ctx.add_source(
        pull_result=population.pull,
        control_total=population.control_total,
        record_model=population.record_model,
        source_path=population.source_path,
        control_total_file=(
            f"{INPUTS_DIR}/{CONTROL_TOTALS_INPUT_DIR}/{population.config.control_total_path}"
        ),
        control_total_key=population.config.control_total_key,
    )


def run_control(
    *,
    config_path: Path,
    repo_root: Path,
    runs_dir: Path,
    data_dir: Path | None = None,
    run_id: str | None = None,
    decisions_path: Path | None = None,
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
        ctx.check_reference_data()
        _copy_control_totals(ctx, config, data_dir)

        populations = load_populations(config, repo_root, data_dir)
        for population in populations:
            _snapshot(ctx, population)
        data = assemble_control_data(config, repo_root, data_dir, populations)

        write_exclusions_csv(
            ctx.run_dir / "exclusions.csv", [e for p in populations for e in p.excluded]
        )
        write_match_report_csv(ctx.run_dir / "match_report.csv", data.match_records)
        write_reconciliation_csv(
            ctx.run_dir / "reconciliation.csv", [p.reconciliation for p in populations]
        )

        flags = evaluate_rules(config, repo_root, data)
        pack = get_rule_pack(config.rule_pack)
        ctx.add_flags(
            flags=flags,
            rule_pack=pack.name,
            rule_pack_version=pack.version,
            entitlements_p0=data.entitlements_p0,
            entitlements_p1=data.entitlements_p1,
        )

        review_items = build_review_population_from(config, repo_root, data, flags)
        ctx.add_review_population(items=review_items)

        if decisions_path is not None:
            # Copy first, so a rejected decision file is itself retained as
            # evidence of what was rejected.
            ctx.add_input_file(source=decisions_path, name=DECISIONS_INPUT)
            copied = ctx.run_dir / INPUTS_DIR / DECISIONS_INPUT
            population_sha256 = ctx.review_population_evidence.review_population_csv_sha256
            ensure_decisions_bound(copied, population_sha256)
            ctx.run_log.log("bind_decisions", "PASSED", review_population_sha256=population_sha256)

            follow_up = load_follow_up_accounts(config, repo_root, data_dir)
            for system in sorted(follow_up):
                ctx.add_follow_up_snapshot(
                    system=system, records=list(follow_up[system]), record_model=Account
                )
            coverage, exceptions, remediation = ingest_decisions(
                config, review_items, load_decisions(copied, config.decision_outcomes()), follow_up
            )
            ctx.add_review_ingestion(
                coverage=coverage, exceptions=exceptions, remediation=remediation,
                decisions_bound_to=population_sha256,
            )

        return ctx.finalize(status="PASSED")
    except Exception as exc:
        ctx.finalize(status="FAILED", failure_reason=str(exc))
        raise
