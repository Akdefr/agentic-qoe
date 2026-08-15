# Agentic QoE — Contract-Intelligence Agents for Revenue/Retention Diligence

A working proof-of-concept of a **two-agent** AI system supporting **quality-of-earnings
diligence**. It reads messy SaaS contracts, proposes an ASC 606 revenue treatment and an
ARR-waterfall bucket for each, routes every judgmental call through a **human-approval
gate**, and hands the final mappings to **deterministic tools** that compute the ARR bridge
and net/gross dollar retention.

Built to demonstrate a specific kind of judgment: knowing **where a language model
belongs, where it doesn't, and when adding another agent actually earns its keep.**

> All data is **synthetic** (`qoe/generate.py`). No client or proprietary information is
> used — which is exactly why this is safe to publish and demo.

## The two ideas

**1. LLM for language. Deterministic tools for math. A human for judgment.**
The models read unstructured contracts. They never do arithmetic — the ARR bridge and
retention are computed by audited code that *must* tie out (the bridge asserts
reconciliation). In diligence the human sign-off and audit trail are the product, not a
limitation.

**2. Separate reading from reasoning.**
Two agents with narrow jobs, not one agent doing everything:

| | Agent | Job | Sees |
|---|---|---|---|
| 1 | **Extractor** | *What does the contract say?* | contract text only |
| 2 | **Classifier** | *What does it mean under ASC 606?* | extracted facts + billing figures — **never raw text** |

That boundary is what makes the split real rather than cosmetic. Because agent 2 can't see
the contract, every failure is attributable to a stage:

- **reading error** → agent 1 misread the document
- **reasoning error** → agent 1 read it right, agent 2 still concluded wrong

You cannot get that diagnostic out of a single agent, and it tells you where to spend
effort: a better extraction prompt vs. a better ASC 606 rubric.

**A note on "agents checking each other":** a second LLM reviewing the first is a *weak*
control — same base model, correlated errors, and it can be argued out of a correct answer.
The strong controls here are deterministic (the bridge reconciliation assert) and human
(the approval gate). Agents are added to *separate concerns*, not to supervise each other.
Every additional agent should be justified by a named failure it catches; otherwise it's
latency, cost, and surface area.

## Architecture

```
 contract text ─► [AGENT 1 · Extractor] ─► facts ─┐
   (messy terms)      qoe/extract.py              │
                                                  ├─► [AGENT 2 · Classifier] ─► proposal
 billing figures (prior/current ACV) ─────────────┘        qoe/llm.py          (treatment,
                                                                                bucket,
                                                                                confidence,
                                                                                flags)
                                                                    │
                                                                    ▼
                                              [ human-approval gate ]  qoe/review.py
                                       clean & confident │        │ judgmental / low-confidence
                                             auto-approve│        │ route to human ──► corrected
                                                         └───┬────┘
                                                             ▼
                                              [ deterministic tools ]  qoe/tools.py
                                              ARR waterfall  •  gross/net $ retention
                                                             ▼
                            per-stage audit trail (qoe/audit.py)  +  evaluation (qoe/evaluate.py)
```

