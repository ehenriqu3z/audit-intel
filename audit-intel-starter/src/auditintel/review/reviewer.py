"""Reviewer assignment (PLAN.md T1.9): manager-of-record for standard
accounts, the application owner for service accounts and privileged
entitlements, and a defined escalation path when no sound manager-based
assignment exists at all.

A well-formed org chart never has an identity managing itself, so
self-review cannot arise from normal hierarchy data -- it can only arise
from a data-integrity defect (a self-referential `manager` field) or a
missing manager entirely. Both are "no sound reviewer available," not
"guess one anyway": this module never assigns an account holder to
review their own account, even transiently, and always escalates to a
named fallback instead (CLAUDE.md rule 6).
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path

from auditintel.model import Account, Identity

FALLBACK_REVIEWER_EMAIL = "control-owner@example.com"
"""Used only when no manager-based assignment is sound: no manager on
file, or a self-referential manager record. Not a real mailbox -- a
placeholder naming the escalation path, consistent with CLAUDE.md rule 3
(synthetic-only data, @example.com)."""


def load_application_owner_map(path: Path) -> dict[str, str]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {row["system"]: row["owner_email"] for row in csv.DictReader(handle)}


@dataclass(frozen=True)
class ReviewerAssignment:
    reviewer: str
    escalated: bool
    escalation_reason: str | None
    original_reviewer: str | None


def assign_reviewer(
    *,
    account: Account,
    identity: Identity | None,
    is_privileged: bool,
    application_owner_map: dict[str, str],
) -> ReviewerAssignment:
    """One account's reviewer, per `docs/audit/control-narrative.md`:
    privileged entitlements and service accounts go to the application
    owner; everything else goes to the account holder's manager of
    record, unless that assignment is unsound (no manager, or a
    self-referential one), in which case it escalates to a named
    fallback and is logged as such.
    """
    if is_privileged or account.account_type == "service" or identity is None:
        return ReviewerAssignment(
            reviewer=application_owner_map[account.system],
            escalated=False,
            escalation_reason=None,
            original_reviewer=None,
        )

    manager_id = identity.manager
    if manager_id is None:
        return ReviewerAssignment(
            reviewer=FALLBACK_REVIEWER_EMAIL,
            escalated=True,
            escalation_reason="no_manager",
            original_reviewer=None,
        )
    if manager_id == identity.identity_id:
        # Self-review: the account holder's own manager field points to
        # themself. There is no sound further escalation to derive from
        # this record (it is self-referential by definition), so this
        # escalates to the named fallback rather than guessing.
        return ReviewerAssignment(
            reviewer=FALLBACK_REVIEWER_EMAIL,
            escalated=True,
            escalation_reason="self_review",
            original_reviewer=manager_id,
        )
    return ReviewerAssignment(
        reviewer=manager_id, escalated=False, escalation_reason=None, original_reviewer=None
    )
