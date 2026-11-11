"""Assembles the data every `uar_core` rule reads: matched identities and
accounts, entitlements enriched with a `privileged` flag, and the
reference-data lookups rules cross-reference (PLAN.md T1.8).

Keeping this assembly separate from the rules themselves is what lets
each rule be a small, pure function over already-prepared data -- a rule
never reads a file or calls a connector itself.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from auditintel.engine import MATCHED, MatchRecord
from auditintel.model import Account, Entitlement, Identity


@dataclass(frozen=True)
class RuleContext:
    as_of_date: date
    dormant_days: int
    identities_by_id: dict[str, Identity]
    accounts_by_key: dict[tuple[str, str], Account]
    match_by_key: dict[tuple[str, str], MatchRecord]
    entitlements_p1: dict[tuple[str, str], list[Entitlement]]
    entitlements_p0: dict[tuple[str, str], list[Entitlement]]
    service_register: frozenset[tuple[str, str]]
    department_entitlement_map: dict[str, frozenset[str]]
    entitlement_systems: frozenset[str]
    """Systems whose entitlement export the control config declares
    (`entitlements:` on the population). R003-R005 evaluate only these:
    the scope is control configuration, not a system name in rule code
    (PLAN.md T1.14.2)."""


def load_service_account_register(path: Path) -> frozenset[tuple[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return frozenset((row["system"], row["account_id"]) for row in csv.DictReader(handle))


def load_privileged_catalog(path: Path) -> frozenset[tuple[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return frozenset((row["system"], row["entitlement"]) for row in csv.DictReader(handle))


def load_department_entitlement_map(path: Path) -> dict[str, frozenset[str]]:
    mapping: dict[str, set[str]] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row in csv.DictReader(handle):
            mapping.setdefault(row["department"], set()).add(row["entitlement"])
    return {department: frozenset(entitlements) for department, entitlements in mapping.items()}


def enrich_privileged(
    entitlements: list[Entitlement], privileged_catalog: frozenset[tuple[str, str]]
) -> list[Entitlement]:
    """Return new Entitlement instances with `privileged` set from the
    catalog -- never from the source system, which cannot report it
    (see Entitlement.privileged's docstring, PLAN.md T1.5)."""
    return [
        entitlement.model_copy(
            update={
                "privileged": (entitlement.system, entitlement.entitlement) in privileged_catalog
            }
        )
        for entitlement in entitlements
    ]


def _group_by_account(entitlements: list[Entitlement]) -> dict[tuple[str, str], list[Entitlement]]:
    grouped: dict[tuple[str, str], list[Entitlement]] = {}
    for entitlement in entitlements:
        grouped.setdefault((entitlement.system, entitlement.account_id), []).append(entitlement)
    return grouped


def build_rule_context(
    *,
    as_of_date: date,
    dormant_days: int,
    identities: list[Identity],
    accounts: list[Account],
    match_records: list[MatchRecord],
    entitlements_p1: list[Entitlement],
    entitlements_p0: list[Entitlement],
    privileged_catalog: frozenset[tuple[str, str]],
    service_register: frozenset[tuple[str, str]],
    department_entitlement_map: dict[str, frozenset[str]],
    entitlement_systems: frozenset[str],
) -> RuleContext:
    return RuleContext(
        as_of_date=as_of_date,
        dormant_days=dormant_days,
        identities_by_id={identity.identity_id: identity for identity in identities},
        accounts_by_key={(account.system, account.account_id): account for account in accounts},
        match_by_key={(match.system, match.account_id): match for match in match_records},
        entitlements_p1=_group_by_account(enrich_privileged(entitlements_p1, privileged_catalog)),
        entitlements_p0=_group_by_account(enrich_privileged(entitlements_p0, privileged_catalog)),
        service_register=service_register,
        department_entitlement_map=department_entitlement_map,
        entitlement_systems=entitlement_systems,
    )


def matched_identity(context: RuleContext, key: tuple[str, str]) -> Identity | None:
    match = context.match_by_key.get(key)
    if match is None or match.match_status != MATCHED or match.identity_id is None:
        return None
    return context.identities_by_id.get(match.identity_id)
