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
from typing import Any, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from auditintel.model.identity import Identity

REVIEW_REFERENCE_DATA = frozenset({"privileged_catalog", "application_owner_map"})
"""Reference data the review stage reads whatever the rule pack:
privileged accounts route to the application owner (PLAN.md T1.9). A
control config's `reference_data` keys must equal this set, plus the keys
the rule pack declares (PLAN.md T2.2), plus the owner map each
`field_owner` routing step names (PLAN.md T2.3)."""

DECISION_OUTCOMES = ("keep", "remove", "change")
"""The fixed outcomes every configured decision label maps to (PLAN.md
T2.3). Engine logic (remediation, coverage) reads only outcomes, never a
client's wording, so a relabelled control runs the same code."""

REQUIRED_DECISION_OUTCOMES = frozenset({"keep", "remove"})
"""A review must be able both to confirm and to remove access; a label set
missing either could not record the result of the control."""

DecisionOutcome = Literal["keep", "remove", "change"]

RoutingStrategy = Literal["application_owner", "field_owner", "manager", "escalation"]

ROUTING_FIELDS = frozenset(Identity.model_fields) - {
    "identity_id", "manager", "status", "hire_date", "termination_date", "rehire_date",
}
"""Identity attributes a `field_owner` routing step may route on: the
organizational ones (department, prior department, worker type). Excluded:
`identity_id` (the account holder: always self-review), `manager` (has its
own strategy), and lifecycle status and dates (they say whether access is
appropriate, not who owns it)."""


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


