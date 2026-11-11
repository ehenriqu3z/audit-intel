"""Shared helpers for tests that need a complete, reviewed control run.

Since PLAN.md T1.14.1 (finding H-01), reviewed evidence takes the real
two-step flow: a *prepare* run builds the review population and packets,
the (simulated) reviewers' decisions cite that population's SHA-256, and
an *ingest* run accepts them only if the citation matches. These helpers
do exactly that, so tests exercise the same path the CLI does.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from auditintel.engine.run_control import run_control
from auditintel.synthetic import generate, generate_decisions

REPO_ROOT = Path(__file__).resolve().parents[1]
CONFIG_PATH = REPO_ROOT / "config" / "controls" / "uar_quarterly.yaml"


@dataclass(frozen=True)
class ReviewedRun:
    data_dir: Path
    prepare_run: Path
    ingest_run: Path
    decisions_path: Path
    review_population_sha256: str


def prepare_and_ingest(root: Path, seed: int = 42) -> ReviewedRun:
    """Generate data, prepare, stamp decisions with the prepared
    population's hash, and ingest them. Both runs must PASS."""
    data_dir = root / "data"
    runs_dir = root / "runs"
    generate(seed=seed, output_dir=data_dir)
    prepared = run_control(
        config_path=CONFIG_PATH, repo_root=REPO_ROOT, runs_dir=runs_dir, data_dir=data_dir
    )
    assert prepared.status == "PASSED" and prepared.review_population is not None
    population_sha256 = prepared.review_population.review_population_csv_sha256
    generate_decisions(seed=seed, output_dir=data_dir, review_population_sha256=population_sha256)
    decisions_path = data_dir / "decisions_p1.csv"
    ingested = run_control(
        config_path=CONFIG_PATH, repo_root=REPO_ROOT, runs_dir=runs_dir, data_dir=data_dir,
        decisions_path=decisions_path,
    )
    assert ingested.status == "PASSED" and ingested.review_ingestion is not None
    return ReviewedRun(
        data_dir=data_dir,
        prepare_run=runs_dir / prepared.run_id,
        ingest_run=runs_dir / ingested.run_id,
        decisions_path=decisions_path,
        review_population_sha256=population_sha256,
    )
