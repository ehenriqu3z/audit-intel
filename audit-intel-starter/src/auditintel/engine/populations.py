"""Load every population a control needs, once, entirely from its config
(PLAN.md T1.14.2, finding H-02).

This is the single place source data enters a run. Every path comes from
`PopulationConfig` (resolved against the run's data root), and whether a
population is an identity source or an account source comes from its
mapping's `target`, never from a system name. Rules and review consume
the `ControlData` built here, which is the same in-scope, reconciled
records that were snapshotted. They never re-read a source file
(finding L-05).

Fail-closed behavior, unchanged from the components this composes:
- a duplicate identity key in the identity source raises before any
  account is matched;
- an ambiguous match raises;
- a reconciliation break raises, naming the system and hop.
Plus, new here:
- exactly one identity-source population is required;
- an entitlements export must map to the `entitlement` target;
- a control-total file without the configured key raises.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from auditintel.connectors import CsvConnector, PullRequest, PullResult, load_mapping
from auditintel.engine.matching import (
    MatchRecord,
    build_identity_index,
    ensure_no_ambiguous_matches,
    ensure_no_duplicate_identities,
    match_accounts,
)
from auditintel.engine.reconcile import ReconciliationResult, ensure_reconciled, reconcile
from auditintel.engine.scoping import ExclusionRecord, apply_scoping_filters
from auditintel.model import Account, ControlConfig, Entitlement, Identity, PopulationConfig

RECORD_MODELS: dict[str, type] = {"identity": Identity, "account": Account}


class PopulationConfigError(ValueError):
    """The control config cannot be loaded as written (e.g. no identity
    source, two identity sources, an entitlement mapping with the wrong
    target, a missing follow-up path). Always fails the run."""


@dataclass(frozen=True)
class LoadedPopulation:
    config: PopulationConfig
    record_model: type
    pull: PullResult
    source_path: str
    """`current_path` as configured (relative to the data root). This is
    recorded as evidence instead of an absolute, machine-specific path."""
    control_total: int
    in_scope: list[Any]
    excluded: list[ExclusionRecord]
    reconciliation: ReconciliationResult


@dataclass(frozen=True)
class ControlData:
    """Everything the rule pack and review need, all in scope and reconciled."""

    populations: list[LoadedPopulation]
    identities: list[Identity]
    accounts: list[Account]
    match_records: list[MatchRecord]
    entitlements_p1: dict[str, list[Entitlement]] = field(default_factory=dict)
    entitlements_p0: dict[str, list[Entitlement]] = field(default_factory=dict)

    def all_entitlements_p1(self) -> list[Entitlement]:
        return [e for system in sorted(self.entitlements_p1) for e in self.entitlements_p1[system]]

    def all_entitlements_p0(self) -> list[Entitlement]:
        return [e for system in sorted(self.entitlements_p0) for e in self.entitlements_p0[system]]


def resolve_data_path(data_dir: Path, configured: str) -> Path:
    return data_dir / configured


def pull(
    *, system: str, mapping_path: Path, file_path: Path, filters: tuple = ()
) -> tuple[PullResult, str]:
    """One connector pull. Returns the result and the mapping's target."""
    mapping = load_mapping(mapping_path)
    result = CsvConnector().pull(
        PullRequest(system=system, file_path=file_path, mapping=mapping, filters=filters)
    )
    return result, mapping.target


def read_control_total(data_dir: Path, population: PopulationConfig) -> int:
    path = resolve_data_path(data_dir, population.control_total_path)
    totals = json.loads(path.read_text(encoding="utf-8"))
    if population.control_total_key not in totals:
        raise PopulationConfigError(
            f"control total file {population.control_total_path} has no key "
            f"{population.control_total_key!r} for system {population.system!r}"
        )
    return int(totals[population.control_total_key])


def _load_population(
    population: PopulationConfig, repo_root: Path, data_dir: Path
) -> LoadedPopulation:
    result, target = pull(
        system=population.system,
        mapping_path=repo_root / population.mapping,
        file_path=resolve_data_path(data_dir, population.current_path),
        filters=tuple(population.scoping_filters),
    )
    if target not in RECORD_MODELS:
        raise PopulationConfigError(
            f"population {population.system!r}: mapping target {target!r} is not a population "
            f"(expected one of {sorted(RECORD_MODELS)}); entitlement exports belong under "
            "`entitlements:`"
        )
    records = list(result.records)
    control_total = read_control_total(data_dir, population)
    in_scope, excluded = apply_scoping_filters(
        population.system, records, population.scoping_filters
    )
    reconciliation = reconcile(
        system=population.system,
        control_total=control_total,
        raw_row_count=result.raw_row_count,
        snapshot_row_count=len(records),
        in_scope_count=len(in_scope),
        excluded_count=len(excluded),
        normalized_count=len(in_scope),
    )
    return LoadedPopulation(
        config=population,
        record_model=RECORD_MODELS[target],
        pull=result,
        source_path=population.current_path,
        control_total=control_total,
        in_scope=in_scope,
        excluded=excluded,
        reconciliation=reconciliation,
    )


