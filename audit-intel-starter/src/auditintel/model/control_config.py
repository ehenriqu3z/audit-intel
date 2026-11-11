"""ControlConfig: the single source of truth for one control's run, so
that system-specific detail (populations, filters, rule parameters,
reference data) lives in YAML, not in engine code (CLAUDE.md rule 8).

Schema violations here are meant to fail loudly and early: a missing
field, an unrecognized rule pack, or a scoping filter with no rationale
should never reach the engine pipeline (PLAN.md T1.6+) as a silent
default. Reference-data *governance* (approval metadata, staleness) is
validated separately via `model.reference_data`, since it requires reading
files beyond the config YAML itself.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

KNOWN_RULE_PACKS = {"uar_core"}
"""Rule packs this engine can run. PLAN.md T1.8 builds the real rule
registry; until then, this is the forward-declared allow-list that keeps
'an unknown rule pack' a config-validation failure rather than a runtime
surprise two tasks from now."""


class ScopingFilter(BaseModel):
    """One filter narrowing a population, with the rationale an auditor
    needs to judge whether the scoping was appropriate (risk R02)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    field: str
    operator: str
    value: Any
    rationale: str

    @field_validator("rationale")
    @classmethod
    def rationale_must_not_be_blank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("scoping filter rationale must not be blank")
        return value


class EntitlementSourceConfig(BaseModel):
    """A population's entitlement (role) export, for rules that read
    entitlements (R003-R005). Its mapping must target `entitlement`."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    mapping: str
    current_path: str
    prior_path: str


class PopulationConfig(BaseModel):
    """One source system's population: where to pull it from, how to map
    it, and the paths an engine run reconciles across (PLAN.md T1.7).

    Every `*_path` is relative to the run's data root (`--data-dir`,
    default `data/synthetic`). The engine reads exactly these paths
    (PLAN.md T1.14.2); nothing about a population's files is hard-coded.
    """

    model_config = ConfigDict(frozen=True, extra="forbid")

    system: str
    connector: str
    mapping: str
    current_path: str
    prior_path: str | None = None
    follow_up_path: str | None = None
    control_total_path: str
    control_total_key: str
    """Which entry in the control-total file is the independent total for
    `current_path` (e.g. `p1`). Required: never guessed."""
    entitlements: EntitlementSourceConfig | None = None
    scoping_filters: list[ScopingFilter] = Field(default_factory=list)


class ReferenceDataPaths(BaseModel):
    """Paths to the reference data this control relies on. Their approval
    governance is validated by `model.reference_data`, not here."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    service_account_register: str
    privileged_catalog: str
    department_entitlement_map: str
    application_owner_map: str


class ControlConfig(BaseModel):
    """One control's full configuration for one run."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    control_id: str
    control_version: str
    as_of_date: date
    review_window_start: date
    review_window_end: date
    remediation_sla_days: int = Field(gt=0)
    populations: list[PopulationConfig] = Field(min_length=1)
    rule_pack: str
    rule_pack_version: str
    rule_params: dict[str, Any] = Field(default_factory=dict)
    reference_data: ReferenceDataPaths
    escalation_reviewer: str
    """Who reviews an item when no sound manager-based assignment exists
    (no manager on file, or a self-referential manager record). A
    control-owner decision, so it lives here, versioned and hashed with
    the rest of the control, not in engine code (PLAN.md T1.14.5)."""
    review_thresholds: dict[str, Any] = Field(default_factory=dict)
    """Control-owner-defined review-coverage thresholds (PLAN.md T1.10),
    e.g. rubber-stamp detection (`rubber_stamp_min_items`,
    `rubber_stamp_max_median_seconds`). Kept separate from `rule_params`,
    which is scoped to the detection rule pack, not review coverage."""

    @field_validator("escalation_reviewer")
    @classmethod
    def escalation_reviewer_must_be_an_address(cls, value: str) -> str:
        if "@" not in value or value != value.strip():
            raise ValueError(f"escalation_reviewer must be an email address, got {value!r}")
        return value

    @field_validator("rule_pack")
    @classmethod
    def rule_pack_must_be_known(cls, value: str) -> str:
        if value not in KNOWN_RULE_PACKS:
            raise ValueError(f"unknown rule pack: {value!r} (known: {sorted(KNOWN_RULE_PACKS)})")
        return value

    @model_validator(mode="after")
    def review_window_must_not_precede_as_of_date(self) -> ControlConfig:
        if self.review_window_end < self.as_of_date:
            raise ValueError(
                f"review_window_end ({self.review_window_end}) must not be before "
                f"as_of_date ({self.as_of_date})"
            )
        if self.review_window_start > self.review_window_end:
            raise ValueError(
                f"review_window_start ({self.review_window_start}) must not be after "
                f"review_window_end ({self.review_window_end})"
            )
        return self


def load_control_config(path: Path) -> ControlConfig:
    """Load and validate a control config YAML file.

    Any schema violation -- a missing field, an unknown rule pack, a
    filter without a rationale, or an invalid review window -- raises
    rather than falling back to a default (CLAUDE.md rule 6).
    """
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    return ControlConfig.model_validate(raw)