**Downstream:** the audit trail this pipeline emits is consumed by
[qoe-analytics-dbt](https://github.com/Akdefr/qoe-analytics-dbt), which rebuilds the
deterministic reporting tail — the ARR waterfall and agent-evaluation metrics — as a
tested, documented dbt pipeline. Same reconciliation discipline, promoted from script
assertions to declared, versioned data tests.

## Run it

```bash
python run_demo.py                      # offline stubs — no credentials, no installs
```

That path has no dependencies at all and is kept that way deliberately: the architecture
should be inspectable by someone who will not install anything to look at your code.

Real Gemini agents via Google ADK:
```bash
pip install -r requirements.txt
# GOOGLE_API_KEY in .env (or point QOE_ENV_FILE at one outside the repo)
python smoke_test.py                    # 1. isolate the credentials
python adk_probe.py                     # 2. isolate the ADK surface
QOE_USE_ADK=1 N_CONTRACTS=2 python run_demo.py    # 3. start small
```

**Run the two probes first.** Debugging your key, your ADK version, and your adapter
simultaneously is how afternoons disappear — each script fails for exactly one reason, so
once both pass, anything still broken is the adapter. Building that ladder took less time
than the first tangled failure would have.

Responses are cached under `out/llm_cache/` and both agents run at `temperature=0`, so
re-running is free and the numbers below are reproducible rather than one lucky sample.

## Results

Two datasets with different jobs. Only one of them is evidence.

| | **Golden** | Generated |
|---|---|---|
| Contracts | 10 | 20 |
| Written how | by hand, terms buried in prose | by rule, terms as labelled fields |
| Labels reasoned | **independently, from ASC 606** | by the same rules that wrote the text |
| Used for | **every measured claim** | volume for the exhibits |

The generated set cannot grade a model. Its label, its review requirement and its prose all
derive from the same handful of variables in `generate.py`, so any score measures the
generator's internal consistency. `run_demo.py` prints that warning on every run and
`evaluate.py` carries the flag, because this is exactly the caveat that quietly disappears.

### Measured on the golden set

`gemini-3.5-flash-lite`, `temperature=0`, N=10, 20 live calls, 2026-08-03.

| Metric | Rule-based stub | **Live model** |
|---|---|---|
| Agent 1 extraction accuracy | 0% | **80%** |
| Auto-approved | 0% | **40%** |
| Gate recall on model errors | 100% | **100%** |
| **Gate recall vs expert judgement** | — | **71%** |
| **False-clear rate on auto-approvals** | — | **50%** |
| Reading / reasoning errors | 5 / 0 | **1 / 0** |

The stub scores **0%** here and **100%** on the generated set, from identical code. It matches
the literal string `Commercial model:`, which real prose never contains. That is the
circularity made visible rather than argued about.

### The finding that matters

**Gate recall is 71%, not 100%, and the difference is the point.**

`gate_recall_on_model_errors` only counts contracts whose *label* came out wrong. A contract
labelled correctly for entirely the wrong reason is invisible to it — which is the failure
diligence actually fears, because nothing looks wrong. `gt_requires_review` had been in the
dataset since the first commit and no metric ever read it.

Two of four auto-approvals should have been reviewed:

- **G009**, a ramp deal with three months free. The extractor missed the side letter, so no
  flag was raised and it auto-approved at **confidence 1.0**. The treatment label is correct,
  so nothing registered as an error — but the straight-line-versus-as-invoiced question was
  never asked.
- **G008**, seat-based with mid-term true-ups. Labelled a standard subscription that expanded,
  which is right, at **confidence 1.0** with no flags. It never saw that each true-up is a
  contract modification under ASC 606-10-25-10. **The single-label schema made a wrong
  analysis look right.**

The generated set scores 100% on this same metric. Only hand-reasoned labels expose the gap.

### Confidence calibration (null-ish result, on the live 20-contract run)

`run_demo.py` now prints a threshold sweep from the cached audit trail. The configured
0.75 gate fired **zero times** — every contract scored 0.90–1.00. Confidence *could* have
caught the one wrong proposal (C001), but only at **T ≈ 0.96**, escalating 13 of 20 — a
cut you could only pick after already knowing which contract was wrong. Flags caught the
same error at **12/20** escalation cost, chosen from domain reasoning rather than fitted
to the run. This is not a calibration curve; with one error in twenty, no stronger claim
is supportable.

### The failure worth reading — contract `C001`

| | |
|---|---|
| Agent 1 read | `license_model=hybrid`, `has_usage_component=true` — **correct** |
| Agent 2 proposed | `license_plus_ratable_support` |
| Ground truth | `usage_variable` |
| Confidence | **0.95** — against a gate threshold of 0.75 |
| Flags raised | `hybrid license+support split`, `variable-consideration term` |
| Outcome | Routed to human, corrected, never reached the ARR bridge |

**A confidence threshold alone would have auto-approved this wrong answer.** 0.95 clears
0.75 comfortably. What caught it was the *other* half of the routing rule: the model flagged
the deal as judgmental even while being confident in its conclusion. That is the empirical
case for `needs_review()` being `confidence < THRESHOLD or bool(flags)` rather than
confidence alone — and it is not a hypothetical, it is the only error in the run.

It is also a genuinely hard call rather than a dumb one. The contract is a hybrid
license+support deal *with* metered overages; the model priced the hybrid split, the
label ranks variable consideration first. Reasonable accountants would argue about it,
which is exactly the class of item that should reach a human.

Full per-stage trace in `out/audit_trail.csv`; raw model JSON in `out/raw_responses.jsonl`.

## What's in here

| File | Role |
|---|---|
| `qoe/generate.py` | Synthetic contract generator + human-expert ground truth |
| `qoe/extract.py` | **Agent 1** — reading (interface + offline stub) |
| `qoe/llm.py` | **Agent 2** — reasoning (interface + offline stub) |
| `qoe/adk_adapter.py` | Google ADK implementations of both agents |
| `qoe/review.py` | Human-in-the-loop routing |
| `qoe/tools.py` | Deterministic ARR waterfall + retention (the math LLMs must *not* do) |
| `qoe/agent.py` | Orchestrator (plain Python — not an LLM) |
| `qoe/evaluate.py` | Accuracy, gate recall, reading-vs-reasoning attribution |
| `qoe/audit.py` | Per-stage audit trail |
| `smoke_test.py` | Credential check — isolates the API key |
| `adk_probe.py` | ADK-surface check — isolates the agent framework |

## What actually broke (notes from the live run)

None of this is visible offline, and all of it is the ordinary tax of putting a model in a
pipeline:

- **Free-tier quota is per model, per day, and the newest models get the least.**
  `gemini-flash-latest` resolved to a model allowing **20 requests/day**; a full run needs
  40, so that alias could never finish one. Pin the model — an alias silently tracks into
  whichever quota bucket the provider most recently shipped.
- **Two failures look identical from the outside.** A 429 saying `limit: 0` means the model
  is retired and has *no* allocation; a 429 saying `limit: 20` means a real but tiny one.
  Neither means "you used up your quota." A retired model can also still be advertised by
  `models.list()` and then 404 when called.
- **Retries need fresh session ids.** Reusing one made every retry fail with
  `Session already exists` — masking the real error with a bogus one.
- **Zero auto-approvals is a valid outcome**, and it made the demo crash formatting a
  `None` accuracy after the pipeline had already done all its work.
- **The isolation ladder paid for itself.** `smoke_test.py` (key) and `adk_probe.py`
  (framework) meant every failure above had one candidate cause. The ADK surface itself
  worked unmodified on 2.6.1 — the framework was the *first* thing suspected and the last
  thing at fault.

Responses are cached and both agents run at `temperature=0`, so the table above is
reproducible rather than a snapshot of one sampling run.

## Extending it

- Real retrieval (RAG) over contract PDFs instead of pre-rendered text.
- A **critic agent** — only if evaluation shows agent 2 is overconfident on flagged items.
- Richer ASC 606 rubric (financing components, material rights, SSP allocation).
- Confidence calibration to hit a target escaped-error rate.

## Methodology and sources

Every rule encoded here derives from a public accounting standard or published industry
convention. Nothing is drawn from any employer's internal methodology, templates, or
engagement material.

### Revenue treatments — ASC 606

FASB ASC Topic 606, *Revenue from Contracts with Customers*, and its five-step model.
The treatment labels map to specific paragraphs:

| Label in `qoe/generate.py` | Basis in ASC 606 |
|---|---|
| `ratable_subscription` | Hosted SaaS is a service, not a licence. One performance obligation satisfied **over time** — 606-10-25-27(a): the customer simultaneously receives and consumes the benefit |
| `point_in_time_license` | A software licence is generally **functional IP** (606-10-55-54, 55-58A) — significant standalone functionality, control transfers at delivery, recognised at a **point in time** |
| `license_plus_ratable_support` | Licence and post-contract support are **distinct** performance obligations (606-10-25-19 to 25-22); transaction price is allocated on **relative standalone selling price** (606-10-32-31) and each obligation recognised on its own pattern |
| `usage_variable` | **Variable consideration** (606-10-32-5 to 32-14) and its constraint. For usage-based licence fees, the **sales- or usage-based royalty exception** (606-10-55-65) recognises at the later of the usage occurring or the obligation being satisfied |
| `ratable_conversion` | Not a 606 treatment — a **commercial motion**. Accounted for as a **contract modification** (606-10-25-10 to 25-13); whether it is a separate contract, a termination-and-replacement, or a cumulative catch-up depends on whether the added goods or services are distinct and priced at standalone selling price |

**A known simplification, stated plainly:** the last row mixes taxonomies. Four labels are
accounting treatments; `ratable_conversion` is a deal motion. They coexist because the POC
classifies one label per contract, and a single enum cannot express a deal that carries
several performance obligations at once. That flatness is the direct cause of the `C001`
failure documented above — a hybrid licence deal that *also* has metered overages genuinely
has three obligations, and no single label is correct. The honest fix is to make the output
a **set** of performance obligations rather than one enum. It is on the list, not hidden.

### ARR bridge and retention — industry convention, not a standard

No accounting standard governs ARR, NDR, or GDR. They are **non-GAAP operating metrics**,
and the public reference points are:

- **SEC Regulation G** and Item 10(e) of Regulation S-K, which govern how non-GAAP measures
  are presented — the reason a bridge must reconcile and a definition must be disclosed.
- **Public company definitions** in 10-K and S-1 filings, where SaaS registrants define
  net revenue retention, gross retention, and ARR. These filings are the closest thing to a
  standard because they are what auditors and investors actually hold companies to.
- **Published benchmark literature** — Bessemer's cloud metrics, OpenView's SaaS
  benchmarks, the KeyBanc/Pacific Crest SaaS survey.

The bucket vocabulary used here — new, expansion, contraction, churn, conversion, flat —
is the common convention across those sources, not a proprietary categorisation. The
formulas are in `qoe/tools.py` in full, deliberately, so anyone can check them:
gross dollar retention excludes upsell, net includes it, both over the returning base.

### The human-review rule

`gt_requires_review` flags side letters, perpetual-to-subscription conversions, hybrid
splits, and variable consideration. These are not a checklist from anywhere — they are
simply the four cases where ASC 606 itself requires **judgement** rather than mechanical
application: modification accounting, distinct-obligation assessment, SSP allocation, and
the variable-consideration constraint. The standard names them as judgemental; routing
exactly those to a human follows from the standard, not from any firm's practice guide.

---
Synthetic data only. Methodology built from public sources — see
[Methodology and sources](#methodology-and-sources).
