"""Rule pack `uar_core` v1.0.0: R001-R005, each a pure function from
`RuleContext` to a list of `Flag`s, implementing
`docs/audit/rule-specifications.md` exactly (PLAN.md T1.8).

Every rule reads only `RuleContext` -- no file I/O, no connector calls --
so each one is independently testable with hand-built fixtures, and the
DuckDB re-performance (T1.11) can be written from the spec with no risk
of accidentally re-deriving bugs from this file.
"""

from __future__ import annotations

from collections.abc import Callable

from pydantic import BaseModel, ConfigDict, Field

from auditintel.engine import MATCHED, UNMATCHED
from auditintel.rules.context import (
    RuleContext,
    build_rule_context,
    load_department_entitlement_map,
    load_privileged_catalog,
    load_service_account_register,
    matched_identity,
)
from auditintel.rules.flag import Flag
from auditintel.rules.pack import RulePack, RulePackInputs

RULE_PACK_NAME = "uar_core"
RULE_PACK_VERSION = "1.0.0"


def r001_terminated_but_active(context: RuleContext) -> list[Flag]:
    flags = []
    for key, account in context.accounts_by_key.items():
        identity = matched_identity(context, key)
        if identity is None:
            continue
        if account.status == "active" and identity.status == "terminated":
            flags.append(
                Flag(
                    rule_id="R001",
                    rule_version=RULE_PACK_VERSION,
                    system=account.system,
                    account_id=account.account_id,
                    identity_id=identity.identity_id,
                    inputs={
                        "account_status": account.status,
                        "identity_status": identity.status,
                    },
                )
            )
    return flags


def r002_orphan_account(context: RuleContext) -> list[Flag]:
    flags = []
    for key, account in context.accounts_by_key.items():
        match = context.match_by_key.get(key)
        if match is None or match.match_status != UNMATCHED:
            continue
        if key in context.service_register:
            continue
        flags.append(
            Flag(
                rule_id="R002",
                rule_version=RULE_PACK_VERSION,
                system=account.system,
                account_id=account.account_id,
                identity_id=None,
                inputs={"match_status": match.match_status, "registered": False},
            )
        )
    return flags


def r003_privileged_and_dormant(context: RuleContext) -> list[Flag]:
    flags = []
    for key, entitlements in context.entitlements_p1.items():
        system, account_id = key
        if system not in context.entitlement_systems:
            continue
        privileged = [e for e in entitlements if e.privileged]
        if not privileged:
            continue
        account = context.accounts_by_key.get(key)
        if account is None:
            continue

        if account.last_login is None:
            dormant, days_since_login = True, None
        else:
            days_since_login = (context.as_of_date - account.last_login).days
            dormant = days_since_login > context.dormant_days

        if not dormant:
            continue

        match = context.match_by_key.get(key)
        identity_id = match.identity_id if match and match.match_status == MATCHED else None
        flags.append(
            Flag(
                rule_id="R003",
                rule_version=RULE_PACK_VERSION,
                system=system,
                account_id=account_id,
                identity_id=identity_id,
                inputs={
                    "privileged_entitlements": sorted(e.entitlement for e in privileged),
                    "last_login": account.last_login.isoformat() if account.last_login else None,
                    "days_since_login": days_since_login,
                    "dormant_days_threshold": context.dormant_days,
                },
            )
        )
    return flags


def r004_mover_retained_entitlement(context: RuleContext) -> list[Flag]:
    flags = []
    for key, entitlements in context.entitlements_p1.items():
        system, account_id = key
        if system not in context.entitlement_systems:
            continue
        identity = matched_identity(context, key)
        if identity is None:
            continue
        if not identity.prior_department or identity.prior_department == identity.department:
            continue

        prior_allowed = context.department_entitlement_map.get(
            identity.prior_department, frozenset()
        )
        current_allowed = context.department_entitlement_map.get(
            identity.department, frozenset()
        )
        retained = sorted(
            e.entitlement
            for e in entitlements
            if e.entitlement in prior_allowed and e.entitlement not in current_allowed
        )
        if not retained:
            continue

        flags.append(
            Flag(
                rule_id="R004",
                rule_version=RULE_PACK_VERSION,
                system=system,
                account_id=account_id,
                identity_id=identity.identity_id,
                inputs={
                    "prior_department": identity.prior_department,
                    "current_department": identity.department,
                    "retained_entitlements": retained,
                },
            )
        )
    return flags


