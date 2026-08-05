"""
Synthetic SaaS-contract generator for a revenue/retention quality-of-earnings diligence.

Everything here is FAKE. No client or proprietary data is used, which is exactly why
this POC is safe to publish, demo, and push to GitHub. The generator deliberately
injects the messy features that make real QoE work judgmental:

    - side letters (custom discounts, MFN clauses, non-standard renewal terms)
    - perpetual -> subscription conversions
    - hybrid license + support deals
    - usage/variable-consideration components

Each contract ships with a HUMAN-EXPERT ground-truth label (rev_treatment, arr_bucket,
requires_review) so the evaluation harness can score the agent objectively.
"""
from __future__ import annotations
import json, os, random
from dataclasses import dataclass, asdict, field
from typing import Optional

PRODUCTS = [
    ("Analytics Cloud", 120_000),
    ("Data Platform",   240_000),
    ("Security Suite",   90_000),
    ("Automation Hub",   60_000),
]

# Ground-truth revenue-treatment categories (ASC 606, simplified for the POC).
TREATMENTS = [
    "ratable_subscription",       # standard SaaS subscription, recognized over time
    "point_in_time_license",      # perpetual license, recognized at delivery
    "license_plus_ratable_support",  # hybrid: license at a point in time + support over time
    "ratable_conversion",         # perpetual customer converting to subscription
    "usage_variable",             # usage-based / variable consideration
]

ARR_BUCKETS = ["new", "expansion", "contraction", "churn", "flat", "conversion"]


@dataclass
class Contract:
    contract_id: str
    customer: str
    product: str
    license_type: str            # subscription | perpetual | hybrid
    prior_acv: float             # ARR-relevant value in the prior period (0 if new logo)
    current_acv: float           # ARR-relevant value in the current period (0 if churned)
    has_side_letter: bool
    side_letter_note: str
    is_conversion: bool          # perpetual -> subscription this period
    has_usage_component: bool
    contract_text: str
    # ---- ground truth (what a human QoE expert would conclude) ----
    gt_rev_treatment: str
    gt_arr_bucket: str
    gt_requires_review: bool
    # Product-level detail. Contract ACV is the sum of its lines, so every existing
    # contract-level number is unchanged — this only adds granularity underneath.
    #
    # It exists because customer-level ACV cannot distinguish the two things a retention
    # ladder most needs to separate: a customer who dropped one product of three (lost
    # product) from one who left entirely (lost customer), and a customer who bought a NEW
    # product (cross-sell) from one who simply paid more for the same one (upsell). Netted
    # to a single number a cross-sell and an upsell are identical, and that distinction is
    # usually the whole argument about the quality of a company's growth.
    lines: list[dict] = field(default_factory=list)


def _bucket(prior: float, current: float, is_conversion: bool) -> str:
    if is_conversion:
        return "conversion"
    if prior == 0 and current > 0:
        return "new"
    if prior > 0 and current == 0:
        return "churn"
    if current > prior:
        return "expansion"
    if 0 < current < prior:
        return "contraction"
    return "flat"


def _treatment(license_type: str, is_conversion: bool, has_usage: bool) -> str:
    if is_conversion:
        return "ratable_conversion"
    if has_usage:
        return "usage_variable"
    if license_type == "subscription":
        return "ratable_subscription"
    if license_type == "perpetual":
        return "point_in_time_license"
    return "license_plus_ratable_support"  # hybrid


def _split_lines(prior: float, current: float, primary: str, rng: random.Random) -> list[dict]:
    """
    Decompose a contract's ACV into product lines that sum back exactly.

    Deliberately derived AFTER the contract-level figures, never before: the sums are the
    source of truth, so adding this detail cannot move any existing number. It only lets
    the ladder see events that netting hides.

    Patterns produced:
      cross-sell    a line with prior 0 and current > 0, on a customer who already existed
      lost product  a line with prior > 0 and current 0, on a customer who still bills
      up/downsell   a line that moves in either direction
    """
    others = [p for p, _ in PRODUCTS if p != primary]

    # A churned or brand-new customer has no line-level story worth telling — every line
    # moves the same way, so one line carries it.
    if prior == 0 or current == 0:
        return [{"product": primary, "prior_acv": prior, "current_acv": current}]

    # Weighted toward multi-product customers. Only a minority of contracts have both a
    # prior and a current figure at all — the rest are new logos, conversions, or churn,
    # and none of those can carry a cross-sell story. Sampling too thinly here leaves the
    # ladder's cross-sell rung empty on a 20-contract dataset.
    n_extra = rng.choices([0, 1, 2], weights=[0.25, 0.50, 0.25])[0]
    if n_extra == 0:
        return [{"product": primary, "prior_acv": prior, "current_acv": current}]

    extras = rng.sample(others, n_extra)
    lines = [{"product": primary, "prior_acv": 0.0, "current_acv": 0.0}]
    lines += [{"product": p, "prior_acv": 0.0, "current_acv": 0.0} for p in extras]

    # Target DISTINCT lines, so a customer can gain one product and drop another in the
    # same period. That combination is common and is exactly the case that nets to a
    # flat-looking customer while two real events happened underneath. Index 0 is the
    # primary line and is never dropped, so a contract always keeps a continuing product.
    xsell_i = len(lines) - 1 if rng.random() < 0.45 else None
    can_lose = len(lines) > 2 or (len(lines) > 1 and xsell_i is None)
    lost_i = 1 if (can_lose and rng.random() < 0.45) else None
    if lost_i == xsell_i:
        lost_i = None                       # never the same line

    def spread(total, idxs, key):
        w = [rng.uniform(0.5, 1.0) for _ in idxs]
        tot = sum(w)
        for i, wt in zip(idxs, w):
            lines[i][key] = round(total * wt / tot, -2)
        # Force exactness — rounding must never leak into contract-level ACV.
        lines[idxs[0]][key] += total - sum(lines[i][key] for i in idxs)

    spread(prior, [i for i in range(len(lines)) if i != xsell_i], "prior_acv")
    spread(current, [i for i in range(len(lines)) if i != lost_i], "current_acv")

    return [l for l in lines if l["prior_acv"] or l["current_acv"]]


