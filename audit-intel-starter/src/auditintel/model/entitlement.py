"""The Entitlement model: a specific permission or role held by an
Account (e.g. an ERP role, a directory group membership).

Privilege is tracked per entitlement, not per account, because a single
account can hold a mix of ordinary and privileged entitlements -- rule
R003 (privileged and dormant) and R005 (entitlement added since baseline)
both operate at this granularity.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class Entitlement(BaseModel):
    """A single entitlement held by an account in one system."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    system: str
    account_id: str
    entitlement: str
    privileged: bool
