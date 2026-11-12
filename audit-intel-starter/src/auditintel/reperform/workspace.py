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

import json
from pathlib import Path
from typing import Any

import duckdb
import yaml

IDENTITY_KEY_COLUMN = "identity_id"
ACCOUNT_KEY_COLUMN = "account_id"

PRE_CUSTOMIZATION_SCHEMA_VERSIONS = frozenset({"1", "2"})
"""Manifest schema versions written before client customization (PLAN.md
T2.3). Their control configs carry no `decision_labels`,
`reviewer_routing` or `rules`, because the engine then had one fixed
behaviour. For those runs only, that fixed behaviour is re-performed (the
`PHASE1_*` constants below, written from the Phase 1 control narrative).
A run of any later version must state all three in its own config."""

PHASE1_DECISION_LABELS: tuple[tuple[str, str], ...] = (
    ("retain", "keep"), ("revoke", "remove"), ("modify", "change"),
)
PHASE1_ROUTING: tuple[dict[str, str], ...] = (
    {"strategy": "application_owner"}, {"strategy": "manager"}, {"strategy": "escalation"},
)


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


def manifest_schema_version(run_dir: Path) -> str:
    """The run's manifest schema version; no key means version 1."""
    manifest = json.loads(_require(run_dir / "manifest.json").read_text(encoding="utf-8"))
    return str(manifest.get("schema_version", "1"))


def customization(run_dir: Path, config: dict[str, Any], key: str, phase1: Any) -> Any:
    """`config[key]`, or the fixed Phase 1 behaviour for a run written
    before customization existed. A later run whose config lacks the key
    fails: re-performance never guesses what a customized control meant."""
    if key in config:
        return config[key]
    version = manifest_schema_version(run_dir)
    if version in PRE_CUSTOMIZATION_SCHEMA_VERSIONS:
        return phase1
    raise ReperformanceError(
        f"copied control config has no {key!r}, which manifest schema version {version} requires"
    )


def disabled_rules(config: dict[str, Any]) -> frozenset[str]:
    """Rule IDs the control config turns off (`rules: {Rxxx: {enabled: false}}`)."""
    rules = config.get("rules") or {}
    return frozenset(
        rule_id for rule_id, setting in rules.items() if setting.get("enabled") is False
    )


def effective_rule_params(config: dict[str, Any]) -> dict[str, Any]:
    """Pack-wide `rule_params` plus every enabled rule's own `params`. The
    same setting in both places is refused, not resolved by a guess."""
    params = dict(config.get("rule_params") or {})
    for rule_id, setting in sorted((config.get("rules") or {}).items()):
        if setting.get("enabled") is False:
            continue
        for key, value in (setting.get("params") or {}).items():
            if key in params:
                raise ReperformanceError(f"setting {key!r} is given twice (rule {rule_id})")
            params[key] = value
    return params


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
        "dormant_days": int(effective_rule_params(config)["dormant_days"]),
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


def _load_decision_labels(
    con: duckdb.DuckDBPyConnection, run_dir: Path, config: dict[str, Any]
) -> None:
    labels = customization(
        run_dir, config, "decision_labels",
        [{"label": label, "outcome": outcome} for label, outcome in PHASE1_DECISION_LABELS],
    )
    con.execute("CREATE TABLE decision_labels (label VARCHAR, outcome VARCHAR)")
    con.executemany(
        "INSERT INTO decision_labels VALUES (?, ?)",
        [[str(entry["label"]), str(entry["outcome"])] for entry in labels],
    )


def load_review_inputs(
    con: duckdb.DuckDBPyConnection, run_dir: Path, config: dict[str, Any]
) -> None:
    """Load the review population, the copied decision file (each label
    mapped to its configured outcome) and the follow-up snapshots.

    Reviewer ids in decisions are normalized to the identity-key
    convention the snapshots already use (trimmed, lower-cased), unless
    the reviewer is an email address (an application owner or the
    escalation fallback), which is compared as-is.
    More than one decision for the same item fails re-performance. Which
    one "counts" is a judgement the control has not defined, so there is
    nothing to re-perform against. So does a label the config does not list.
    """
    _load_decision_labels(con, run_dir, config)
    population = _require(run_dir / "review_population.csv")
    decisions = _require(run_dir / "inputs" / "decisions.csv")
    con.execute(
        "CREATE TABLE review_population AS SELECT system, account_id, "
        "nullif(identity_id, '') AS identity_id, assigned_reviewer "
        f"FROM read_csv({_sql_path(population)}, header = true, all_varchar = true)"
    )
    con.execute(
        "CREATE TABLE decisions AS SELECT d.system, d.account_id, "
        "CASE WHEN contains(d.deciding_reviewer_id, '@') THEN d.deciding_reviewer_id "
        "     ELSE lower(trim(d.deciding_reviewer_id)) END AS decided_by, "
        "d.decision, l.outcome, CAST(d.decision_timestamp AS TIMESTAMP) AS decision_ts "
        f"FROM read_csv({_sql_path(decisions)}, header = true, all_varchar = true) AS d "
        "LEFT JOIN decision_labels AS l ON l.label = d.decision"
    )
    unknown = con.execute(
        "SELECT DISTINCT decision FROM decisions WHERE outcome IS NULL ORDER BY ALL"
    ).fetchall()
    if unknown:
        raise ReperformanceError(f"decision label(s) not in the config: {[u[0] for u in unknown]}")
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


