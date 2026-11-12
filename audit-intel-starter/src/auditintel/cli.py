"""Command-line entry point for the Audit Intelligence Engine.

The commands mirror the control lifecycle an external auditor would
expect to re-perform: generate synthetic evidence, run the engine
(`run` / `review prepare`), ingest human review decisions bound to the
population they were made against (`review ingest`), independently verify
the evidence, and package it.

Design rule: this CLI only orchestrates. It must never contain rule logic,
hashing logic or review logic itself -- those live in their own modules so
they stay independently testable and re-performable.
"""

from __future__ import annotations

import json
from pathlib import Path

import typer

from auditintel.engine.run_control import run_control
from auditintel.evidence.package import PackageError, build_package
from auditintel.evidence.verify import verify_run
from auditintel.synthetic import generate as generate_population
from auditintel.synthetic import generate_decisions as generate_decisions_impl
from auditintel.synthetic import simulate_packet_decisions

REPO_ROOT = Path(__file__).resolve().parents[2]

app = typer.Typer(
    name="auditintel",
    help="Audit-grade, system-agnostic ITGC testing engine.",
    no_args_is_help=True,
)

generate_app = typer.Typer(
    help="Generate synthetic population, control-total and answer-key data.",
    invoke_without_command=True,
)
app.add_typer(generate_app, name="generate")

review_app = typer.Typer(
    help="Prepare reviewer packets, or ingest decisions bound to a review population.",
    no_args_is_help=True,
)
app.add_typer(review_app, name="review")

DATA_DIR_OPTION = typer.Option(
    None, "--data-dir", help="Data root the config's population paths resolve against "
    "(default: data/synthetic)."
)


@generate_app.callback(invoke_without_command=True)
def generate_population_cmd(
    ctx: typer.Context,
    seed: int | None = typer.Option(
        None, "--seed", help="Random seed for the synthetic generator."
    ),
) -> None:
    """Generate the P0/P1/P2 HRIS, directory and ERP population, control
    totals and `expected_flags.json` (PLAN.md T1.4)."""
    if ctx.invoked_subcommand is not None:
        return  # --seed belongs to the subcommand (e.g. 'decisions') instead
    if seed is None:
        raise typer.BadParameter("--seed is required")
    summary = generate_population(seed=seed)
    typer.echo(f"Generated synthetic population for seed {seed} at {summary.output_dir}")
    typer.echo(f"  hris: {summary.hris_counts}")
    typer.echo(f"  directory: {summary.directory_counts}")
    typer.echo(f"  erp: {summary.erp_counts}")
    typer.echo(f"  expected flags: {summary.flag_count}")


@generate_app.command("decisions")
def generate_decisions_cmd(
    seed: int = typer.Option(..., "--seed", help="Random seed for the synthetic generator."),
    review_run: str = typer.Option(
        ..., "--review-run",
        help="The prepared run (runs/<run_id>) whose packets the simulated reviewers answer.",
    ),
) -> None:
    """Generate the P1 reviewer decision file and
    `expected_review_exceptions.json` (PLAN.md T1.4). Every decision cites
    the review-population hash of `--review-run` (PLAN.md T1.14.1)."""
    manifest = json.loads((Path(review_run) / "manifest.json").read_text(encoding="utf-8"))
    population = manifest.get("review_population")
    if manifest.get("status") != "PASSED" or not population:
        raise typer.BadParameter(f"{review_run} is not a PASSED run with a review population")
    summary = generate_decisions_impl(
        seed=seed, review_population_sha256=population["review_population_csv_sha256"]
    )
    typer.echo(
        f"Generated {summary.decision_count} decisions for seed {seed} at {summary.output_dir}"
    )
    typer.echo(f"  expected review exceptions: {summary.exception_count}")


@generate_app.command("packet-decisions")
def generate_packet_decisions_cmd(
    review_run: str = typer.Option(
        ..., "--review-run", help="The prepared run (runs/<run_id>) whose packets to answer."
    ),
    out: str = typer.Option(..., "--out", help="Where to write the decision CSV."),
) -> None:
    """Simulate reviewers answering every packet of a prepared run, using
    that run's configured decision labels (PLAN.md T2.3). For customized
    controls such as config/controls/uar_client_variant.yaml."""
    try:
        count = simulate_packet_decisions(Path(review_run), Path(out))
    except ValueError as exc:
        raise typer.BadParameter(str(exc)) from exc
    typer.echo(f"Generated {count} decisions answering {review_run} at {out}")


