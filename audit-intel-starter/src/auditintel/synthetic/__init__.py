"""Seeded synthetic data generator, answer key and decision simulator used
to prove the engine on data that is never real. See PLAN.md T1.4."""

from auditintel.synthetic.generator import GenerationSummary, generate, generate_decisions

__all__ = ["GenerationSummary", "generate", "generate_decisions"]
