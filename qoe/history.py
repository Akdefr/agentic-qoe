"""
The time dimension.

A diligence looks at two or three years of ARR, not one comparison. Everything a reviewer
actually asks for — is retention getting worse, which cohort is leaking, does the trend
turn before or after the new pricing — needs a series. Two data points cannot answer any
of them.

This module builds a monthly product-level ACV series WITHOUT touching the two-agent
pipeline. That separation is deliberate and load-bearing:

    generate.py   contracts + prior/current ACV + product lines   <- unchanged
    the agents    read and classify each contract ONCE            <- unchanged, cache intact
    history.py    expands those figures backwards into 36 months  <- new

A revenue treatment is a property of the contract, not of the month, so the model never
needs to run per period. The classification attaches to the contract and every month of
that customer's history inherits it — which is what lets a reader click a movement in any
period and land on the clause and the reviewer behind it.

The series is generated BACKWARDS from the known present so it is anchored, not simulated:

    month 35  == each line's current_acv   (the period the agents classified)
    month 23  == each line's prior_acv     (the comparison period, 12 months back)

Those anchors are exact. Every measured result already produced stays valid, and the
response cache is untouched, because no input to the agents changed.
"""
from __future__ import annotations
import random
from dataclasses import asdict

N_MONTHS = 36
CURRENT_M = N_MONTHS - 1        # 35 — the period the agents classified
PRIOR_M = CURRENT_M - 12        # 23 — the prior-period comparison


def _month_labels(n: int = N_MONTHS, end_year: int = 2026, end_month: int = 6) -> list[str]:
    out, y, m = [], end_year, end_month
    for _ in range(n):
        out.append(f"{['Jan','Feb','Mar','Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec'][m-1]} {str(y)[2:]}")
        m -= 1
        if m == 0:
            m, y = 12, y - 1
    return list(reversed(out))


def _line_path(prior: float, current: float, rng: random.Random) -> list[float]:
    """
    One product line's monthly ACV, as a step function.

    Subscription run-rate does not drift — it holds flat and jumps on a renewal or
    amendment. Modelling it as smooth monthly drift produces a series that looks plausible
    and behaves wrongly: every month shows a tiny upsell, so the driver decomposition
    fills with noise and the real events stop standing out.
    """
    path = [0.0] * N_MONTHS

    # --- the anchored window, months PRIOR_M..CURRENT_M -----------------------------
    if prior > 0 and current > 0:
        step = rng.randint(PRIOR_M + 1, CURRENT_M)      # renewal/amendment month
        for i in range(PRIOR_M, step):
            path[i] = prior
        for i in range(step, N_MONTHS):
            path[i] = current
    elif prior == 0 and current > 0:                     # new logo, or a cross-sold product
        start = rng.randint(PRIOR_M + 1, CURRENT_M)
        for i in range(start, N_MONTHS):
            path[i] = current
    elif prior > 0 and current == 0:                     # churn, or a dropped product
        end = rng.randint(PRIOR_M + 1, CURRENT_M)
        for i in range(PRIOR_M, end):
            path[i] = prior
    else:
        return path

    # --- history before the comparison period ---------------------------------------
    # Only meaningful for a line that existed at month 23; anything starting later has no
    # earlier history by definition.
    if prior > 0:
        v = prior
        i = PRIOR_M - 1
        # One or two earlier renewals, walking backwards at a slightly lower base so the
        # trend and cohort exhibits show a real path rather than a flat line.
        while i >= 0:
            hold = rng.randint(6, 14)
            v = round(v * rng.uniform(0.80, 0.98), -2)
            for j in range(max(0, i - hold + 1), i + 1):
                path[j] = v
            i -= hold
        # A minority of lines begin inside the window rather than before it.
        if rng.random() < 0.35:
            birth = rng.randint(0, PRIOR_M - 6)
            for j in range(0, birth):
                path[j] = 0.0

    return path


def build_history(contracts, seed: int = 7) -> dict:
    """
    Expand contracts into a monthly product-level fact table.

    Returns {months, facts}, where each fact is one customer-product-month observation:
        {m, contract_id, customer, product, acv}
    """
    facts = []
    for c in contracts:
        d = asdict(c) if not isinstance(c, dict) else c
        cid = d["contract_id"]
        rng = random.Random(seed * 104729 + int(cid[1:]))
        lines = d.get("lines") or [{"product": d.get("product", "(unallocated)"),
                                    "prior_acv": d["prior_acv"],
                                    "current_acv": d["current_acv"]}]
        paths = [_line_path(ln["prior_acv"], ln["current_acv"], rng) for ln in lines]

        # --- temporary lapse -----------------------------------------------------------
        # A customer whose billing stops for a month or two and then resumes. Common in
        # practice (a late renewal, a PO gap, a re-papering) and a genuine trap: booked
        # naively it lands as Lost Customer AND New Customer, overstating churn and new
        # business at the same time, in the same period. The gap must be a CONTRACT-level
        # event — one product pausing is a product change, not a lapse — and it must stay
        # clear of both anchor months or the series stops agreeing with the classified
        # figures.
        if d["prior_acv"] > 0 and d["current_acv"] > 0 and rng.random() < 0.30:
            gap_len = rng.randint(1, 2)
            start = rng.randint(PRIOR_M + 2, CURRENT_M - gap_len - 1)
            if all(p[start - 1] > 0 for p in paths) and all(p[start + gap_len] > 0 for p in paths):
                for p in paths:
                    for m in range(start, start + gap_len):
                        p[m] = 0.0

        for ln, path in zip(lines, paths):
            for m, v in enumerate(path):
                if v > 0:
                    facts.append({"m": m, "contract_id": cid, "customer": d["customer"],
                                  "product": ln["product"], "acv": v})
    return {"months": _month_labels(), "facts": facts}


def verify_anchors(contracts, hist) -> list[str]:
    """
    The anchors are the whole basis for claiming the history is consistent with the
    measured results. Check them rather than assert them in a docstring.
    """
    by_key: dict[tuple, dict[int, float]] = {}
    for f in hist["facts"]:
        by_key.setdefault((f["contract_id"], f["product"]), {})[f["m"]] = f["acv"]

    problems = []
    for c in contracts:
        d = asdict(c) if not isinstance(c, dict) else c
        lines = d.get("lines") or [{"product": d.get("product", "(unallocated)"),
                                    "prior_acv": d["prior_acv"],
                                    "current_acv": d["current_acv"]}]
        for ln in lines:
            series = by_key.get((d["contract_id"], ln["product"]), {})
            got_cur = series.get(CURRENT_M, 0.0)
            got_pri = series.get(PRIOR_M, 0.0)
            if abs(got_cur - ln["current_acv"]) > 0.01:
                problems.append(f'{d["contract_id"]}/{ln["product"]}: month {CURRENT_M} '
                                f'is {got_cur:,.0f}, current_acv is {ln["current_acv"]:,.0f}')
            if abs(got_pri - ln["prior_acv"]) > 0.01:
                problems.append(f'{d["contract_id"]}/{ln["product"]}: month {PRIOR_M} '
                                f'is {got_pri:,.0f}, prior_acv is {ln["prior_acv"]:,.0f}')
    return problems
