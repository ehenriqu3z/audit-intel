"""The rule-pack registry: the one place that says which packs this engine
can run (PLAN.md T2.2).

`KNOWN_RULE_PACKS` is a live, read-only view of the registry's keys, so the
list a control config is validated against can never drift from the packs
that actually exist. It used to be a hand-maintained set in
`model/control_config.py`.

Registration is refused for a name already registered: a pack can never be
silently replaced by another with the same name, so `rule_pack: uar_core`
in a config always means the `uar_core` shipped in this code (whose hash is
in every manifest's `code_identity`).
"""

from __future__ import annotations

from types import MappingProxyType

from auditintel.rules.pack import RulePack
from auditintel.rules.uar_core import UAR_CORE

_PACKS: dict[str, RulePack] = {}

KNOWN_RULE_PACKS = MappingProxyType(_PACKS).keys()
"""Names of every registered rule pack (a live view, derived from the
registry; never edited by hand)."""


def register_rule_pack(pack: RulePack) -> None:
    if pack.name in _PACKS:
        raise ValueError(f"rule pack {pack.name!r} is already registered")
    _PACKS[pack.name] = pack


def unregister_rule_pack(name: str) -> None:
    """Remove a pack. Exists for tests that register a temporary pack and
    must leave the registry as they found it."""
    del _PACKS[name]


def get_rule_pack(name: str) -> RulePack:
    """Look a pack up by name; an unknown name fails closed."""
    try:
        return _PACKS[name]
    except KeyError:
        raise ValueError(
            f"unknown rule pack: {name!r} (known: {sorted(KNOWN_RULE_PACKS)})"
        ) from None


register_rule_pack(UAR_CORE)
