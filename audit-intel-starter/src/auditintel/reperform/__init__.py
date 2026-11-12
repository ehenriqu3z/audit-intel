"""Independent re-performance of the rule pack and the review-coverage
checks in DuckDB SQL (PLAN.md T1.11).

The SQL in `reperform/sql/` was written from
`docs/audit/rule-specifications.md` and `docs/audit/control-narrative.md`,
not by translating the Python in `rules/` and `review/`. Two implementations
written from one spec, agreeing on the same evidence, is the re-performance
an external auditor would do by hand. A disagreement means at least one
of them misreads the spec, and `auditintel verify` fails until a human
works out which.

Each `.sql` file is meant to be read on its own: an auditor can open it
next to the spec, or paste it into any DuckDB shell after loading the run's
snapshots.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from typing import Any

import duckdb

from auditintel.reperform.workspace import (
    ReperformanceError,
    disabled_rules,
    load_review_inputs,
    open_workspace,
    reperform_assignments,
)

SUPPORTED_RULE_PACK = ("uar_core", "1.0.0")
"""The one rule pack and version this SQL re-performs. A run under any
other pack or version fails verify: SQL written for 1.0.0 says nothing
about 1.1.0."""

RULE_SQL_FILES = (
    "r001_terminated_but_active.sql",
    "r002_orphan_account.sql",
    "r003_privileged_and_dormant.sql",
    "r004_mover_retained_entitlement.sql",
    "r005_entitlement_added_since_prior.sql",
)



def rule_id_of(sql_file: str) -> str:
    """`r003_privileged_and_dormant.sql` re-performs rule `R003`."""
    return sql_file.split("_", 1)[0].upper()


FlagKey = tuple[str, str, str, str | None]
"""(rule_id, system, account_id, identity_id)"""


@dataclass(frozen=True)
class RuleReperformance:
    flags: frozenset[FlagKey]
    excluded: frozenset[tuple[str, str]]
    """(system, record_key) for every record the scoping filters exclude."""
    in_scope_accounts: frozenset[tuple[str, str]]
    assignments: frozenset[tuple[str, str, str]]
    """(system, account_id, reviewer) re-derived from the configured
    reviewer routing (PLAN.md T2.3)."""
    rules_run: tuple[str, ...]
    """Rule IDs re-performed: every rule the config does not disable."""


@dataclass(frozen=True)
class ReviewReperformance:
    coverage: frozenset[tuple[str, str, str, str, str, str]]
    """(system, account_id, status, decided_by, decision, timely), with
    empty strings for nulls and 'True'/'False' for timely, matching
    review_coverage.csv's text form."""
    exceptions: frozenset[tuple[str, str, str]]
    """(exception_type, subject, detail)."""
    remediation: frozenset[tuple[str, str, str, str]]
    """(system, account_id, sla_deadline, status)."""


def read_sql(name: str) -> str:
    return resources.files("auditintel.reperform").joinpath("sql", name).read_text(
        encoding="utf-8"
    )


def _text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    return str(value)


@contextmanager
def _duckdb_errors_as_reperformance_errors(run_dir: Path) -> Iterator[None]:
    """A DuckDB error (e.g. a corrupted Parquet snapshot) means
    re-performance could not run on this evidence. Surface it as a
    `ReperformanceError`, which verify reports as a FAIL reason alongside
    every other finding, rather than letting it abort verify."""
    try:
        yield
    except duckdb.Error as exc:
        raise ReperformanceError(
            f"DuckDB could not re-perform {run_dir.name}: {type(exc).__name__}: {exc}"
        ) from exc


def reperform_rules(
    run_dir: Path, *, overrides: dict[str, Any] | None = None
) -> RuleReperformance:
    """Re-perform R001-R005 against `run_dir`'s own evidence.

    `overrides` replaces named parameters (e.g. `{"dormant_days": 89}`).
    It exists so a test can show that a changed threshold changes the
    result. `verify` never passes it.
    """
    with _duckdb_errors_as_reperformance_errors(run_dir):
        return _reperform_rules(run_dir, overrides)


def _reperform_rules(run_dir: Path, overrides: dict[str, Any] | None) -> RuleReperformance:
    con, config = open_workspace(run_dir, overrides)
    try:
        disabled = disabled_rules(config)
        unknown = sorted(disabled - {rule_id_of(name) for name in RULE_SQL_FILES})
        if unknown:
            raise ReperformanceError(f"config disables unknown rule(s) {unknown}")
        rules_run = tuple(n for n in RULE_SQL_FILES if rule_id_of(n) not in disabled)
        flags: set[FlagKey] = set()
        for name in rules_run:
            for rule_id, system, account_id, identity_id in con.execute(read_sql(name)).fetchall():
                flags.add((rule_id, system, account_id, identity_id))
        excluded = con.execute("SELECT system, record_key FROM excluded").fetchall()
        accounts = con.execute("SELECT system, account_id FROM accounts").fetchall()
        assignments = reperform_assignments(con, run_dir, config)
    finally:
        con.close()
    unassigned = [(s, a) for s, a, reviewer in assignments if reviewer is None]
    if unassigned:
        raise ReperformanceError(f"routing re-performance assigned no reviewer: {unassigned[:5]}")
    return RuleReperformance(
        flags=frozenset(flags),
        excluded=frozenset((s, str(k)) for s, k in excluded),
        in_scope_accounts=frozenset(accounts),
        assignments=frozenset((s, a, str(r)) for s, a, r in assignments),
        rules_run=tuple(rule_id_of(n) for n in rules_run),
    )


def reperform_review(
    run_dir: Path, *, overrides: dict[str, Any] | None = None
) -> ReviewReperformance:
    """Re-perform review coverage, review exceptions and remediation
    against `run_dir`'s review population, copied decision file and
    follow-up snapshots."""
    with _duckdb_errors_as_reperformance_errors(run_dir):
        return _reperform_review(run_dir, overrides)


def _reperform_review(run_dir: Path, overrides: dict[str, Any] | None) -> ReviewReperformance:
    con, config = open_workspace(run_dir, overrides)
    try:
        load_review_inputs(con, run_dir, config)
        coverage = con.execute(read_sql("review_coverage.sql")).fetchall()
        con.execute("CREATE TABLE remediation AS " + read_sql("remediation.sql"))
        remediation = con.execute("SELECT * FROM remediation").fetchall()
        exceptions = con.execute(read_sql("review_exceptions.sql")).fetchall()
    finally:
        con.close()
    return ReviewReperformance(
        coverage=frozenset(tuple(_text(v) for v in row) for row in coverage),
        exceptions=frozenset(tuple(_text(v) for v in row) for row in exceptions),
        remediation=frozenset(
            (system, account_id, deadline.isoformat(), status)
            for system, account_id, deadline, status in remediation
        ),
    )


__all__ = [
    "RULE_SQL_FILES",
    "SUPPORTED_RULE_PACK",
    "ReperformanceError",
    "RuleReperformance",
    "ReviewReperformance",
    "read_sql",
    "rule_id_of",
    "reperform_review",
    "reperform_rules",
]
