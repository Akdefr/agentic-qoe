"""
Deterministic finance tools the agent CALLS. It does not compute these with an LLM.

This is the core architecture lesson: use the language model for judgment over messy,
unstructured contracts; use audited, deterministic code for the arithmetic that has to
tie out. An LLM doing ARR math is a liability; a tool doing it is a control.
"""
from __future__ import annotations
from typing import Iterable


def arr_waterfall(rows: Iterable[dict]) -> dict:
    """
    Build a beginning->ending ARR bridge from per-customer prior/current ACV.

    Each row: {customer, prior_acv, current_acv, arr_bucket}
    Returns a bridge whose components reconcile to ending ARR exactly.

    TWO controls run here, and only the second one is worth much:

      1. INTERNAL consistency — the components sum to ending_arr. This is nearly
         tautological, because ending_arr is *computed as* that sum. It catches rounding
         drift and nothing else.

      2. INDEPENDENT tie-out — the bridge's ending_arr must equal the sum of current_acv
         taken straight from the billing figures, a number the bucket labels never touch.

    Control 1 alone is a trap. A contract that genuinely contracted 100k -> 60k but is
    labelled 'flat' matches no branch below, contributes only to beginning, and produces a
    bridge that reconciles perfectly while overstating ending ARR by 40k. That is exactly
    what an out-of-vocabulary bucket from a model degrades into. A bridge can tie out and
    still be wrong; only control 2 notices.
    """
    rows = list(rows)
    beginning = new = expansion = contraction = churn = conversion = 0.0
    for r in rows:
        prior, cur, bucket = r["prior_acv"], r["current_acv"], r["arr_bucket"]
        beginning += prior
        if bucket == "new":
            new += cur
        elif bucket == "expansion":
            expansion += (cur - prior)
        elif bucket == "contraction":
            contraction += (cur - prior)      # negative
        elif bucket == "churn":
            churn += (0 - prior)              # negative
        elif bucket == "conversion":
            conversion += cur                 # perpetual->subscription lands as new ARR
        # 'flat' contributes only to beginning/ending, no movement
    ending = beginning + new + expansion + contraction + churn + conversion
    bridge = {
        "beginning_arr": round(beginning, 2),
        "new": round(new, 2),
        "expansion": round(expansion, 2),
        "contraction": round(contraction, 2),
        "churn": round(churn, 2),
        "conversion": round(conversion, 2),
        "ending_arr": round(ending, 2),
    }
    # Control 1 — internal: components sum to ending. Catches rounding drift.
    check = (bridge["beginning_arr"] + bridge["new"] + bridge["expansion"]
             + bridge["contraction"] + bridge["churn"] + bridge["conversion"])
    assert abs(check - bridge["ending_arr"]) < 0.01, "ARR bridge failed to tie out"

    # Control 2 — independent: ending must equal the billing figures themselves. The
    # bucket labels are not an input to this sum, so a mis-bucketed or unrecognised
    # contract cannot hide behind a bridge that internally reconciles.
    independent = round(sum(r["current_acv"] for r in rows), 2)
    assert abs(independent - bridge["ending_arr"]) < 0.01, (
        f"ARR bridge does not tie to billing: bridge ending {bridge['ending_arr']:,.2f} "
        f"vs sum of current_acv {independent:,.2f}. A contract is in the wrong bucket — "
        f"most likely an unrecognised arr_bucket falling through to 'flat'."
    )
    return bridge


DRIVERS = ["Lost Customer", "Lost Product", "Product Downsell",
           "Product Upsell", "New Product (Cross-Sell)", "New Customer"]

# The time-series decomposition carries two more drivers than the point-in-time one.
# Both exist to stop a temporary gap being scored as a permanent loss: a customer who
# lapses for a month and returns is a billing event, not churn, and booking them as
# Lost + New would overstate both attrition and new business in the same breath.
TS_DRIVERS = ["Lost Customer", "Lost Customer (Temporary)", "Lost Product",
              "Product Downsell", "Product Upsell", "New Product (Cross-Sell)",
              "New Customer (Reclaimed)", "New Customer"]


