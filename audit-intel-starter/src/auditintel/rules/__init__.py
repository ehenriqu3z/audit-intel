"""Rule-pack contract, registry and versioned, pure rule-pack functions.
Each rule traces to a written specification in
docs/audit/rule-specifications.md. See PLAN.md T1.8 and T2.2."""

from auditintel.rules.context import (
    RuleContext,
    build_rule_context,
    enrich_privileged,
    load_department_entitlement_map,
    load_privileged_catalog,
    load_service_account_register,
    matched_identity,
)
from auditintel.rules.flag import Flag, FlagsParquetResult, write_flags_csv, write_flags_parquet
from auditintel.rules.pack import RuleFunction, RulePack, RulePackError, RulePackInputs
from auditintel.rules.pipeline import evaluate_control, evaluate_rules
from auditintel.rules.registry import (
    KNOWN_RULE_PACKS,
    get_rule_pack,
    register_rule_pack,
    unregister_rule_pack,
)
from auditintel.rules.uar_core import (
    RULE_PACK_NAME,
    RULE_PACK_VERSION,
    RULE_REGISTRY,
    UAR_CORE,
    UarCoreSettings,
    evaluate_all,
    r001_terminated_but_active,
    r002_orphan_account,
    r003_privileged_and_dormant,
    r004_mover_retained_entitlement,
    r005_entitlement_added_since_prior,
)

__all__ = [
    "KNOWN_RULE_PACKS",
    "RULE_PACK_NAME",
    "RULE_PACK_VERSION",
    "RULE_REGISTRY",
    "UAR_CORE",
    "Flag",
    "FlagsParquetResult",
    "RuleContext",
    "RuleFunction",
    "RulePack",
    "RulePackError",
    "RulePackInputs",
    "UarCoreSettings",
    "build_rule_context",
    "enrich_privileged",
    "evaluate_all",
    "evaluate_control",
    "evaluate_rules",
    "get_rule_pack",
    "load_department_entitlement_map",
    "load_privileged_catalog",
    "load_service_account_register",
    "matched_identity",
    "r001_terminated_but_active",
    "r002_orphan_account",
    "r003_privileged_and_dormant",
    "r004_mover_retained_entitlement",
    "r005_entitlement_added_since_prior",
    "register_rule_pack",
    "unregister_rule_pack",
    "write_flags_csv",
    "write_flags_parquet",
]
