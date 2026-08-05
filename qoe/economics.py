"""
What does this actually cost, and what does it save?

A working demo proves the thing runs. It does not answer the question that decides whether
anyone deploys it: at what volume does automating contract review pay for itself, and what
happens to that answer when the model gets a call wrong?

The arithmetic here is deliberately simple and every input is a named, overridable
assumption rather than a constant buried in a formula. That is the point — the output is
not a number, it is a number you can argue with. Anyone reading it should be able to say
"our analysts cost more than that" and change one line.

Costs modelled:
    model inference   per contract, both agents, at published token prices
    analyst review    the minutes a human spends on each escalated item
    rework            the cost of an error that escapes the gate and is found later

That third line is the one people forget, and it is usually the largest. An error caught by
a reviewer costs a few minutes. The same error found by a client in a data room costs a
re-issued schedule, a credibility hit, and sometimes the engagement.
"""
from __future__ import annotations
from dataclasses import dataclass, asdict


@dataclass
class Assumptions:
    """Every input a reader might disagree with, in one place."""

    # --- model cost -------------------------------------------------------------------
    # Published rates for a small/fast tier model, per million tokens. Both agents run per
    # contract; the classifier's prompt is small because it never sees the contract text —
    # a cost consequence of the architecture, not just a design one.
    input_per_mtok: float = 0.10
    output_per_mtok: float = 0.40
    tokens_in_extract: int = 900        # contract text + instruction
    tokens_out_extract: int = 220
    tokens_in_classify: int = 420       # structured facts only, no raw text
    tokens_out_classify: int = 180

    # --- human cost -------------------------------------------------------------------
    analyst_rate_hr: float = 85.0       # loaded cost, not billing rate
    review_minutes: float = 6.0         # minutes to review one escalated item
    manual_minutes: float = 14.0        # minutes to classify one contract from scratch

    # --- error cost -------------------------------------------------------------------
    # An escaped error is one that reached the financials with no human check. Costed at
    # rework plus the schedule re-issue it triggers, NOT at the value of the contract.
    escaped_error_cost: float = 2_500.0


def per_contract_model_cost(a: Assumptions) -> float:
    tin = a.tokens_in_extract + a.tokens_in_classify
    tout = a.tokens_out_extract + a.tokens_out_classify
    return (tin / 1e6) * a.input_per_mtok + (tout / 1e6) * a.output_per_mtok


def analyse(n_contracts: int, auto_share: float, escaped_rate: float,
            a: Assumptions | None = None) -> dict:
    """
    Compare a fully manual baseline against the assisted pipeline.

    `auto_share`    fraction cleared without a human (measured: 0.40)
    `escaped_rate`  wrong answers per contract that reach the financials (measured: 0.0)
    """
    a = a or Assumptions()

    manual_hours = n_contracts * a.manual_minutes / 60
    manual_cost = manual_hours * a.analyst_rate_hr

    reviewed = n_contracts * (1 - auto_share)
    review_hours = reviewed * a.review_minutes / 60
    model_cost = n_contracts * per_contract_model_cost(a)
    review_cost = review_hours * a.analyst_rate_hr
    error_cost = n_contracts * escaped_rate * a.escaped_error_cost
    assisted_cost = model_cost + review_cost + error_cost

    return {
        "n_contracts": n_contracts,
        "manual_hours": round(manual_hours, 1),
        "manual_cost": round(manual_cost, 2),
        "model_cost": round(model_cost, 2),
        "review_hours": round(review_hours, 1),
        "review_cost": round(review_cost, 2),
        "error_cost": round(error_cost, 2),
        "assisted_cost": round(assisted_cost, 2),
        "saving": round(manual_cost - assisted_cost, 2),
        "hours_saved": round(manual_hours - review_hours, 1),
        "cost_per_contract_manual": round(manual_cost / n_contracts, 2) if n_contracts else 0,
        "cost_per_contract_assisted": round(assisted_cost / n_contracts, 2) if n_contracts else 0,
        "model_share_of_assisted": (round(model_cost / assisted_cost, 4) if assisted_cost else None),
    }


def breakeven_escaped_rate(auto_share: float, a: Assumptions | None = None) -> float:
    """
    How many escaped errors before the pipeline costs more than doing it by hand?

    This is the number that matters to whoever signs off. Throughput gains are easy to
    quote; the honest question is how much accuracy you can lose before the saving is
    wiped out. Per contract:

        manual  = manual_minutes  x rate
        assisted = model + (1 - auto) x review_minutes x rate + escaped_rate x error_cost

    Solve for the escaped_rate that makes them equal.
    """
    a = a or Assumptions()
    manual = a.manual_minutes / 60 * a.analyst_rate_hr
    review = (1 - auto_share) * a.review_minutes / 60 * a.analyst_rate_hr
    model = per_contract_model_cost(a)
    headroom = manual - review - model
    return max(0.0, headroom / a.escaped_error_cost)


def summary(auto_share: float, escaped_rate: float, a: Assumptions | None = None) -> dict:
    a = a or Assumptions()
    return {
        "assumptions": asdict(a),
        "per_contract_model_cost": round(per_contract_model_cost(a), 6),
        "scales": [analyse(n, auto_share, escaped_rate, a) for n in (20, 1_000, 10_000)],
        "breakeven_escaped_rate": round(breakeven_escaped_rate(auto_share, a), 5),
    }
