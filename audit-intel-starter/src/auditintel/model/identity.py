"""The Identity model: the common-model representation of a person, sourced
from the authoritative HRIS (`docs/audit/control-narrative.md`).

Every Account is matched back to exactly one Identity by normalized key
(PLAN.md T1.7). Keeping Identity system-agnostic -- no HRIS-specific column
names or status codes -- is what lets a new HR system plug in later with
only a new mapping file (CLAUDE.md rule 8), not a code change.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

IdentityStatus = Literal["active", "terminated", "leave_of_absence"]
"""Canonical, post-mapping status. Raw source synonyms (e.g. 'A'/'I'/'L',
or 'on leave') are resolved to one of these by a connector's mapping file,
not here -- an unrecognized raw value must fail the connector's strict
mode (PLAN.md T1.5), not silently become one of these defaults."""

WorkerType = Literal["employee", "contractor"]


class Identity(BaseModel):
    """A person as known to the authoritative HRIS, independent of any
    downstream account or entitlement they hold.

    Audit purpose: this is the anchor for "was this account's holder still
    employed/engaged when the account was active?" (rule R001) and for
    reviewer assignment by manager (control-narrative.md, A07).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    identity_id: str
    status: IdentityStatus
    hire_date: date
    termination_date: date | None = None
    rehire_date: date | None = None
    department: str
    prior_department: str | None = None
    manager: str | None = None
    """identity_id of this identity's manager of record, or None for a
    top-level role with no manager (e.g. the CEO)."""
    worker_type: WorkerType
