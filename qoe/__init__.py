"""Agentic QoE — contract-intelligence agent for revenue/retention diligence."""
__version__ = "0.1.0"


class RunAborted(RuntimeError):
    """
    A condition that ends the whole run, as distinct from one contract failing.

    The orchestrator deliberately degrades a failed contract to the human gate and keeps
    going — one bad response should cost one contract's automation, not the batch. But
    that tolerance is wrong for conditions that will recur on every remaining call:
    an exhausted daily quota or a spent call budget are not per-contract problems, and
    continuing would print the same error nineteen more times while burning wall-clock and,
    worse, making a quota problem look like a model problem.

    Adapters raise this for run-level conditions. The orchestrator lets it through.
    Living here, in the package root, so the orchestrator can recognise it without
    importing any particular adapter — agent.py must stay adapter-agnostic.
    """
