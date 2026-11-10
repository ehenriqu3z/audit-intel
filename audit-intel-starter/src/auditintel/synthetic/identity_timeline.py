"""Resolves a PlannedIdentity's status/department as they would have
appeared in a raw HRIS extract taken on a specific date (P0, P1 or P2).

This is what makes the terminated-but-active (R001) and rehire scenarios
coherent across periods without hand-writing three near-duplicate rows per
identity: termination and rehire are dated events, and each period's
extract simply reflects what was true as of that period's snapshot date.
"""

from __future__ import annotations

from datetime import date

from auditintel.synthetic.plan import PlannedIdentity


def resolve_identity_as_of(
    identity: PlannedIdentity, as_of: date
) -> tuple[str, date | None, date | None]:
    """Return (status, termination_date_shown, rehire_date_shown) as they
    would appear in an extract taken on `as_of`."""
    if identity.termination_date is not None and identity.termination_date <= as_of:
        if identity.rehire_date is not None and identity.rehire_date <= as_of:
            return identity.status, identity.termination_date, identity.rehire_date
        return "terminated", identity.termination_date, None
    # Not yet terminated as of this snapshot (or never terminates): show the
    # base status, and any termination_date as a forward-dated plan if set
    # (e.g. a contractor's known future end date; CLAUDE.md rule 3 means
    # this must never be mistaken for an already-terminated identity).
    return identity.status, identity.termination_date, None


def department_as_of(identity: PlannedIdentity, period: str) -> str:
    """P0 shows `prior_department` if set (the mover hadn't moved yet);
    P1 and P2 show the current `department`."""
    if identity.prior_department and period == "p0":
        return identity.prior_department
    return identity.department
