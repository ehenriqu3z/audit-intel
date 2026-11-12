"""Seeded synthetic data generator, answer key and decision simulator used
to prove the engine on data that is never real. See PLAN.md T1.4."""

from auditintel.synthetic.generator import GenerationSummary, generate, generate_decisions
from auditintel.synthetic.packet_decisions import simulate_packet_decisions

__all__ = ["GenerationSummary", "generate", "generate_decisions", "simulate_packet_decisions"]
