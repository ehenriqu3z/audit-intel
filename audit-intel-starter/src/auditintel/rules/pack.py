"""The `RulePack` contract: what any detection rule pack must declare so the
engine can run it without knowing anything about it (PLAN.md T2.2).

A pack declares, up front and in code that is hashed into every run's
`code_identity`:

- its **name** and **version** (the control config must name both, and a
  version mismatch fails config validation rather than running different
  logic from what the control owner approved);
- a **settings model** (pydantic, `extra="forbid"`), so a misspelled or
  unknown setting such as `dormant_dayz` fails the config instead of being
  silently ignored while the rule runs on a default;
- the **reference-data keys** it reads, so the control config must supply
  exactly those (plus what the review stage needs) and nothing unexplained;
- its **rule registry** (rule ID to pure function), and a function that
  builds the pack's own context from generic run inputs.

The engine, evidence and review layers talk only to this contract. Adding
a pack is therefore a change to `rules/` alone, which keeps the change
control footprint of a new pack small and reviewable.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ValidationError

from auditintel.engine.populations import ControlData
from auditintel.rules.flag import Flag

RuleFunction = Callable[[Any], list[Flag]]
"""A rule: a pure function from the pack's own context to its flags."""


class RulePackError(ValueError):
    """A rule pack, or the settings a config gives it, breaks the contract.
    Always fatal: a run never proceeds on a pack it cannot trust."""


@dataclass(frozen=True)
class RulePackInputs:
    """Everything the engine hands a pack: generic, system-agnostic run
    inputs. A pack builds its own context from these and nothing else.

    `reference_paths` holds only the keys the pack declared, resolved to
    files, so a pack cannot quietly read reference data the control config
    did not list for it.
    """

    as_of_date: date
    settings: BaseModel
    data: ControlData
    reference_paths: Mapping[str, Path]
    entitlement_systems: frozenset[str]
    """Systems whose entitlement export the control config declares."""


@dataclass(frozen=True)
class RulePack:
    name: str
    version: str
    settings_model: type[BaseModel]
    reference_data: frozenset[str]
    rules: Mapping[str, RuleFunction]
    build_context: Callable[[RulePackInputs], Any]
    rule_settings: Mapping[str, frozenset[str]] = field(default_factory=dict)
    """Which settings belong to which rule (PLAN.md T2.3), so a control
    config can override a setting under that rule (`rules: {R003: {params:
    {dormant_days: 60}}}`) and nowhere else. A setting no rule claims can
    only be set pack-wide, in `rule_params`."""

    def __post_init__(self) -> None:
        if not self.name.strip() or not self.version.strip():
            raise RulePackError("a rule pack needs a non-blank name and version")
        if not self.rules:
            raise RulePackError(f"rule pack {self.name} registers no rules")
        if self.settings_model.model_config.get("extra") != "forbid":
            raise RulePackError(
                f"rule pack {self.name}: settings model {self.settings_model.__name__} must "
                "set extra='forbid', so an unknown or misspelled setting fails the config"
            )
        unknown_rules = sorted(set(self.rule_settings) - set(self.rules))
        known_settings = set(self.settings_model.model_fields)
        unknown_settings = sorted(
            {s for owned in self.rule_settings.values() for s in owned} - known_settings
        )
        if unknown_rules or unknown_settings:
            raise RulePackError(
                f"rule pack {self.name}: rule_settings names unknown rule(s) {unknown_rules} "
                f"or setting(s) {unknown_settings}"
            )

    def validate_settings(self, raw: Mapping[str, Any]) -> BaseModel:
        """Validate a control config's `rule_params` against this pack's
        settings model. Raises `RulePackError` naming the pack."""
        try:
            return self.settings_model.model_validate(dict(raw))
        except ValidationError as exc:
            raise RulePackError(f"rule pack {self.name} settings are invalid: {exc}") from exc

    def resolve_settings(
        self,
        rule_params: Mapping[str, Any],
        rule_overrides: Mapping[str, Mapping[str, Any]],
        *,
        disabled: frozenset[str] = frozenset(),
    ) -> BaseModel:
        """The effective settings for one control (PLAN.md T2.3): the
        pack-level `rule_params` plus each rule's own overrides, validated
        by the settings model as one set.

        Fails closed on an unknown or disabled rule ID, a parameter that
        does not belong to the rule it is set under, the same setting given
        both pack-wide and per rule (which value wins would be a guess), and
        disabling every rule (a control that detects nothing)."""
        named = set(rule_overrides) | set(disabled)
        unknown = sorted(named - set(self.rules))
        if unknown:
            raise RulePackError(
                f"rule pack {self.name} has no rule(s) {unknown} (rules: {sorted(self.rules)})"
            )
        if set(self.rules) <= disabled:
            raise RulePackError(f"rule pack {self.name}: every rule is disabled")
        merged = dict(rule_params)
        for rule_id in sorted(rule_overrides):
            if rule_id in disabled:
                raise RulePackError(f"rule {rule_id} is disabled but sets params")
            owned = self.rule_settings.get(rule_id, frozenset())
            for key, value in sorted(rule_overrides[rule_id].items()):
                if key not in owned:
                    raise RulePackError(
                        f"rule pack {self.name}: {key!r} is not a setting of rule {rule_id} "
                        f"(its settings: {sorted(owned)})"
                    )
                if key in merged:
                    raise RulePackError(
                        f"rule pack {self.name}: setting {key!r} is given both in rule_params "
                        f"and under rule {rule_id}; set it in one place"
                    )
                merged[key] = value
        return self.validate_settings(merged)

    def evaluate(
        self, inputs: RulePackInputs, *, disabled: frozenset[str] = frozenset()
    ) -> list[Flag]:
        """Run every registered rule not in `disabled`, in rule-ID order.

        Each flag must name a rule this pack registers and carry this
        pack's version; anything else fails closed, so `flags.csv` can
        never attribute a determination to a rule or version that did not
        produce it. An unknown ID in `disabled` fails too.
        """
        unknown = sorted(disabled - set(self.rules))
        if unknown:
            raise RulePackError(f"rule pack {self.name} has no rule(s) {unknown} to disable")
        context = self.build_context(inputs)
        flags: list[Flag] = []
        for rule_id in sorted(set(self.rules) - disabled):
            for flag in self.rules[rule_id](context):
                if flag.rule_id != rule_id or flag.rule_version != self.version:
                    raise RulePackError(
                        f"rule pack {self.name} {self.version}: rule {rule_id} emitted a flag "
                        f"attributed to {flag.rule_id} {flag.rule_version}"
                    )
                flags.append(flag)
        return flags
