"""Identity matching: tie every Account to exactly one Identity by
normalized key, and fail closed the moment that isn't possible
(PLAN.md T1.7).

Two distinct failure modes are both "ambiguous," and this module checks
both: the authoritative HRIS source itself containing a duplicate
identity key (a data-integrity problem independent of any account), and
-- the structurally impossible case once the first check passes, but
checked anyway as a second, independent guard -- an account's key
resolving to more than one identity. Guessing which one a reviewer
"probably" meant is exactly the kind of silent default CLAUDE.md rule 6
forbids.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from auditintel.io_utils import write_csv
from auditintel.model import Account, Identity

MATCH_REPORT_FIELDS = ["system", "account_id", "identity_key", "match_status", "identity_id"]

MATCHED = "matched"
UNMATCHED = "unmatched"
AMBIGUOUS = "ambiguous"


class AmbiguousIdentityError(ValueError):
    """A key problem in the authoritative identity source itself, or in
    account-to-identity resolution -- either way, fail the run rather
    than guess which identity was meant."""


@dataclass(frozen=True)
class MatchRecord:
    system: str
    account_id: str
    identity_key: str
    match_status: str
    identity_id: str | None


def build_identity_index(identities: list[Identity]) -> dict[str, list[Identity]]:
    index: dict[str, list[Identity]] = {}
    for identity in identities:
        index.setdefault(identity.identity_id, []).append(identity)
    return index


def ensure_no_duplicate_identities(identities: list[Identity]) -> None:
    """Fail closed if the authoritative identity source has more than one
    identity under the same normalized key -- this is a problem with the
    source itself, independent of whether any account currently
    references the duplicated key.
    """
    index = build_identity_index(identities)
    duplicates = sorted(key for key, group in index.items() if len(group) > 1)
    if duplicates:
        raise AmbiguousIdentityError(
            f"ambiguous identity: duplicate identity key(s) in source: {duplicates}"
        )


def match_accounts(
    system: str, accounts: list[Account], identity_index: dict[str, list[Identity]]
) -> list[MatchRecord]:
    """Never raises -- always produces a full report, including any
    ambiguous or unmatched rows, so the evidence exists before the run is
    failed closed by `ensure_no_ambiguous_matches`.
    """
    records = []
    for account in accounts:
        candidates = identity_index.get(account.identity_key, [])
        if len(candidates) == 0:
            status, identity_id = UNMATCHED, None
        elif len(candidates) == 1:
            status, identity_id = MATCHED, candidates[0].identity_id
        else:
            status, identity_id = AMBIGUOUS, None
        records.append(
            MatchRecord(
                system=system,
                account_id=account.account_id,
                identity_key=account.identity_key,
                match_status=status,
                identity_id=identity_id,
            )
        )
    return records


def ensure_no_ambiguous_matches(records: list[MatchRecord]) -> None:
    ambiguous_keys = sorted({r.identity_key for r in records if r.match_status == AMBIGUOUS})
    if ambiguous_keys:
        raise AmbiguousIdentityError(
            f"ambiguous identity match for key(s): {ambiguous_keys}"
        )


def write_match_report_csv(path: Path, records: list[MatchRecord]) -> None:
    rows = [
        {
            "system": record.system,
            "account_id": record.account_id,
            "identity_key": record.identity_key,
            "match_status": record.match_status,
            "identity_id": record.identity_id,
        }
        for record in records
    ]
    write_csv(path, MATCH_REPORT_FIELDS, rows)