def _load_entitlements(
    population: PopulationConfig, repo_root: Path, data_dir: Path, period_path: str
) -> list[Entitlement]:
    assert population.entitlements is not None
    result, target = pull(
        system=population.system,
        mapping_path=repo_root / population.entitlements.mapping,
        file_path=resolve_data_path(data_dir, period_path),
    )
    if target != "entitlement":
        raise PopulationConfigError(
            f"population {population.system!r}: entitlements mapping target is {target!r}, "
            "expected 'entitlement'"
        )
    return list(result.records)


def load_populations(
    config: ControlConfig, repo_root: Path, data_dir: Path
) -> list[LoadedPopulation]:
    """Pull and scope every population, and compute (not yet enforce) its
    reconciliation. Kept separate from `assemble_control_data` so a run
    can snapshot every pulled population before any guard fails, and a
    FAILED run still holds the evidence of what it read."""
    return [_load_population(p, repo_root, data_dir) for p in config.populations]


def load_control_data(config: ControlConfig, repo_root: Path, data_dir: Path) -> ControlData:
    """Pull, scope, reconcile and match every population in `config`."""
    return assemble_control_data(
        config, repo_root, data_dir, load_populations(config, repo_root, data_dir)
    )


def assemble_control_data(
    config: ControlConfig,
    repo_root: Path,
    data_dir: Path,
    populations: list[LoadedPopulation],
) -> ControlData:
    """Enforce the guards, then match accounts and load entitlements:
    exactly one identity source, no duplicate identity key, every hop
    reconciled, no ambiguous match. Raises on the first failure."""
    identity_sources = [p for p in populations if p.record_model is Identity]
    if len(identity_sources) != 1:
        raise PopulationConfigError(
            f"a control needs exactly one identity-source population (mapping target "
            f"'identity'); found {[p.config.system for p in identity_sources]}"
        )
    ensure_no_duplicate_identities(list(identity_sources[0].pull.records))
    for population in populations:
        ensure_reconciled(population.reconciliation)

    identities: list[Identity] = list(identity_sources[0].in_scope)
    identity_index = build_identity_index(identities)
    accounts: list[Account] = []
    match_records: list[MatchRecord] = []
    entitlements_p1: dict[str, list[Entitlement]] = {}
    entitlements_p0: dict[str, list[Entitlement]] = {}
    for population in populations:
        if population.record_model is not Account:
            continue
        accounts.extend(population.in_scope)
        match_records.extend(
            match_accounts(population.config.system, population.in_scope, identity_index)
        )
        source = population.config.entitlements
        if source is not None:
            entitlements_p1[population.config.system] = _load_entitlements(
                population.config, repo_root, data_dir, source.current_path
            )
            entitlements_p0[population.config.system] = _load_entitlements(
                population.config, repo_root, data_dir, source.prior_path
            )
    ensure_no_ambiguous_matches(match_records)
    return ControlData(
        populations=populations,
        identities=identities,
        accounts=accounts,
        match_records=match_records,
        entitlements_p1=entitlements_p1,
        entitlements_p0=entitlements_p0,
    )


def load_follow_up_accounts(
    config: ControlConfig, repo_root: Path, data_dir: Path
) -> dict[str, list[Account]]:
    """The follow-up (P2) extract of every account population, which
    remediation is verified against. An account population with no
    `follow_up_path` fails closed: a revoke cannot be verified without it."""
    follow_up: dict[str, list[Account]] = {}
    for population in config.populations:
        mapping = load_mapping(repo_root / population.mapping)
        if mapping.target != "account":
            continue
        if not population.follow_up_path:
            raise PopulationConfigError(
                f"population {population.system!r} has no follow_up_path; "
                "remediation of revokes cannot be verified"
            )
        result, _ = pull(
            system=population.system,
            mapping_path=repo_root / population.mapping,
            file_path=resolve_data_path(data_dir, population.follow_up_path),
        )
        follow_up[population.system] = list(result.records)
    return follow_up