def r005_entitlement_added_since_prior(context: RuleContext) -> list[Flag]:
    flags = []
    for key, p1_entitlements in context.entitlements_p1.items():
        system, account_id = key
        if system not in context.entitlement_systems:
            continue
        p0_entitlements = context.entitlements_p0.get(key, [])
        p0_names = {e.entitlement for e in p0_entitlements}
        p1_names = {e.entitlement for e in p1_entitlements}
        added = sorted(p1_names - p0_names)
        if not added:
            continue

        match = context.match_by_key.get(key)
        identity_id = match.identity_id if match and match.match_status == MATCHED else None
        flags.append(
            Flag(
                rule_id="R005",
                rule_version=RULE_PACK_VERSION,
                system=system,
                account_id=account_id,
                identity_id=identity_id,
                inputs={
                    "p0_entitlements": sorted(p0_names),
                    "p1_entitlements": sorted(p1_names),
                    "added_entitlements": added,
                },
            )
        )
    return flags


RULE_REGISTRY: dict[str, Callable[[RuleContext], list[Flag]]] = {
    "R001": r001_terminated_but_active,
    "R002": r002_orphan_account,
    "R003": r003_privileged_and_dormant,
    "R004": r004_mover_retained_entitlement,
    "R005": r005_entitlement_added_since_prior,
}


def evaluate_all(context: RuleContext) -> list[Flag]:
    flags: list[Flag] = []
    for rule_id in sorted(RULE_REGISTRY):
        flags.extend(RULE_REGISTRY[rule_id](context))
    return flags


class UarCoreSettings(BaseModel):
    """The settings `uar_core` accepts in a control config's `rule_params`
    (docs/audit/rule-specifications.md, "Parameters"). Strict and closed:
    a missing, misspelled or wrongly typed setting fails config validation
    (PLAN.md T2.2) instead of raising mid-run or being ignored."""

    model_config = ConfigDict(frozen=True, extra="forbid", strict=True)

    dormant_days: int = Field(ge=1)
    """R003: a privileged account dormant for *more than* this many days
    as of `as_of_date` flags; exactly this many does not."""


UAR_CORE_REFERENCE_DATA = frozenset(
    {"service_account_register", "privileged_catalog", "department_entitlement_map"}
)
"""Reference data `uar_core` reads: R002 (service register), R003
(privileged catalog), R004 (department-to-entitlement map)."""


def build_uar_core_context(inputs: RulePackInputs) -> RuleContext:
    """Assemble `RuleContext` from generic run inputs. The only place the
    pack touches files: the reference-data paths the config supplied for
    the keys this pack declared."""
    settings = inputs.settings
    if not isinstance(settings, UarCoreSettings):
        raise TypeError(f"uar_core expects UarCoreSettings, got {type(settings).__name__}")
    reference = inputs.reference_paths
    return build_rule_context(
        as_of_date=inputs.as_of_date,
        dormant_days=settings.dormant_days,
        identities=inputs.data.identities,
        accounts=inputs.data.accounts,
        match_records=inputs.data.match_records,
        entitlements_p1=inputs.data.all_entitlements_p1(),
        entitlements_p0=inputs.data.all_entitlements_p0(),
        privileged_catalog=load_privileged_catalog(reference["privileged_catalog"]),
        service_register=load_service_account_register(reference["service_account_register"]),
        department_entitlement_map=load_department_entitlement_map(
            reference["department_entitlement_map"]
        ),
        entitlement_systems=inputs.entitlement_systems,
    )


UAR_CORE = RulePack(
    name=RULE_PACK_NAME,
    version=RULE_PACK_VERSION,
    settings_model=UarCoreSettings,
    reference_data=UAR_CORE_REFERENCE_DATA,
    rules=RULE_REGISTRY,
    build_context=build_uar_core_context,
    rule_settings={"R003": frozenset({"dormant_days"})},
)
"""`uar_core` on the `RulePack` contract. Same rule functions, same
registry and same rule-ID evaluation order as `evaluate_all`, so its flags
are unchanged (PLAN.md T2.2: port with no logic change)."""