def _series(facts, n_months):
    """Pivot the fact table into {customer: {product: [acv by month]}} plus customer totals."""
    per_line: dict[str, dict[str, list[float]]] = {}
    for f in facts:
        cust = per_line.setdefault(f["contract_id"], {})
        arr = cust.setdefault(f["product"], [0.0] * n_months)
        arr[f["m"]] += f["acv"]
    totals = {c: [sum(p[m] for p in prods.values()) for m in range(n_months)]
              for c, prods in per_line.items()}
    return per_line, totals


def period_ends(n_months, period="M"):
    """Month indices that close each reporting period."""
    if period == "M":
        return list(range(n_months))
    return [m for m in range(n_months) if (m + 1) % 3 == 0]        # calendar quarters


def retention_summary(row, periods_per_year=None):
    """
    The measures a diligence asks for that a ladder alone does not give.

    Dollar retention says how much revenue stayed. It does not say how many CUSTOMERS
    stayed, and the two diverge in opposite directions depending on who left: lose one
    large account and dollar retention collapses while logo retention barely moves; lose
    a tail of small ones and the reverse. Reporting only the first is how a concentrated
    book gets described as stable.

    `periods_per_year` annualises a single-period rate. Monthly and quarterly rates are
    not comparable to each other or to the annual figure everyone quotes, and putting them
    on the same axis without saying so invites exactly that mistake.
    """
    d, base, begC = row["drivers"], row["beg"], row["begC"]
    lad = ladder_from_drivers(d, base)
    lost_logos = row["counts"].get("Lost Customer", 0)
    temp_logos = row["counts"].get("Lost Customer (Temporary)", 0)

    gains = d.get("New Customer", 0) + d.get("New Customer (Reclaimed)", 0) \
        + d.get("Product Upsell", 0) + d.get("New Product (Cross-Sell)", 0)
    losses = abs(d.get("Lost Customer", 0) + d.get("Lost Customer (Temporary)", 0)
                 + d.get("Lost Product", 0) + d.get("Product Downsell", 0))

    out = {
        "gross_dollar": lad[1]["value"] if lad else None,
        "net_dollar_excl_xs": lad[2]["value"] if lad else None,
        "net_dollar": lad[3]["value"] if lad else None,
        # Logo retention counts only PERMANENT departures. A customer who lapsed and came
        # back was never lost, and counting them would double-punish the same event that
        # the temporary-churn driver exists to separate.
        "logo": (1 - lost_logos / begC) if begC else None,
        "logo_incl_temp": (1 - (lost_logos + temp_logos) / begC) if begC else None,
        "gross_dollar_churn": (1 - lad[1]["value"]) if lad else None,
        # Quick ratio: how much growth each unit of loss buys. Below 1 the book is
        # shrinking however good the new-business number looks.
        "quick_ratio": (gains / losses) if losses else None,
    }
    if periods_per_year:
        for k in ("gross_dollar", "net_dollar_excl_xs", "net_dollar", "logo"):
            v = out.get(k)
            out[k + "_ann"] = (v ** periods_per_year) if v is not None and v > 0 else None
    return out


def ttm_retention(facts, n_months, end_m=None, lookback=12, exclude=()):
    """
    Trailing-twelve-month dollar retention: what happened to the customers who were here a
    year ago, measured now.

    This is the figure public SaaS filings disclose and the one an interviewer means by
    "what's your NRR". A single monthly or quarterly rate is far too noisy to headline —
    on this dataset the latest quarter reads 100% while the annual figure is 91.2%,
    because one quarter happened to contain no churn.

    `exclude` drops named customers so concentration can be tested: retention that depends
    on one account is a different asset from retention that does not.
    """
    _, totals = _series(facts, n_months)
    end_m = n_months - 1 if end_m is None else end_m
    start_m = end_m - lookback
    if start_m < 0:
        return None
    base = kept = 0.0
    for c, t in totals.items():
        if c in exclude or t[start_m] <= 0:
            continue
        base += t[start_m]
        kept += t[end_m]
    return {"base": base, "kept": kept,
            "net": (kept / base) if base else None,
            "start_label": start_m, "end_label": end_m}


