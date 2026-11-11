"""Load one run directory into an in-memory DuckDB database, so the SQL in
`reperform/sql/` can re-perform the control from the run's own evidence
(PLAN.md T1.11).

Independence boundary. This module reads only:
- files inside the run directory (snapshots, copied-in `inputs/`, and the
  review population the run produced), and
- the raw YAML of the copied control config, parsed with `yaml.safe_load`.

It deliberately imports nothing from `auditintel.engine`, `rules`,
`review`, `connectors` or `model`. `tests/test_reperform.py` enforces that
with an import scan. Re-performance that shared the engine's loaders or
pydantic models would share their bugs too.

What it does not re-perform: the source-to-common-model mapping
(connector + mapping YAML). The snapshots it reads are already mapped.
Mapping accuracy is evidenced separately, by strict mode and the
mapping coverage report (PLAN.md T1.5), and is listed as a limitation of
re-performance in `docs/learning/11-reperformance-and-tamper-evidence.md`.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import duckdb
import yaml

IDENTITY_KEY_COLUMN = "identity_id"
ACCOUNT_KEY_COLUMN = "account_id"


class ReperformanceError(ValueError):
    """Re-performance could not run on this evidence (a missing input, an
    unsupported scoping operator, a duplicate key). Verify reports it as a
    FAIL reason. It is never treated as a pass."""


def _sql_path(path: Path) -> str:
    """A file path as a single-quoted DuckDB string literal."""
    return "'" + path.resolve().as_posix().replace("'", "''") + "'"


def _sql_literal(value: Any) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def _sql_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def load_control_config(run_dir: Path) -> dict[str, Any]:
    path = run_dir / "inputs" / "control_config.yaml"
    if not path.exists():
        raise ReperformanceError(f"missing copied control config: {path}")
    return yaml.safe_load(path.read_text(encoding="utf-8"))


def _require(path: Path) -> Path:
    if not path.exists():
        raise ReperformanceError(f"missing re-performance input: {path}")
    return path


def _columns(con: duckdb.DuckDBPyConnection, parquet: Path) -> list[str]:
    rows = con.execute(f"DESCRIBE SELECT * FROM read_parquet({_sql_path(parquet)})").fetchall()
    return [row[0] for row in rows]


def _scope_predicate(filters: list[dict[str, Any]], columns: list[str]) -> str:
    """Translate the control config's scoping filters into one SQL
    predicate. Unknown fields and operators raise rather than being
    skipped: a filter silently ignored would widen the population."""
    clauses = []
    for scoping_filter in filters:
        field = scoping_filter["field"]
        if field not in columns:
            raise ReperformanceError(f"scoping filter field {field!r} is not a snapshot column")
        values = ", ".join(_sql_literal(v) for v in scoping_filter["value"])
        column = f"CAST({_sql_identifier(field)} AS VARCHAR)"
        if scoping_filter["operator"] == "in":
            clauses.append(f"{column} IN ({values})")
        elif scoping_filter["operator"] == "not_in":
            clauses.append(f"{column} NOT IN ({values})")
        else:
            raise ReperformanceError(
                f"unsupported scoping operator {scoping_filter['operator']!r}"
            )
    return " AND ".join(clauses) if clauses else "TRUE"


def _load_populations(
    con: duckdb.DuckDBPyConnection, run_dir: Path, config: dict[str, Any]
) -> None:
    """Build `identities`, `accounts` (in scope only) and `excluded`
    (every out-of-scope record, for comparison with exclusions.csv).

    A population is an identity source if its snapshot has an
    `identity_id` column and no `account_id` column. That is decided from
    the data's shape, not from a system name.
    """
    identity_selects, account_selects, excluded_selects = [], [], []
    for population in config["populations"]:
        system = population["system"]
        snapshot = _require(run_dir / "snapshots" / f"{system}.parquet")
        columns = _columns(con, snapshot)
        predicate = _scope_predicate(population.get("scoping_filters") or [], columns)
        source = f"read_parquet({_sql_path(snapshot)})"
        is_identity_source = IDENTITY_KEY_COLUMN in columns and ACCOUNT_KEY_COLUMN not in columns
        key = IDENTITY_KEY_COLUMN if is_identity_source else ACCOUNT_KEY_COLUMN
        excluded_selects.append(
            f"SELECT {_sql_literal(system)} AS system, {_sql_identifier(key)} AS record_key "
            f"FROM {source} WHERE NOT ({predicate})"
        )
        if is_identity_source:
            identity_selects.append(f"SELECT * FROM {source} WHERE {predicate}")
        else:
            account_selects.append(f"SELECT * FROM {source} WHERE {predicate}")
    if len(identity_selects) != 1:
        raise ReperformanceError(
            f"expected exactly one identity source population, found {len(identity_selects)}"
        )
    if not account_selects:
        raise ReperformanceError("no account populations to re-perform")
    con.execute(f"CREATE TABLE identities AS {identity_selects[0]}")
    con.execute("CREATE TABLE accounts AS " + " UNION ALL BY NAME ".join(account_selects))
    con.execute("CREATE TABLE excluded AS " + " UNION ALL ".join(excluded_selects))


def assert_unique_identities(con: duckdb.DuckDBPyConnection) -> None:
    duplicates = con.execute(
        "SELECT identity_id FROM identities GROUP BY identity_id HAVING count(*) > 1 "
        "ORDER BY identity_id"
    ).fetchall()
    if duplicates:
        raise ReperformanceError(
            f"duplicate identity keys, matching would be ambiguous: {[d[0] for d in duplicates]}"
        )


def _load_entitlements(con: duckdb.DuckDBPyConnection, run_dir: Path) -> None:
    for period in ("p0", "p1"):
        files = sorted((run_dir / "snapshots").glob(f"*_entitlements_{period}.parquet"))
        if not files:
            raise ReperformanceError(f"no {period} entitlement snapshots in {run_dir}")
        selects = " UNION ALL BY NAME ".join(
            f"SELECT system, account_id, entitlement FROM read_parquet({_sql_path(f)})"
            for f in files
        )
        con.execute(f"CREATE TABLE entitlements_{period} AS {selects}")


def _reference_csv(run_dir: Path, configured_path: str) -> str:
    path = _require(run_dir / "inputs" / "reference" / Path(configured_path).name)
    return f"read_csv({_sql_path(path)}, header = true, all_varchar = true)"


def _load_reference_data(
    con: duckdb.DuckDBPyConnection, run_dir: Path, config: dict[str, Any]
) -> None:
    reference = config["reference_data"]
    con.execute(
        "CREATE TABLE service_register AS SELECT system, account_id FROM "
        + _reference_csv(run_dir, reference["service_account_register"])
    )
    con.execute(
        "CREATE TABLE privileged_catalog AS SELECT system, entitlement FROM "
        + _reference_csv(run_dir, reference["privileged_catalog"])
    )
    con.execute(
        "CREATE TABLE department_entitlement_map AS SELECT department, system, entitlement FROM "
        + _reference_csv(run_dir, reference["department_entitlement_map"])
    )


def _load_params(
    con: duckdb.DuckDBPyConnection, config: dict[str, Any], overrides: dict[str, Any]
) -> None:
    thresholds = config.get("review_thresholds") or {}
    params = {
        "as_of_date": str(config["as_of_date"]),
        "dormant_days": int(config["rule_params"]["dormant_days"]),
        "review_window_end": str(config["review_window_end"]),
        "remediation_sla_days": int(config["remediation_sla_days"]),
        "rubber_stamp_min_items": int(thresholds.get("rubber_stamp_min_items", 0)),
        "rubber_stamp_max_median_seconds": float(
            thresholds.get("rubber_stamp_max_median_seconds", 0)
        ),
    }
    unknown = set(overrides) - set(params)
    if unknown:
        raise ReperformanceError(f"unknown re-performance parameter override(s): {sorted(unknown)}")
    params.update(overrides)
    con.execute(
        """
        CREATE TABLE params AS SELECT
            CAST(? AS DATE)    AS as_of_date,
            CAST(? AS INTEGER) AS dormant_days,
            CAST(? AS DATE)    AS review_window_end,
            CAST(? AS INTEGER) AS remediation_sla_days,
            CAST(? AS INTEGER) AS rubber_stamp_min_items,
            CAST(? AS DOUBLE)  AS rubber_stamp_max_median_seconds
        """,
        [
            params["as_of_date"],
            params["dormant_days"],
            params["review_window_end"],
            params["remediation_sla_days"],
            params["rubber_stamp_min_items"],
            params["rubber_stamp_max_median_seconds"],
        ],
    )


def load_review_inputs(con: duckdb.DuckDBPyConnection, run_dir: Path) -> None:
    """Load the review population, the copied decision file and the
    follow-up snapshots.

    Reviewer ids in decisions are normalized to the identity-key
    convention the snapshots already use (trimmed, lower-cased), unless
    the reviewer is an email address (an application owner or the
    escalation fallback), which is compared as-is.
    More than one decision for the same item fails re-performance. Which
    one "counts" is a judgement the control has not defined, so there is
    nothing to re-perform against.
    """
    population = _require(run_dir / "review_population.csv")
    decisions = _require(run_dir / "inputs" / "decisions.csv")
    con.execute(
        "CREATE TABLE review_population AS SELECT system, account_id, "
        "nullif(identity_id, '') AS identity_id, assigned_reviewer "
        f"FROM read_csv({_sql_path(population)}, header = true, all_varchar = true)"
    )
    con.execute(
        "CREATE TABLE decisions AS SELECT system, account_id, "
        "CASE WHEN contains(deciding_reviewer_id, '@') THEN deciding_reviewer_id "
        "     ELSE lower(trim(deciding_reviewer_id)) END AS decided_by, "
        "decision, CAST(decision_timestamp AS TIMESTAMP) AS decision_ts "
        f"FROM read_csv({_sql_path(decisions)}, header = true, all_varchar = true)"
    )
    duplicates = con.execute(
        "SELECT system, account_id FROM decisions GROUP BY ALL HAVING count(*) > 1 "
        "ORDER BY ALL"
    ).fetchall()
    if duplicates:
        raise ReperformanceError(f"more than one decision for item(s): {duplicates}")
    follow_up = sorted((run_dir / "snapshots" / "follow_up").glob("*.parquet"))
    if not follow_up:
        raise ReperformanceError(f"no follow-up (P2) snapshots in {run_dir}")
    con.execute(
        "CREATE TABLE follow_up_accounts AS "
        + " UNION ALL ".join(
            f"SELECT system, account_id FROM read_parquet({_sql_path(f)})" for f in follow_up
        )
    )


def open_workspace(
    run_dir: Path, overrides: dict[str, Any] | None = None
) -> tuple[duckdb.DuckDBPyConnection, dict[str, Any]]:
    """An in-memory DuckDB connection holding every table the rule SQL
    reads, plus the parsed control config."""
    config = load_control_config(run_dir)
    con = duckdb.connect(":memory:")
    _load_params(con, config, overrides or {})
    _load_populations(con, run_dir, config)
    assert_unique_identities(con)
    _load_entitlements(con, run_dir)
    _load_reference_data(con, run_dir, config)
    return con, config
