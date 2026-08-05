# Billing-model coverage — an honest gap analysis

The taxonomy in `qoe/generate.py` was built for **quality-of-earnings diligence on
enterprise software vendors**: perpetual licences, licence-plus-support hybrids, and
perpetual-to-subscription conversions. That is the contract population a QoE analyst meets
when a PE buyer is diligencing a legacy software business.

It is not the population a modern B2B SaaS finance team bills against. Comparing the model
here to the billing structures the market actually runs on shows the gap precisely, and the
gap is the interesting part.

---

## Coverage today

| Billing model | Covered | Treatment used |
|---|---|---|
| Subscription, flat recurring | ✅ | `ratable_subscription` |
| Usage-based / metered, pay as you go | ✅ | `usage_variable` |
| Perpetual licence | ✅ | `point_in_time_license` |
| Licence + support hybrid | ✅ | `license_plus_ratable_support` |
| Perpetual → subscription conversion | ✅ | `ratable_conversion` |
| **Subscription + usage overage ("hybrid")** | ⚠️ partial | collapses to one label — see below |
| **Commit consumption** (minimum spend, overage above) | ❌ | — |
| **Multi-bucket commit** (several commitments, one agreement) | ❌ | — |
| **Seat-based** (per active user, mid-term true-ups, moving minimums) | ❌ | — |
| **Tier-based** (unit rate changes at thresholds) | ❌ | — |
| **Prepaid credits** (bought in advance, drawn down) | ❌ | — |
| **Outcome-based** (billed per result achieved) | ❌ | — |
| **Milestone-based** (invoice on delivery milestones) | ❌ | — |

Five of thirteen. The five it covers are the diligence-era ones.

---

## Why "hybrid" is the interesting failure

Two different things are called hybrid, and this repo implements the older one.

- **Licence + support** — a perpetual licence recognised at a point in time, plus post-contract
  support recognised over time. Two obligations, allocated on relative standalone selling
  price. This is what `license_plus_ratable_support` means.
- **Subscription + usage overage** — a committed recurring base with metered consumption above
  it. This is what a modern SaaS platform means by hybrid, and it is a *different* accounting
  question: the base is ratable, the overage is variable consideration, and if there is a
  minimum commitment the minimum itself may be fixed rather than variable.

Contract `C001` in the current dataset is genuinely both — hybrid licence **and** metered
overages — and the schema forces one label onto it. That is the documented failure in the
README, and it is not a model error. **It is a taxonomy that cannot express the contract.**

The fix is the same one already identified: emit a **set of performance obligations** rather
than a single enum. Every uncovered model above needs that, which is why it is the first
structural change worth making rather than adding labels one at a time.

---

## What each missing model would require

Not a wish list — the specific judgement each one forces, which is what determines whether
the human gate is doing useful work.

### Commit consumption
Customer commits to minimum spend; usage draws against it; overage bills at standard rates.

- Is the minimum a **fixed fee** (ratable over the term) or variable consideration?
- **Breakage** on an unused commitment — recognised when the likelihood of use becomes remote
- The overage is variable consideration and constrained

*Gate implication:* every commit contract is judgemental. Auto-approval should be rare.

### Seat-based with true-ups
Per active user, adjusted as teams grow or shrink, with mid-term true-ups and moving minimums.

- Is a mid-term seat increase a **contract modification** or variable consideration?
- If a modification, is it a separate contract, or prospective, or cumulative catch-up?
- A moving minimum changes the transaction price mid-term

*Gate implication:* true-ups are the single most common modification event in SaaS and the
most commonly mis-recognised.

### Tier-based
Unit rate falls at volume thresholds.

- Transaction price depends on **estimated** annual volume — variable consideration
- Estimate must be re-assessed each period, with catch-up on change

### Prepaid credits
Credits purchased up front, drawn down over time.

- A **material right** exists if credits carry forward or renew at a discount
- **Breakage** estimation on unredeemed credits
- Deferred revenue until redemption, not on receipt

### Outcome-based
Billed per result delivered.

- Revenue constrained until the outcome is achieved and measurable
- Frequently a **usage- or performance-based** arrangement rather than a subscription

### Milestone-based
Invoices triggered by delivery milestones.

- Invoice timing ≠ recognition timing; the obligation may be satisfied over time regardless
- Creates contract assets and liabilities that a naive ARR bridge will misstate

### Multi-bucket commit
Several commitments across products under one agreement.

- Allocation of a single transaction price across **multiple** obligations on relative SSP
- Whether buckets are separately identifiable, or one combined obligation

---

## What this changes about the ARR bridge

Not just the treatment labels — several of these break assumptions the bridge itself makes.

- **Commit and prepaid** decouple billing from ARR. Cash arrives up front; run-rate does not
  move. A bridge built from billing figures will show growth that has not happened.
- **Seat-based** makes ARR move continuously rather than at renewal, which changes the
  step-function assumption in `qoe/history.py`.
- **Tier-based** makes ARR depend on a forecast, so the "contracted run rate" definition
  needs restating.
- **Milestone** creates contract assets that sit outside ARR entirely.

The independent tie-out (R1) would catch most of these as reconciliation differences rather
than silently absorbing them — which is the argument for having built it.

---

## Honest position

The architecture generalises; the taxonomy does not. Extraction, the two-agent split, the
gate, the deterministic tools, the audit trail and the reconciliations are all indifferent to
which billing model a contract uses. What is specific — and what would have to be rebuilt for
a modern SaaS book — is:

1. The treatment enum, which should become a set of performance obligations
2. The synthetic generator, which writes diligence-era contracts
3. The flag taxonomy in `needs_review()`, which flags side letters and conversions but not
   commits, true-ups, or breakage

That is roughly a week of work and none of it touches the parts that were hard to get right.