def concentration_sensitivity(facts, n_months, end_m=None, lookback=12, top_n=3):
    """
    Recompute TTM retention with the largest customers removed, one at a time.

    A headline retention rate carried by a single account is a materially different asset
    from the same rate spread across a book, and nothing else on a dashboard reveals the
    difference. This is the exhibit that turns a concentration chart from a fact into a
    finding.
    """
    end_m = n_months - 1 if end_m is None else end_m
    tc = top_customers(facts, end_m, n=top_n)
    allin = ttm_retention(facts, n_months, end_m, lookback)
    out = []
    for t in tc["top"]:
        ex = ttm_retention(facts, n_months, end_m, lookback, exclude={t["contract_id"]})
        out.append({"contract_id": t["contract_id"], "customer": t["customer"],
                    "share": t["share"], "net_excl": ex["net"] if ex else None,
                    "swing": (ex["net"] - allin["net"]) if ex and allin
                    and ex["net"] is not None and allin["net"] is not None else None})
    return {"all_in": allin["net"] if allin else None, "excluded": out}


def period_walk(facts, n_months, period="M", temp_window=3, grain="product"):
    """
    Per-period driver decomposition — the bridge exhibit's engine.

    For every consecutive pair of period ends, classify each customer's movement, then
    each surviving customer's product movements. Customer state is resolved first because
    a line going to zero means something different when the whole customer left than when
    they simply dropped one product.

    GRAIN is the argument that changes the answer, not just the presentation:

      "customer"  compare each customer's TOTAL. A customer who dropped one product and
                  bought another nets to whatever the difference is — the two events
                  cancel and neither appears. Only upsell/downsell exist.
      "product"   compare line by line. The dropped product and the cross-sell each show
                  up as themselves.

    The same book reports materially different gross retention under the two, because
    netting inside a customer hides offsetting movements. Customer grain is not a summary
    of product grain; it is a different measurement, and it always flatters.
    """
    per_line, totals = _series(facts, n_months)
    ends = period_ends(n_months, period)
    first_seen = {c: next((m for m in range(n_months) if t[m] > 0), None)
                  for c, t in totals.items()}

    rows = []
    for k in range(1, len(ends)):
        a, b = ends[k - 1], ends[k]
        d = {x: 0.0 for x in TS_DRIVERS}
        cnt = {x: set() for x in TS_DRIVERS}

        for cust, tot in totals.items():
            prev, cur = tot[a], tot[b]
            if prev == 0 and cur == 0:
                continue
            if prev > 0 and cur == 0:
                # Temporary only if they come back inside the window — otherwise churn.
                back = any(tot[j] > 0 for j in range(b + 1, min(b + 1 + temp_window, n_months)))
                key = "Lost Customer (Temporary)" if back else "Lost Customer"
                for prod, arr in per_line[cust].items():
                    if arr[a] > 0:
                        d[key] -= arr[a]
                        cnt[key].add(cust)
            elif prev == 0 and cur > 0:
                key = "New Customer" if first_seen[cust] is not None and first_seen[cust] > a \
                    and not any(tot[j] > 0 for j in range(0, a + 1)) else "New Customer (Reclaimed)"
                for prod, arr in per_line[cust].items():
                    if arr[b] > 0:
                        d[key] += arr[b]
                        cnt[key].add(cust)
            elif grain == "customer":
                # Only the net movement of the customer is visible at this grain.
                if cur > prev:
                    d["Product Upsell"] += cur - prev; cnt["Product Upsell"].add(cust)
                elif cur < prev:
                    d["Product Downsell"] += cur - prev; cnt["Product Downsell"].add(cust)
            else:
                for prod, arr in per_line[cust].items():
                    x, y = arr[a], arr[b]
                    if x > 0 and y == 0:
                        d["Lost Product"] -= x; cnt["Lost Product"].add(cust)
                    elif x == 0 and y > 0:
                        d["New Product (Cross-Sell)"] += y; cnt["New Product (Cross-Sell)"].add(cust)
                    elif y > x:
                        d["Product Upsell"] += y - x; cnt["Product Upsell"].add(cust)
                    elif y < x:
                        d["Product Downsell"] += y - x; cnt["Product Downsell"].add(cust)

        beg = sum(t[a] for t in totals.values())
        end = sum(t[b] for t in totals.values())
        rows.append({
            "label": None, "m": b, "beg": beg, "end": end,
            "begC": sum(1 for t in totals.values() if t[a] > 0),
            "endC": sum(1 for t in totals.values() if t[b] > 0),
            "drivers": d, "counts": {x: len(s) for x, s in cnt.items()},
        })
    return rows


