"""Command-line entry point for the Audit Intelligence Engine.

Each command below is a stub for Phase 1 scaffolding (PLAN.md T1.1). The
five commands mirror the control lifecycle an external auditor would expect
to re-perform: generate synthetic evidence, run the engine, collect human
review decisions, independently verify the evidence, and package it.

Design rule: this CLI only orchestrates. It must never contain rule logic,
hashing logic or review logic itself -- those live in their own modules so
they stay independently testable and re-performable.
"""

from __future__ import annotations

import typer

app = typer.Typer(
    name="auditintel",
    help="Audit-grade, system-agnostic ITGC testing engine.",
    no_args_is_help=True,
)


@app.command()
def generate(
    seed: int = typer.Option(..., "--seed", help="Random seed for the synthetic generator."),
) -> None:
    """Generate synthetic population, control-total and fault-fixture data.

    Not yet implemented: see PLAN.md T1.4.
    """
    raise NotImplementedError("auditintel generate: implemented in PLAN.md T1.4")


@app.command()
def run(
    control: str = typer.Argument(
        ..., help="Path to a control config YAML, e.g. config/controls/uar_quarterly.yaml."
    ),
) -> None:
    """Run the deterministic engine for one control config and write evidence.

    Not yet implemented: see PLAN.md T1.6-T1.8.
    """
    raise NotImplementedError("auditintel run: implemented in PLAN.md T1.6-T1.8")


@app.command()
def review(
    action: str = typer.Argument(..., help="Review sub-action: 'prepare' or 'ingest'."),
) -> None:
    """Prepare the full review population or ingest reviewer decisions.

    Not yet implemented: see PLAN.md T1.9-T1.10.
    """
    raise NotImplementedError("auditintel review: implemented in PLAN.md T1.9-T1.10")


@app.command()
def verify(
    run_id: str = typer.Argument(..., help="Path to a run directory, e.g. runs/<run_id>."),
) -> None:
    """Independently re-perform and verify a run's evidence; print PASS or FAIL.

    Not yet implemented: see PLAN.md T1.11.
    """
    raise NotImplementedError("auditintel verify: implemented in PLAN.md T1.11")


@app.command()
def package(
    run_id: str = typer.Argument(..., help="Path to a run directory, e.g. runs/<run_id>."),
) -> None:
    """Write the final evidence package and attribute mapping for a run.

    Not yet implemented: see PLAN.md T1.12.
    """
    raise NotImplementedError("auditintel package: implemented in PLAN.md T1.12")


if __name__ == "__main__":
    app()
