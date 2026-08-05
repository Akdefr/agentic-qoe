# Deploying this with a customer — the first two weeks

The technical build is the easy half. This system automates a judgement that a finance team
is personally accountable for, which means the constraint is rarely the model. It is whether
a controller trusts a number they did not produce, in a document they will sign.

This is how I would run the first two weeks, and what I would refuse to promise.

---

## Before day one: what I need from them, and what I do not

**Need**
- 30–50 real contracts, deliberately including the ugly ones
- Their current ARR schedule for the same period, however it is built
- One named finance owner who can settle a treatment question in a day, not a week
- Their revenue recognition policy, even if it is three paragraphs in a memo

**Explicitly do not need on day one**
- A data warehouse project
- ERP integration
- Their whole contract corpus

Anyone who opens with "first we integrate your systems" has committed to a quarter of work
before producing a single number. The point of the first two weeks is to find out whether
this works on *their* contracts, and that needs a folder of PDFs and an afternoon.

---

## Week 1 — prove it reads their paper

**Day 1–2 · Contract triage, with them in the room**

Sit with the finance owner and sort the sample into three piles: standard, judgemental, and
"nobody here agrees on this one". That third pile is the deliverable of the session — it is
their real ASC 606 risk, and it is usually the first time it has been written down.

I am not demoing anything on day one. I am learning which clauses actually recur in their
book, because the flag taxonomy has to match their business, not my synthetic generator.

**Day 3–4 · Extraction only, no classification**

Run agent 1 over the sample and show only what it *read*: licence model, usage terms, side
letters. Nothing about accounting treatment yet.

This ordering is deliberate and it is the whole trust play. Reading is checkable — the
controller can open the PDF and see whether the model found the clause. Judgement is not.
If they cannot trust the reading, no amount of accuracy on treatment will convince them, and
if they *can*, the rest of the conversation gets much easier.

Expect to find that extraction is worse on their contracts than on any demo. That is the
useful result, not a setback.

**Day 5 · Calibrate the gate with them**

Show the escalation rule and ask directly: which of these must a human always see, whatever
the model says? Their answer defines `needs_review()`. In this build the flags are side
letters, conversions, hybrid splits, and variable consideration — a defensible default, and
still a default. A firm with heavy reseller arrangements will want principal-versus-agent on
that list.

Agree the auto-approval rate as an *outcome*, never a target. The moment throughput becomes
the goal, the gate erodes.

---

## Week 2 — prove it ties, then hand it over

**Day 6–7 · Full pipeline, reconciled to their number**

Run both agents and reconcile the output to the ARR schedule they already have. Two outcomes,
both good:

- It ties → the method is validated against something they trust
- It does not tie → we have found a difference, and differences are the product

Never present a bridge that has not been reconciled to a number they produced themselves.

**Day 8–9 · Work the review queue together**

The finance owner works the escalated items with me watching. Every override is a labelled
example, and disagreements between two of their own people are the most valuable thing in
the engagement.

**Day 10 · Hand over, with limits stated**

Deliver: the cockpit, the audit trail, the working paper of assumptions, and a written list
of what the system does **not** do.

---

## What I will not promise

Saying these out loud early is what makes the rest credible.

- **No accuracy number before seeing their contracts.** Any figure quoted in a sales
  conversation was measured on somebody else's paper.
- **No unreviewed judgement.** Side letters and modifications route to a human. If they want
  that removed, that is their decision to document, not mine to implement quietly.
- **No replacement of the reviewer.** This changes what the reviewer spends time on. A
  controller who thinks the pitch is "fewer accountants" will resist it, correctly.
- **No black box.** Every number drills to a clause and a sign-off. If it cannot be traced,
  it does not ship.
- **No audit opinion.** This supports a judgement; it does not make one.

---

## What I measure, and what I refuse to measure

**Report**
- Escaped errors — wrong answers that reached the financials unreviewed. Target zero.
- Gate recall on model errors
- Reading versus reasoning attribution — tells you whether to fix the prompt or the rubric
- Review minutes per contract, before and after

**Refuse to headline**
- End-to-end accuracy where a human resolved the item. That measures the human.
- Auto-approval rate on its own. Trivially raised by weakening the gate.
- Any accuracy figure from the vendor's own test set.

---

## The economics, and the honest version of them

At 1,000 contracts (`qoe/economics.py`, assumptions overridable):

| | Manual | Assisted |
|---|---|---|
| Cost | $19,833 | $5,100 |
| Analyst hours | 233 | 60 |

Two things worth saying before anyone asks:

**The model is 0.01% of the cost.** Inference is $0.0003 per contract. Essentially all of the
remaining cost is human review time. Anyone optimising the model to save money is solving the
wrong problem — the lever is the escalation rate, and that lever trades directly against
accuracy.

**Break-even is one escaped error per 170 contracts.** Above that, the rework cost overwhelms
the saving. Measured escaped rate here is zero on twenty contracts, which is not enough
evidence to claim 1-in-170 — it is enough to say the control worked on everything tested.
That is the honest framing, and it is the number I would monitor in production rather than
throughput.

Raising auto-approval from 40% to 80% adds only ~23% more saving while tightening break-even
from 1-in-170 to 1-in-138. **Most of the value is captured at a conservative gate.** The
aggressive setting takes materially more risk for modest gain, which is why the default here
is conservative and why "increase auto-approval" is not on the roadmap.