def ladder_from_drivers(d, base):
    """The four-rung ladder from an already-computed driver set."""
    if not base:
        return []
    running, out = 1.0, []
    for label, delta, note in [
        ("Lost-customer retention",
         (d.get("Lost Customer", 0) + d.get("Lost Customer (Temporary)", 0)) / base,
         "customers who left entirely"),
        ("Gross retention",
         (d.get("Lost Product", 0) + d.get("Product Downsell", 0)) / base,
         "adds products dropped and prices cut by customers who stayed"),
        ("Net retention, excl. cross-sell", d.get("Product Upsell", 0) / base,
         "adds more spend on products they already had"),
        ("Net retention, incl. cross-sell",
         (d.get("New Product (Cross-Sell)", 0) + d.get("New Customer (Reclaimed)", 0)) / base,
         "adds first-time products and returning customers"),
    ]:
        running += delta
        out.append({"label": label, "value": running, "delta": delta, "note": note})
    return out


def cohort_table(facts, n_months, months_per_year=12):
    """
    Acquisition-cohort retention.

    Cohort membership is the period a customer FIRST appears and is closed from that
    moment. A cohort that can gain members later is not measuring retention, it is
    measuring recruitment, and it will read well above 100% for that reason alone.
    """
    _, totals = _series(facts, n_months)
    year_of = lambda m: m // months_per_year
    year_end = [min((y + 1) * months_per_year - 1, n_months - 1)
                for y in range(0, (n_months + months_per_year - 1) // months_per_year)]

    cohort = {}
    for c, t in totals.items():
        first = next((m for m in range(n_months) if t[m] > 0), None)
        if first is not None:
            cohort[c] = year_of(first)

    grid: dict[int, dict[int, float]] = {}
    for c, t in totals.items():
        if c not in cohort:
            continue
        grid.setdefault(cohort[c], {})
        for y, me in enumerate(year_end):
            grid[cohort[c]][y] = grid[cohort[c]].get(y, 0.0) + t[me]

    out = []
    for coh in sorted(grid):
        base = grid[coh].get(coh, 0.0)
        out.append({"cohort": coh, "base": base,
                    "values": {y: (v / base if base else None)
                               for y, v in grid[coh].items() if y >= coh}})
    return {"years": list(range(len(year_end))), "rows": out}


def top_customers(facts, month, n=10):
    """Concentration at a point in time — the first thing a buyer asks about."""
    tot: dict[str, float] = {}
    name: dict[str, str] = {}
    for f in facts:
        if f["m"] == month:
            tot[f["contract_id"]] = tot.get(f["contract_id"], 0.0) + f["acv"]
            name[f["contract_id"]] = f["customer"]
    ranked = sorted(tot.items(), key=lambda kv: -kv[1])
    total = sum(tot.values())
    top = [{"contract_id": c, "customer": name[c], "acv": v,
            "share": (v / total if total else 0)} for c, v in ranked[:n]]
    return {"top": top, "other": total - sum(x["acv"] for x in top), "total": total}


def drivers(rows: Iterable[dict]) -> dict:
    """
    Decompose every ACV movement to the product line, not the customer.

    At customer grain a cross-sell and an upsell are the same number, and a customer who
    dropped one product of three looks identical to one who trimmed a price. Those are
    different businesses. Splitting them is the point of carrying line detail.

    Each row needs {prior_acv, current_acv, lines:[{product, prior_acv, current_acv}]}.
    """
    out = {d: 0.0 for d in DRIVERS}
    counts = {d: set() for d in DRIVERS}

    for r in rows:
        cid = r.get("contract_id", id(r))
        lines = r.get("lines") or [{"product": "(unallocated)",
                                    "prior_acv": r["prior_acv"],
                                    "current_acv": r["current_acv"]}]
        # Customer-level state first — a line going to zero means something different
        # when the whole customer left than when they kept buying other products.
        gone = r["prior_acv"] > 0 and r["current_acv"] == 0
        arrived = r["prior_acv"] == 0 and r["current_acv"] > 0

        for ln in lines:
            p, c = ln["prior_acv"], ln["current_acv"]
            if gone:
                d = "Lost Customer"; v = -p
            elif arrived:
                d = "New Customer"; v = c
            elif p > 0 and c == 0:
                d = "Lost Product"; v = -p
            elif p == 0 and c > 0:
                d = "New Product (Cross-Sell)"; v = c
            elif c > p:
                d = "Product Upsell"; v = c - p
            elif c < p:
                d = "Product Downsell"; v = c - p
            else:
                continue                                   # flat line, no movement
            out[d] += v
            counts[d].add(cid)

    return {"value": out, "customers": {d: len(s) for d, s in counts.items()}}


def retention_ladder(rows: Iterable[dict]) -> list[dict]:
    """
    The retention ladder: one running subtotal, revealed one loss/gain at a time.

    A single NDR number tells you retention moved. It does not tell you WHERE it leaked,
    which is the only actionable part. Reading top to bottom, each rung adds one driver, so
    the drop between rungs is that driver's contribution:

        1. Lost-customer retention   customers who left entirely
        2. Gross retention           + downsell from customers who stayed
        3. Net retention             + upsell    (this rung equals the usual NDR)
        4. Net incl. conversions     + perpetual->subscription customers arriving as ARR

    Rung 4 is shown over the same denominator for comparability, but flagged: conversions
    carry prior_acv = 0, so they are not part of the returning base. Treating them as
    retention would flatter the number. They are shown because a QoE reader wants the
    bridge between "how much did we keep" and "how much recurring revenue do we now have".

    A cross-sell rung would need product-level detail (one row per customer per product);
    this model carries one ACV per customer, so that rung is deliberately absent rather
    than approximated.
    """
    rows = list(rows)
    base = sum(r["prior_acv"] for r in rows if r["prior_acv"] > 0)
    if base == 0:
        return []

    d = drivers(rows)["value"]
    running, out = 1.0, []
    for label, delta, note in [
        ("Lost-customer retention", d["Lost Customer"] / base,
         "customers who left entirely"),
        ("Gross retention", (d["Lost Product"] + d["Product Downsell"]) / base,
         "adds products dropped and prices cut by customers who stayed"),
        ("Net retention, excl. cross-sell", d["Product Upsell"] / base,
         "adds more spend on products they already had"),
        ("Net retention, incl. cross-sell", d["New Product (Cross-Sell)"] / base,
         "adds products bought for the first time"),
    ]:
        running += delta
        out.append({"label": label, "value": running, "delta": delta, "note": note})
    return out


def reconciliations(rows: Iterable[dict], bridge: dict) -> list[dict]:
    """
    Three independent controls. Each one must be checkable WITHOUT trusting the model,
    which is the only kind of control worth putting in front of a reviewer.

    R1  Bridge ties to billing   — ending ARR vs the raw sum of current ACV
    R2  Bucket vs ACV movement   — does each label agree with the arithmetic?
    R3  Churn population         — does the churn list match customers actually at zero?

    R2 is the one that catches a confident, well-formatted, wrong classification: the
    billing figures imply a bucket mechanically, so any label contradicting them is an
    error regardless of how certain the model was.
    """
    rows = list(rows)

    # --- R1 -------------------------------------------------------------------------
    independent = round(sum(r["current_acv"] for r in rows), 2)
    r1_ok = abs(independent - bridge["ending_arr"]) < 0.01

    # --- R2 -------------------------------------------------------------------------
    def implied(prior, cur):
        if prior == 0 and cur > 0:
            return "new"          # 'conversion' also lands here; allowed below
        if prior > 0 and cur == 0:
            return "churn"
        if cur > prior:
            return "expansion"
        if 0 < cur < prior:
            return "contraction"
        return "flat"

    r2_ex = []
    for r in rows:
        imp = implied(r["prior_acv"], r["current_acv"])
        got = r["arr_bucket"]
        # A conversion is mechanically indistinguishable from a new logo — the difference
        # is contractual history, which the billing figures cannot see. Not an exception.
        if got == imp or (got == "conversion" and imp == "new"):
            continue
        r2_ex.append({"contract_id": r.get("contract_id", "?"), "customer": r.get("customer", ""),
                      "assigned": got, "implied": imp,
                      "prior": r["prior_acv"], "current": r["current_acv"]})

    # --- R3 -------------------------------------------------------------------------
    at_zero = {r.get("contract_id") for r in rows if r["prior_acv"] > 0 and r["current_acv"] == 0}
    labelled = {r.get("contract_id") for r in rows if r["arr_bucket"] == "churn"}
    r3_missing = sorted(at_zero - labelled)     # went to zero, not called churn
    r3_phantom = sorted(labelled - at_zero)     # called churn, still billing

    return [
        {"id": "R1", "name": "Bridge ties to billing figures",
         "detail": f"ending ARR {bridge['ending_arr']:,.0f} vs sum of current ACV {independent:,.0f}",
         "variance": round(independent - bridge["ending_arr"], 2),
         "ok": r1_ok, "exceptions": []},
        {"id": "R2", "name": "Bucket agrees with ACV movement",
         "detail": f"{len(rows) - len(r2_ex)} of {len(rows)} contracts agree",
         "variance": None, "ok": not r2_ex, "exceptions": r2_ex},
        {"id": "R3", "name": "Churn population cross-check",
         "detail": (f"{len(at_zero)} contracts at zero ACV, {len(labelled)} labelled churn"),
         "variance": None, "ok": not (r3_missing or r3_phantom),
         "exceptions": ([{"contract_id": c, "issue": "at zero ACV but not labelled churn"} for c in r3_missing]
                        + [{"contract_id": c, "issue": "labelled churn but still billing"} for c in r3_phantom])},
    ]


def retention(rows: Iterable[dict]) -> dict:
    """
    Gross and net dollar retention over the returning base (prior_acv > 0).
    Conversions are excluded from the returning base by construction (prior_acv = 0).
    """
    base = churned = downsell = upsell = 0.0
    retained_current = 0.0
    for r in rows:
        prior, cur = r["prior_acv"], r["current_acv"]
        if prior <= 0:
            continue
        base += prior
        retained_current += cur
        if cur == 0:
            churned += prior
        elif cur < prior:
            downsell += (prior - cur)
        elif cur > prior:
            upsell += (cur - prior)
    if base == 0:
        return {"gross_dollar_retention": None, "net_dollar_retention": None, "base_arr": 0.0}
    gross = (base - churned - downsell) / base
    net = retained_current / base
    return {
        "base_arr": round(base, 2),
        "gross_dollar_retention": round(gross, 4),
        "net_dollar_retention": round(net, 4),
        "churned_arr": round(churned, 2),
        "downsell_arr": round(downsell, 2),
        "upsell_arr": round(upsell, 2),
    }
