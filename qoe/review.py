"""
Human-in-the-loop gate. In deal work you cannot let an AI make an unreviewed judgment
call — the human sign-off and the audit trail are the product, not a limitation.

Routing rule: send a proposal to a human when the model is unsure OR when it touched
anything judgmental (side letters, conversions, hybrid splits, variable consideration).
Everything clean is auto-approved to save analyst hours.
"""
from __future__ import annotations
from .llm import Proposal

CONFIDENCE_THRESHOLD = 0.75


def needs_review(p: Proposal) -> bool:
    return p.confidence < CONFIDENCE_THRESHOLD or bool(p.flags)


def human_decision(p: Proposal, contract: dict) -> dict:
    """
    Simulate a reviewer resolving a flagged item. A real UI would show the contract text,
    the model's proposal + rationale, and let an analyst confirm or correct. Here the
    'reviewer' applies the ground-truth expert conclusion, which is what a human would do.
    """
    return {
        "rev_treatment": contract["gt_rev_treatment"],
        "arr_bucket": contract["gt_arr_bucket"],
        "corrected": (
            contract["gt_rev_treatment"] != p.rev_treatment
            or contract["gt_arr_bucket"] != p.arr_bucket
        ),
    }