class RuleSetting(BaseModel):
    """One rule's client-specific setting (PLAN.md T2.3): enabled or not,
    and any parameter overrides that belong to that rule.

    Disabling a rule narrows what the control detects, exactly as a
    scoping filter narrows what it reviews, so it needs a written
    rationale an auditor can judge, and it is listed in the manifest and
    evidence index. A disabled rule cannot carry parameters (they would
    have no effect, and so could only mislead a reader)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    enabled: bool = True
    params: dict[str, Any] = Field(default_factory=dict)
    rationale: str | None = None

    @model_validator(mode="after")
    def disabling_needs_a_rationale(self) -> RuleSetting:
        if not self.enabled:
            if self.rationale is None or not self.rationale.strip():
                raise ValueError("a disabled rule needs a non-blank rationale")
            if self.params:
                raise ValueError("a disabled rule cannot set params")
        return self


class DecisionLabel(BaseModel):
    """A reviewer-facing decision label (the client's wording) and the
    fixed outcome it means to the engine."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    label: str
    outcome: DecisionOutcome

    @field_validator("label")
    @classmethod
    def label_must_be_clean(cls, value: str) -> str:
        if not value.strip() or value != value.strip():
            raise ValueError(f"decision label must be non-blank with no edge spaces, got {value!r}")
        return value


class RoutingStep(BaseModel):
    """One reviewer-routing strategy, tried in configured order (PLAN.md
    T2.3). `field_owner` routes on an identity attribute (`field`) through
    an approved owner map (`reference`, a `reference_data` key); the other
    strategies take no parameters."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    strategy: RoutingStrategy
    field: str | None = None
    reference: str | None = None

    @model_validator(mode="after")
    def parameters_match_the_strategy(self) -> RoutingStep:
        if self.strategy == "field_owner":
            if not self.field or not self.reference:
                raise ValueError("a field_owner routing step needs both field and reference")
            if self.field not in ROUTING_FIELDS:
                raise ValueError(
                    f"routing field {self.field!r} is not an identity attribute "
                    f"(allowed: {sorted(ROUTING_FIELDS)})"
                )
        elif self.field is not None or self.reference is not None:
            raise ValueError(f"routing strategy {self.strategy} takes no field or reference")
        return self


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
    """Settings for the rule pack, validated against the pack's own
    settings model (PLAN.md T2.2): unknown, missing or mistyped settings
    fail the config."""
    rules: dict[str, RuleSetting] = Field(default_factory=dict)
    """Per-rule client settings (PLAN.md T2.3), keyed by rule ID: enable
    or disable (with rationale) and override parameters that belong to
    that rule. A rule not listed runs, with the pack-level settings. An
    unknown rule ID, or a parameter that is not that rule's, fails."""
    decision_labels: list[DecisionLabel] = Field(min_length=1)
    """The decision wording reviewers use, each mapped to a fixed outcome
    (PLAN.md T2.3). Required: there is no built-in vocabulary to fall back
    on, so a decision outside this list fails ingestion."""
    reviewer_routing: list[RoutingStep] = Field(min_length=2)
    """Ordered reviewer-routing strategies (PLAN.md T2.3). The first
    strategy that yields a reviewer who is not the account holder wins;
    self-review prevention applies after every strategy."""
    reference_data: dict[str, str]
    """Reference-data name to repo-relative path. The keys must be exactly
    `REVIEW_REFERENCE_DATA`, plus the keys the rule pack declares, plus each
    `field_owner` routing step's owner map: a missing key fails, and so does
    an extra one nobody reads (which would otherwise be copied, hashed and
    approval-checked as if it mattered). Approval governance is validated
    by `model.reference_data`, not here."""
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
        # Imported here, not at module top: the rule packs import the
        # common model, so a top-level import would be circular.
        from auditintel.rules.registry import get_rule_pack

        get_rule_pack(value)
        return value

    @model_validator(mode="after")
    def rule_pack_contract_must_hold(self) -> ControlConfig:
        """The config must match the pack it names: same version, settings
        valid under the pack's settings model, and reference-data keys
        equal to what the pack and the review stage read (PLAN.md T2.2)."""
        from auditintel.rules.registry import get_rule_pack

        pack = get_rule_pack(self.rule_pack)
        if self.rule_pack_version != pack.version:
            raise ValueError(
                f"rule_pack_version {self.rule_pack_version!r} does not match rule pack "
                f"{pack.name} version {pack.version!r} in this engine"
            )
        pack.resolve_settings(
            self.rule_params, self.rule_overrides(), disabled=frozenset(self.disabled_rules())
        )

        expected = REVIEW_REFERENCE_DATA | pack.reference_data | self.routing_references()
        missing = sorted(expected - self.reference_data.keys())
        extra = sorted(self.reference_data.keys() - expected)
        if missing or extra:
            raise ValueError(
                f"reference_data keys do not match rule pack {pack.name} and the review stage: "
                f"missing {missing}, unexpected {extra}"
            )
        names = [Path(path).name for path in self.reference_data.values()]
        if len(set(names)) != len(names):
            # Each file is copied into the run as inputs/reference/<name>;
            # two files with one name would overwrite each other's evidence.
            raise ValueError(f"reference_data file names must be unique, got {sorted(names)}")
        return self

    @field_validator("decision_labels")
    @classmethod
    def decision_labels_must_be_unambiguous(cls, value: list[DecisionLabel]) -> list[DecisionLabel]:
        """Labels are unique ignoring case (so `Retain` and `retain` cannot
        mean different things), and the set can record both keeping and
        removing access."""
        folded = [label.label.casefold() for label in value]
        duplicates = sorted({f for f in folded if folded.count(f) > 1})
        if duplicates:
            raise ValueError(f"decision labels must be unique (ignoring case): {duplicates}")
        missing = sorted(REQUIRED_DECISION_OUTCOMES - {label.outcome for label in value})
        if missing:
            raise ValueError(f"decision_labels map no label to outcome(s) {missing}")
        return value

    @field_validator("reviewer_routing")
    @classmethod
    def routing_must_be_complete(cls, value: list[RoutingStep]) -> list[RoutingStep]:
        """Every item must end up with a reviewer, and privileged or
        service access always goes to the application owner first
        (control narrative): so the list starts with `application_owner`,
        ends with `escalation`, and names each strategy once (a
        `field_owner` once per field)."""
        if value[0].strategy != "application_owner":
            raise ValueError("reviewer_routing must start with application_owner")
        if value[-1].strategy != "escalation":
            raise ValueError("reviewer_routing must end with escalation")
        keys = [(step.strategy, step.field) for step in value]
        duplicates = sorted({str(k) for k in keys if keys.count(k) > 1})
        if duplicates:
            raise ValueError(f"reviewer_routing repeats a step: {duplicates}")
        return value

    def disabled_rules(self) -> dict[str, str]:
        """Rule ID to written rationale, for every rule this control turns off."""
        return {
            rule_id: setting.rationale or ""
            for rule_id, setting in sorted(self.rules.items())
            if not setting.enabled
        }

    def rule_overrides(self) -> dict[str, dict[str, Any]]:
        """Rule ID to the parameters this control overrides for that rule."""
        return {
            rule_id: dict(setting.params)
            for rule_id, setting in sorted(self.rules.items())
            if setting.params
        }

    def decision_outcomes(self) -> dict[str, str]:
        """Configured label to fixed outcome."""
        return {label.label: label.outcome for label in self.decision_labels}

    def routing_references(self) -> frozenset[str]:
        """Reference-data keys the `field_owner` routing steps read."""
        return frozenset(
            step.reference for step in self.reviewer_routing if step.reference is not None
        )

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
