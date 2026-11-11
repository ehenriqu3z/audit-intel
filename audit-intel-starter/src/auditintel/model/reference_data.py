"""Reference-data governance: the service-account register, privileged
entitlement catalog, department-to-entitlement map and application-owner
map are themselves IPE (CLAUDE.md: "Reference data governance"). Each must
carry version, approval and effective-date metadata, and that metadata
must still be in force as of the control's `as_of_date` -- stale or
unapproved reference data is a fail-closed condition (risk R07,
attribute A12), not a warning.

Each reference data file `<name>.csv` is accompanied by a sidecar
`<name>.meta.yaml` carrying this metadata. The sidecar is separate from
the data file so the data can be regenerated (T1.4) without silently
losing or having to re-type its approval record.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict


class ReferenceDataMetadata(BaseModel):
    """The approval header a piece of reference data must carry.

    `approved_by` is a role (e.g. "IT Security Manager"), not a named
    individual -- reference-data approval is a control responsibility
    tied to a role, not a personal attestation (and CLAUDE.md forbids
    treating any name here as real-person data).
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    version: str
    approved_by: str
    approved_on: date
    effective_through: date


def metadata_path_for(data_path: Path) -> Path:
    """The expected sidecar metadata path for a reference data file."""
    return data_path.with_name(f"{data_path.stem}.meta.yaml")


def load_reference_data_metadata(data_path: Path) -> ReferenceDataMetadata:
    """Load and validate a reference data file's approval metadata.

    Fails closed (raises) if the sidecar is missing or any required field
    is absent -- there is no default "unapproved but allowed" state.
    """
    meta_path = metadata_path_for(data_path)
    if not meta_path.exists():
        raise FileNotFoundError(
            f"reference data '{data_path}' is missing its approval metadata file: {meta_path}"
        )
    raw = yaml.safe_load(meta_path.read_text(encoding="utf-8")) or {}
    return ReferenceDataMetadata.model_validate(raw)


def ensure_reference_data_effective(metadata: ReferenceDataMetadata, as_of_date: date) -> None:
    """Fail closed if reference data is not effective as of `as_of_date`:
    approved on or before it, and effective through on or after it.

    A register approved last year but whose `effective_through` has
    already passed must not be used for this period's determinations --
    using it would mean the control relied on reference data nobody
    currently stands behind.
    """
    if metadata.approved_on > as_of_date:
        raise ValueError(
            f"reference data was not yet approved: approved_on {metadata.approved_on} "
            f"is after as_of_date {as_of_date}"
        )
    if metadata.effective_through < as_of_date:
        raise ValueError(
            f"reference data is stale: effective_through {metadata.effective_through} "
            f"is before as_of_date {as_of_date}"
        )
