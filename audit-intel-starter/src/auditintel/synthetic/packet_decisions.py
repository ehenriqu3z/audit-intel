"""Simulated reviewers answering a prepared run's packets (PLAN.md T2.3).

`generate_decisions` (T1.4) simulates the standard control from the
synthetic plan, with exceptions planted for its answer key. A customized
control routes items to different reviewers and uses different labels, so
its decision file cannot come from that plan. This simulator instead reads
what a prepared run actually sent out -- `review_population.csv` and the
copied control config -- and answers every item, the way reviewers would
answer their packets:

- the deciding reviewer is the assigned reviewer;
- an item flagged by a rule whose finding means the access should go
  (`REMOVE_RULES`) gets the config's first label for `remove`; one flagged
  for a retained old-department entitlement (`CHANGE_RULES`) gets the
  first `change` label, if the config has one; anything else gets `keep`;
- each reviewer's decisions are spaced `SPACING` apart from 09:00 on the
  first day of the review window, so none is late and none looks
  rubber-stamped.

Deterministic: the same prepared run always yields the same bytes. Every
row cites the run's review-population SHA-256, so `review ingest` binds it
to that run (PLAN.md T1.14.1).
"""

from __future__ import annotations

import csv
import json
from datetime import date, datetime, time, timedelta
from pathlib import Path

import yaml

from auditintel.io_utils import write_csv
from auditintel.synthetic.generator import DECISION_FIELDS

REMOVE_RULES = frozenset({"R001", "R002"})
CHANGE_RULES = frozenset({"R004"})
SPACING = timedelta(minutes=5)


def _first_label(labels: list[dict], outcome: str) -> str | None:
    return next((str(e["label"]) for e in labels if e["outcome"] == outcome), None)


def _outcome_for(flags: set[str]) -> str:
    if flags & REMOVE_RULES:
        return "remove"
    if flags & CHANGE_RULES:
        return "change"
    return "keep"


def simulate_packet_decisions(review_run: Path, output_path: Path) -> int:
    """Write a decision file answering every item of `review_run`'s review
    population; return the number of decisions written. Fails if the run
    is not a PASSED run with a review population."""
    manifest = json.loads((review_run / "manifest.json").read_text(encoding="utf-8"))
    population = manifest.get("review_population")
    if manifest.get("status") != "PASSED" or not population:
        raise ValueError(f"{review_run} is not a PASSED run with a review population")
    config = yaml.safe_load(
        (review_run / "inputs" / "control_config.yaml").read_text(encoding="utf-8")
    )
    labels = config["decision_labels"]
    start = datetime.combine(date.fromisoformat(str(config["review_window_start"])), time(9))

    with (review_run / "review_population.csv").open(encoding="utf-8", newline="") as handle:
        items = sorted(
            csv.DictReader(handle),
            key=lambda r: (r["assigned_reviewer"], r["system"], r["account_id"]),
        )

    rows, position = [], {}
    for item in items:
        reviewer = item["assigned_reviewer"]
        index = position.get(reviewer, 0)
        position[reviewer] = index + 1
        outcome = _outcome_for({f for f in item["flags"].split(";") if f})
        label = _first_label(labels, outcome) or _first_label(labels, "keep")
        rows.append(
            {
                "system": item["system"],
                "account_id": item["account_id"],
                "assigned_reviewer_id": reviewer,
                "deciding_reviewer_id": reviewer,
                "reviewer_email": reviewer if "@" in reviewer else f"{reviewer}@example.com",
                "decision": label,
                "decision_timestamp": (start + SPACING * index).isoformat(),
                "comment": f"flags: {item['flags']}" if item["flags"] else "",
                "review_population_sha256": population["review_population_csv_sha256"],
            }
        )
    rows.sort(key=lambda r: (r["system"], r["account_id"]))
    write_csv(output_path, DECISION_FIELDS, rows)
    return len(rows)
