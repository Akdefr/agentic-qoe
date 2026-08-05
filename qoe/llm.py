"""
AGENT 2 — the Classifier. Given FACTS (from the extractor) plus period ACV figures
(from billing), decide: what does this MEAN under ASC 606, and which ARR bucket?

Critically, the classifier does NOT see raw contract text. It reasons over the extractor's
structured output. That is what makes the two-agent split real rather than cosmetic — if
you hand agent 2 the raw text as well, you have not separated reading from reasoning.

The default implementation is a rule-based stub so the demo runs offline with no
credentials. Swap in the ADK version via qoe/adk_adapter.py.
"""
from __future__ import annotations
from dataclasses import dataclass, field

from .extract import ExtractedFacts


@dataclass
class Proposal:
    rev_treatment: str
    arr_bucket: str
    confidence: float
    rationale: str
    flags: list[str] = field(default_factory=list)


class Classifier:
    """Interface. Any model adapter implements propose()."""
    def propose(self, facts: ExtractedFacts, prior_acv: float, current_acv: float) -> Proposal:
        raise NotImplementedError  # pragma: no cover


class RuleBasedClassifier(Classifier):
    """
    Deterministic stand-in for an LLM. Strong on vanilla subscriptions; deliberately
    hesitant and error-prone on the judgmental cases (hybrid splits, side letters), and
    it signals that through low confidence + flags so the human gate can catch it.
    """

    def propose(self, facts: ExtractedFacts, prior_acv: float, current_acv: float) -> Proposal:
        flags: list[str] = []
        conf = 0.95

        # --- ARR bucket: mechanical, driven by the billing figures ---
        if facts.mentions_conversion:
            arr_bucket = "conversion"
            flags.append("possible_perpetual_to_subscription_conversion")
            conf = min(conf, 0.55)
        elif prior_acv == 0 and current_acv > 0:
            arr_bucket = "new"
        elif prior_acv > 0 and current_acv == 0:
            arr_bucket = "churn"
        elif current_acv > prior_acv:
            arr_bucket = "expansion"
        elif 0 < current_acv < prior_acv:
            arr_bucket = "contraction"
        else:
            arr_bucket = "flat"

        # --- Revenue treatment: the judgmental part ---
        if arr_bucket == "conversion":
            rev = "ratable_conversion"
        elif facts.has_usage_component:
            rev = "usage_variable"
            flags.append("variable_consideration_present")
            conf = min(conf, 0.6)
        elif facts.license_model == "subscription":
            rev = "ratable_subscription"
        elif facts.license_model == "perpetual":
            rev = "point_in_time_license"
        else:  # hybrid / unknown — the stub naively guesses, which is often wrong
            rev = "ratable_subscription"
            flags.append("hybrid_license_support_split_uncertain")
            conf = min(conf, 0.5)

        if facts.has_side_letter:
            flags.append("side_letter_needs_human_read")
            conf = min(conf, 0.5)

        # Inherit uncertainty from the reading stage — a shaky extraction should not
        # produce a confident classification.
        conf = min(conf, facts.confidence)

        rationale = (
            f"license_model={facts.license_model}; bucket from prior=${prior_acv:,.0f} / "
            f"current=${current_acv:,.0f}. "
            + ("Non-standard terms flagged for review. " if flags else "Standard terms. ")
        )
        return Proposal(rev_treatment=rev, arr_bucket=arr_bucket,
                        confidence=round(conf, 2), rationale=rationale, flags=flags)