def _routing_candidate(
    con: duckdb.DuckDBPyConnection, run_dir: Path, config: dict[str, Any],
    index: int, step: dict[str, Any], identity_columns: list[str],
) -> tuple[str, str | None, str | None]:
    """One routing step as (candidate SQL, extra JOIN, gap SQL). A gap is an
    item the step applies to but the reference data cannot route; the
    engine fails the run on it, so a passing run must have none."""
    strategy = step.get("strategy")
    privileged = (
        "EXISTS (SELECT 1 FROM entitlements_p1 AS e JOIN privileged_catalog AS c "
        "ON c.system = e.system AND c.entitlement = e.entitlement "
        "WHERE e.system = a.system AND e.account_id = a.account_id)"
    )
    if strategy == "application_owner":
        table = f"route_{index}"
        con.execute(
            f"CREATE TABLE {table} AS SELECT system AS route_key, owner_email FROM "
            + _reference_csv(run_dir, config["reference_data"]["application_owner_map"])
        )
        applies = f"(i.identity_id IS NULL OR a.account_type = 'service' OR {privileged})"
        return (
            f"CASE WHEN {applies} THEN {table}.owner_email END",
            f"LEFT JOIN {table} ON {table}.route_key = a.system",
            f"{applies} AND {table}.owner_email IS NULL",
        )
    if strategy == "field_owner":
        field, reference = step.get("field"), step.get("reference")
        if field not in identity_columns:
            raise ReperformanceError(f"routing field {field!r} is not an identity snapshot column")
        table = f"route_{index}"
        con.execute(
            f"CREATE TABLE {table} AS SELECT value AS route_key, owner_email FROM "
            + _reference_csv(run_dir, config["reference_data"][reference])
        )
        column = f"CAST(i.{_sql_identifier(field)} AS VARCHAR)"
        return (
            f"CASE WHEN i.identity_id IS NOT NULL THEN {table}.owner_email END",
            f"LEFT JOIN {table} ON {table}.route_key = {column}",
            f"i.identity_id IS NOT NULL AND {table}.owner_email IS NULL",
        )
    if strategy == "manager":
        return "CASE WHEN i.identity_id IS NOT NULL THEN i.manager END", None, None
    if strategy == "escalation":
        return _sql_literal(config["escalation_reviewer"]), None, None
    raise ReperformanceError(f"unknown routing strategy {strategy!r}")


def reperform_assignments(
    con: duckdb.DuckDBPyConnection, run_dir: Path, config: dict[str, Any]
) -> list[tuple[str, str, str | None]]:
    """Re-derive every in-scope account's reviewer from the configured
    routing (PLAN.md T2.3): the first step whose candidate exists and is not
    the account holder. Returns (system, account_id, reviewer)."""
    routing = customization(run_dir, config, "reviewer_routing", list(PHASE1_ROUTING))
    identity_columns = [
        row[0] for row in con.execute("DESCRIBE SELECT * FROM identities").fetchall()
    ]
    candidates, joins, gaps = [], [], []
    for index, step in enumerate(routing):
        candidate, join, gap = _routing_candidate(
            con, run_dir, config, index, step, identity_columns
        )
        candidates.append(candidate)
        joins += [join] if join else []
        gaps += [gap] if gap else []
    source = (
        "FROM accounts AS a LEFT JOIN identities AS i ON i.identity_id = a.identity_key "
        + " ".join(joins)
    )
    if gaps:
        unrouted = con.execute(
            f"SELECT a.system, a.account_id {source} WHERE " + " OR ".join(gaps) + " ORDER BY ALL"
        ).fetchall()
        if unrouted:
            raise ReperformanceError(f"reference data cannot route item(s): {unrouted[:5]}")
    usable = ", ".join(
        f"CASE WHEN ({c}) IS DISTINCT FROM i.identity_id THEN ({c}) END" for c in candidates
    )
    return con.execute(
        f"SELECT a.system, a.account_id, coalesce({usable}) {source} ORDER BY ALL"
    ).fetchall()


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