def _contract_text(c: dict) -> str:
    """A short, deliberately-noisy contract blurb the agent must read."""
    lines = [
        f"MASTER SERVICES AGREEMENT — {c['customer']}",
        f"Product: {c['product']}",
        f"Commercial model: {c['license_type'].upper()}",
        f"Annual contract value: ${c['current_acv']:,.0f}",
    ]
    if c["is_conversion"]:
        lines.append(
            "NOTE: Customer is migrating from a previously purchased PERPETUAL license "
            "to an annual SUBSCRIPTION as part of this renewal."
        )
    if c["has_usage_component"]:
        lines.append(
            "Consumption addendum: overages billed quarterly at metered rates "
            "(variable consideration)."
        )
    if c["has_side_letter"]:
        lines.append(f"SIDE LETTER: {c['side_letter_note']}")
    return "\n".join(lines)


def generate(n: int = 20, seed: int = 7) -> list[Contract]:
    rng = random.Random(seed)
    contracts: list[Contract] = []
    for i in range(n):
        product, list_acv = rng.choice(PRODUCTS)
        license_type = rng.choices(
            ["subscription", "perpetual", "hybrid"], weights=[0.6, 0.2, 0.2]
        )[0]

        # Prior-period presence (for the retention waterfall).
        returning = rng.random() < 0.6
        prior_acv = round(list_acv * rng.uniform(0.6, 1.2), -2) if returning else 0.0

        # This-period outcome.
        roll = rng.random()
        if returning and roll < 0.15:
            current_acv = 0.0                       # churn
        elif returning and roll < 0.45:
            current_acv = round(prior_acv * rng.uniform(1.05, 1.6), -2)  # expansion
        elif returning and roll < 0.60:
            current_acv = round(prior_acv * rng.uniform(0.5, 0.95), -2)  # contraction
        elif returning:
            current_acv = prior_acv                 # flat renewal
        else:
            current_acv = round(list_acv * rng.uniform(0.7, 1.3), -2)    # new logo

        is_conversion = license_type == "perpetual" and returning and rng.random() < 0.5
        if is_conversion:
            # A conversion becomes subscription ARR this period; prior perpetual was not ARR.
            license_type = "subscription"
            prior_acv = 0.0
            current_acv = round(list_acv * rng.uniform(0.8, 1.2), -2)

        has_usage = rng.random() < 0.2
        has_side_letter = rng.random() < 0.35
        side_note = ""
        if has_side_letter:
            side_note = rng.choice([
                "12% off list contingent on a 3-year commitment; auto-renew waived.",
                "Most-favored-nation pricing clause tied to a named competitor deal.",
                "Custom co-termination; first 2 months served at no charge (ramp).",
                "Non-standard renewal: uplift capped at CPI, mid-term add-ons at frozen rate.",
            ])

        row = dict(
            customer=f"Customer {chr(65 + (i % 26))}{i//26 if i>=26 else ''}".strip(),
            product=product, license_type=license_type,
            prior_acv=prior_acv, current_acv=current_acv,
            is_conversion=is_conversion, has_usage_component=has_usage,
            has_side_letter=has_side_letter, side_letter_note=side_note,
        )
        row["contract_text"] = _contract_text(row)
        # A DEDICATED rng, seeded per contract — never the main one. Drawing from `rng`
        # here would shift its sequence and silently regenerate every later contract,
        # changing the dataset, invalidating the measured results, and busting the response
        # cache. Adding detail must not move data that already exists.
        row["lines"] = _split_lines(prior_acv, current_acv, product,
                                    random.Random(seed * 7919 + i))

        gt_bucket = _bucket(prior_acv, current_acv, is_conversion)
        gt_treatment = _treatment(license_type, is_conversion, has_usage)
        # A human would insist on reviewing anything non-standard.
        gt_requires_review = bool(has_side_letter or is_conversion or has_usage or license_type == "hybrid")

        contracts.append(Contract(
            contract_id=f"C{i+1:03d}",
            gt_rev_treatment=gt_treatment,
            gt_arr_bucket=gt_bucket,
            gt_requires_review=gt_requires_review,
            **row,
        ))
    return contracts


def write_dataset(contracts: list[Contract], out_dir: str) -> None:
    os.makedirs(os.path.join(out_dir, "contracts"), exist_ok=True)
    for c in contracts:
        with open(os.path.join(out_dir, "contracts", f"{c.contract_id}.json"), "w") as f:
            json.dump(asdict(c), f, indent=2)
    # A flat ground-truth file for auditors/reviewers.
    import csv
    with open(os.path.join(out_dir, "ground_truth.csv"), "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["contract_id", "customer", "gt_rev_treatment", "gt_arr_bucket", "gt_requires_review"])
        for c in contracts:
            w.writerow([c.contract_id, c.customer, c.gt_rev_treatment, c.gt_arr_bucket, c.gt_requires_review])


if __name__ == "__main__":
    cs = generate()
    write_dataset(cs, out_dir=os.path.join(os.path.dirname(__file__), "..", "data"))
    print(f"Generated {len(cs)} synthetic contracts -> data/")