def _run(control: str, data_dir: str | None, decisions: str | None) -> None:
    try:
        manifest = run_control(
            config_path=Path(control),
            repo_root=REPO_ROOT,
            runs_dir=REPO_ROOT / "runs",
            data_dir=Path(data_dir) if data_dir else None,
            decisions_path=Path(decisions) if decisions else None,
        )
    except Exception as exc:  # noqa: BLE001 - deliberately broad: fail closed, never swallow
        typer.echo(f"Run FAILED: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Run {manifest.run_id}: PASSED")
    if manifest.review_population is not None:
        typer.echo(
            f"  review population: {manifest.review_population.item_count} items, "
            f"{manifest.review_population.packet_count} reviewer packets, "
            f"sha256 {manifest.review_population.review_population_csv_sha256}"
        )
    if manifest.review_ingestion is not None:
        typer.echo(
            f"  decisions ingested: {manifest.review_ingestion.coverage_count} coverage rows, "
            f"{manifest.review_ingestion.exception_count} review exceptions"
        )


@app.command()
def run(
    control: str = typer.Argument(
        ..., help="Path to a control config YAML, e.g. config/controls/uar_quarterly.yaml."
    ),
    data_dir: str | None = DATA_DIR_OPTION,
) -> None:
    """Run the deterministic engine for one control config and write evidence.

    Pulls every population, reconciles, evaluates the rule pack, and
    builds the review population and per-reviewer packets. Never ingests
    decisions (use `review ingest`). Exits non-zero on failure; the run's
    evidence (including a FAILED manifest) is always kept.
    """
    _run(control, data_dir, None)


@review_app.command("prepare")
def review_prepare(
    control: str = typer.Argument(..., help="Path to a control config YAML."),
    data_dir: str | None = DATA_DIR_OPTION,
) -> None:
    """Build the full review population and one packet per reviewer. Every
    packet row cites the population's SHA-256, which decisions must cite."""
    _run(control, data_dir, None)


@review_app.command("ingest")
def review_ingest(
    control: str = typer.Argument(..., help="Path to a control config YAML."),
    decisions: str = typer.Argument(..., help="The reviewers' decision CSV."),
    data_dir: str | None = DATA_DIR_OPTION,
) -> None:
    """Rebuild the review population from the same inputs and ingest
    `decisions`, accepting it only if every row cites that population's
    SHA-256. A decision file made against any other population fails the
    run closed (PLAN.md T1.14.1)."""
    _run(control, data_dir, decisions)


@app.command()
def verify(
    run_id: str = typer.Argument(..., help="Path to a run directory, e.g. runs/<run_id>."),
) -> None:
    """Independently re-perform and verify a run's evidence; print PASS or FAIL.

    Recomputes every hash, validates the manifest schema, re-checks
    reconciliation and reference-data approval, and re-performs the rules
    and review checks in DuckDB SQL (PLAN.md T1.11). Exits non-zero on FAIL.
    """
    result = verify_run(Path(run_id))
    typer.echo(result.report())
    if not result.passed:
        raise typer.Exit(code=1)


@app.command()
def package(
    run_id: str = typer.Argument(..., help="Path to a run directory, e.g. runs/<run_id>."),
    out: str = typer.Option(
        str(REPO_ROOT / "packages"), "--out",
        help="Where to write <run_id>/evidence/. Never inside the run directory.",
    ),
) -> None:
    """Verify a run, then write its evidence package (PLAN.md T1.12).

    Writes EVIDENCE_INDEX.md, completeness_accuracy_memo.md, CSV copies of
    every report, verify_report.txt and PACKAGE_HASHES.json. Refuses a run
    that fails verify and never overwrites an existing package.
    """
    try:
        result = build_package(Path(run_id), Path(out))
    except PackageError as exc:
        typer.echo(f"Package FAILED: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    typer.echo(f"Package written: {result.package_dir} ({len(result.files)} files)")


if __name__ == "__main__":
    app()
