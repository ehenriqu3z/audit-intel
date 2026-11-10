"""The Account model: the common-model representation of a login or
account record pulled from any in-scope system (directory, ERP, etc.).

An Account is the unit the review population is built from
(control-narrative.md: "every in-scope account and entitlement"). It
carries `identity_key` -- the normalized key a connector extracted for
matching -- rather than a guaranteed link to an Identity, because an
unmatched or ambiguously matched account is a real, auditable outcome
(rule R002, orphan accounts) and must not be silently discarded.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict

AccountStatus = Literal["active", "inactive"]
AccountType = Literal["standard", "service"]
"""'privileged' is not an account type: privilege is an attribute of an
Entitlement, since one account can hold both privileged and
non-privileged entitlements."""


class Account(BaseModel):
    """A system account as pulled by a connector and normalized into the
    common model (CLAUDE.md: 'a connector plus mapping file into the
    common model' is what keeps the engine system-agnostic).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    system: str
    account_id: str
    identity_key: str
    """The normalized identity key extracted from this account record,
    used downstream for identity matching (PLAN.md T1.7). Presence of a
    key does not imply a successful match -- an orphan account still has
    one, it just fails to match any Identity."""
    status: AccountStatus
    account_type: AccountType
    last_login: date | None = None
    created_date: date
