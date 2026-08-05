"""
AGENT 1 — the Extractor. Reads the contract and answers only: what does it SAY?

It does not decide accounting treatment. That separation is the point: extraction and
judgment have different failure modes, so splitting them makes a wrong answer traceable
to either a READING error or a REASONING error. You cannot debug that in a single agent.

The extractor sees contract text only. It never sees the ACV numbers (those come from
the billing system, not the contract), which keeps its job honest and narrow.
"""
from __future__ import annotations
from dataclasses import dataclass, field


@dataclass
class ExtractedFacts:
    license_model: str          # subscription | perpetual | hybrid | unknown
    mentions_conversion: bool   # perpetual -> subscription language present
    has_usage_component: bool   # metered / variable consideration
    has_side_letter: bool
    side_letter_summary: str
    notable_terms: list[str] = field(default_factory=list)
    confidence: float = 1.0


class Extractor:
    """Interface. Any model adapter implements extract()."""
    def extract(self, contract_text: str) -> ExtractedFacts:  # pragma: no cover
        raise NotImplementedError


class RuleBasedExtractor(Extractor):
    """Offline stand-in for the LLM extractor. Keyword matching over the contract text."""

    def extract(self, contract_text: str) -> ExtractedFacts:
        t = contract_text.lower()
        notable: list[str] = []
        conf = 0.95

        if "commercial model: subscription" in t:
            license_model = "subscription"
        elif "commercial model: perpetual" in t:
            license_model = "perpetual"
        elif "commercial model: hybrid" in t:
            license_model = "hybrid"
        else:
            license_model = "unknown"
            conf = min(conf, 0.4)

        mentions_conversion = "migrating from a previously purchased perpetual" in t
        if mentions_conversion:
            notable.append("perpetual-to-subscription migration language")

        has_usage = "consumption addendum" in t or "variable consideration" in t
        if has_usage:
            notable.append("metered overages / variable consideration")

        has_side = "side letter:" in t
        side_summary = ""
        if has_side:
            # naive: grab the side-letter line
            for line in contract_text.splitlines():
                if line.strip().lower().startswith("side letter:"):
                    side_summary = line.split(":", 1)[1].strip()
                    break
            notable.append("side letter present")
            conf = min(conf, 0.7)   # the stub can read that it exists, not what it implies

        return ExtractedFacts(
            license_model=license_model,
            mentions_conversion=mentions_conversion,
            has_usage_component=has_usage,
            has_side_letter=has_side,
            side_letter_summary=side_summary,
            notable_terms=notable,
            confidence=round(conf, 2),
        )
