"""The run pipeline that orchestrates extraction, normalization,
reconciliation, rule evaluation and evidence writing for one control run."""

from auditintel.engine.matching import (
    AMBIGUOUS,
    MATCHED,
    UNMATCHED,
    AmbiguousIdentityError,
    MatchRecord,
    build_identity_index,
    ensure_no_ambiguous_matches,
    ensure_no_duplicate_identities,
    match_accounts,
    write_match_report_csv,
)
from auditintel.engine.reconcile import (
    ReconciliationError,
    ReconciliationHop,
    ReconciliationResult,
    ensure_reconciled,
    reconcile,
    write_reconciliation_csv,
)
from auditintel.engine.scoping import (
    ExclusionRecord,
    UnsupportedFilterOperatorError,
    apply_scoping_filters,
    write_exclusions_csv,
)

__all__ = [
    "AMBIGUOUS",
    "MATCHED",
    "UNMATCHED",
    "AmbiguousIdentityError",
    "ExclusionRecord",
    "MatchRecord",
    "ReconciliationError",
    "ReconciliationHop",
    "ReconciliationResult",
    "UnsupportedFilterOperatorError",
    "apply_scoping_filters",
    "build_identity_index",
    "ensure_no_ambiguous_matches",
    "ensure_no_duplicate_identities",
    "ensure_reconciled",
    "match_accounts",
    "reconcile",
    "write_exclusions_csv",
    "write_match_report_csv",
    "write_reconciliation_csv",
]
