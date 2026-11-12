"""Reviewer assignment (PLAN.md T1.9, made configurable in T2.3): an
ordered list of routing strategies from the control config, tried in
turn until one yields a sound reviewer.

The strategies:

- `application_owner`: privileged access, service accounts and accounts
  with no matched identity go to the system's application owner (from the
  approved application owner map). Always first (enforced by the config).
- `field_owner`: the owner of the account holder's value for a configured
  identity attribute (for example a business unit), via an approved owner
  map named in the config. A value missing from the map fails closed: it
  never falls through to the next strategy, because "nobody owns this
  business unit" is a reference-data gap to fix, not a routing choice.
- `manager`: the account holder's manager of record.
- `escalation`: the control's configured `escalation_reviewer`. Always last.

Self-review prevention applies after every strategy: a candidate who is
the account holder is rejected, recorded as `self_review`, and the next
strategy is tried. A well-formed org chart never makes anyone their own
manager, so this can only arise from a data-integrity defect, and the
module never assigns an account holder to their own account, even
transiently (CLAUDE.md rule 6). Which attribute routes, and through which
map, is config (CLAUDE.md rule 8): no routing field is named here.
"""

from __future__ import annotations

import csv
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from auditintel.model import Account, Identity, RoutingStep

OWNER_COLUMN = "owner_email"
FIELD_OWNER_KEY_COLUMN = "value"


class RoutingError(ValueError):
    """No sound reviewer can be derived from the configured routing and the
    approved reference data. Fails the run: an item without a reviewer
    would leave the review population incomplete."""


def _load_owner_csv(path: Path, key_column: str) -> dict[str, str]:
    owners: dict[str, str] = {}
    with path.open(encoding="utf-8", newline="") as handle:
        for row_index, row in enumerate(csv.DictReader(handle), start=1):
            key = (row.get(key_column) or "").strip()
            owner = (row.get(OWNER_COLUMN) or "").strip()
            if not key or not owner:
                raise RoutingError(f"{path}:{row_index}: blank {key_column} or {OWNER_COLUMN}")
            if key in owners:
                raise RoutingError(f"{path}:{row_index}: duplicate {key_column} {key!r}")
            owners[key] = owner
    return owners


def load_application_owner_map(path: Path) -> dict[str, str]:
    """System to application owner. Duplicate or blank rows fail closed."""
    return _load_owner_csv(path, "system")


def load_field_owner_map(path: Path) -> dict[str, str]:
    """Attribute value (column `value`) to owner, for a `field_owner`
    routing step. Duplicate or blank rows fail closed."""
    return _load_owner_csv(path, FIELD_OWNER_KEY_COLUMN)


@dataclass(frozen=True)
class ReviewerAssignment:
    reviewer: str
    escalated: bool
    escalation_reason: str | None
    original_reviewer: str | None


@dataclass(frozen=True)
class _Candidate:
    reviewer: str | None
    pass_reason: str | None = None
    """Why the strategy yielded no reviewer, when that is worth recording
    (e.g. `no_manager`); None when the strategy simply does not apply."""


def _application_owner(
    account: Account, identity: Identity | None, is_privileged: bool,
    application_owner_map: Mapping[str, str],
) -> _Candidate:
    if not (is_privileged or account.account_type == "service" or identity is None):
        return _Candidate(None)
    if account.system not in application_owner_map:
        raise RoutingError(f"no application owner for system {account.system!r}")
    return _Candidate(application_owner_map[account.system])


def _field_owner(
    step: RoutingStep, identity: Identity | None, field_owner_maps: Mapping[str, Mapping[str, str]]
) -> _Candidate:
    if identity is None:
        return _Candidate(None)
    if step.field is None or step.reference is None:  # RoutingStep already refuses this
        raise RoutingError("field_owner routing step without field or reference")
    value = getattr(identity, step.field)
    if value is None or not str(value).strip():
        raise RoutingError(
            f"identity {identity.identity_id} has no {step.field} to route on "
            f"(reviewer_routing field_owner via {step.reference})"
        )
    owners = field_owner_maps[step.reference]
    if str(value) not in owners:
        raise RoutingError(
            f"routing field {step.field} value {str(value)!r} (identity "
            f"{identity.identity_id}) is missing from owner map {step.reference}"
        )
    return _Candidate(owners[str(value)])


def _manager(identity: Identity | None) -> _Candidate:
    if identity is None:
        return _Candidate(None)
    if identity.manager is None:
        return _Candidate(None, pass_reason="no_manager")
    return _Candidate(identity.manager)


def assign_reviewer(
    *,
    account: Account,
    identity: Identity | None,
    is_privileged: bool,
    routing: Sequence[RoutingStep],
    application_owner_map: Mapping[str, str],
    escalation_reviewer: str,
    field_owner_maps: Mapping[str, Mapping[str, str]] | None = None,
) -> ReviewerAssignment:
    """One account's reviewer: the first strategy in `routing` that yields
    a reviewer who is not the account holder.

    The assignment is `escalated` when the escalation strategy assigns it,
    or when an earlier candidate was rejected as self-review.
    `escalation_reason` is the first recorded reason (`no_manager`,
    `self_review`), or `no_route` if no strategy applied at all;
    `original_reviewer` is the rejected self-review candidate, if any.
    """
    field_owner_maps = field_owner_maps or {}
    reasons: list[tuple[str, str | None]] = []
    for step in routing:
        if step.strategy == "application_owner":
            candidate = _application_owner(account, identity, is_privileged, application_owner_map)
        elif step.strategy == "field_owner":
            candidate = _field_owner(step, identity, field_owner_maps)
        elif step.strategy == "manager":
            candidate = _manager(identity)
        else:
            candidate = _Candidate(escalation_reviewer)

        if candidate.reviewer is None:
            if candidate.pass_reason:
                reasons.append((candidate.pass_reason, None))
            continue
        if identity is not None and candidate.reviewer == identity.identity_id:
            reasons.append(("self_review", candidate.reviewer))
            continue

        self_review = next((r for r in reasons if r[0] == "self_review"), None)
        if step.strategy == "escalation":
            reason, original = reasons[0] if reasons else ("no_route", None)
            return ReviewerAssignment(candidate.reviewer, True, reason, original)
        if self_review is not None:
            return ReviewerAssignment(candidate.reviewer, True, *self_review)
        return ReviewerAssignment(candidate.reviewer, False, None, None)

    raise RoutingError(
        f"no reviewer for {account.system}/{account.account_id}: every routing strategy "
        "was inapplicable or would have been self-review"
    )
