# Runbook — deploying and operating this

The demo runs on a laptop against twenty synthetic contracts. This is what would have to be
true before it touched a customer's revenue, and what happens when it breaks at 2am.

Written as the thing I would hand an on-call engineer, not as a design document.

---

## 1. Deployment shape

The pipeline is stateless per contract, which makes the deployment boring on purpose.

```
  contract source            processing                  outputs
  ───────────────            ──────────                  ───────
  customer DMS / S3   ──►  extract (agent 1)      ──►  audit_trail  (append-only)
  bucket, read-only        classify (agent 2)          cockpit HTML (regenerated)
                           gate (deterministic)        review queue (needs state)
                           tools  (deterministic)
```

**Where it runs.** A container, on a schedule or a queue trigger. There is no long-running
service, no session state between contracts, and deliberately no shared context — contract N
must not influence contract N+1, which is a correctness requirement before it is an
architectural preference.

**What holds state.** Only two things: the response cache and the review decisions. Both are
append-only. The cache is keyed on `sha256(model | instruction | prompt)`, so it is safe to
share across runs and safe to delete — deleting costs money, never correctness.

**Where the model key lives.** Customer's own secret manager, injected at runtime, never in
an image or repo. If the customer requires the model to be theirs, `QOE_MODEL` and the
adapter are the only things that change; the interfaces mean the provider is one file.

**Data residency, and the question that decides the architecture.** Contract text leaves the
customer's boundary and reaches a model provider. For some finance teams that alone is
disqualifying. Ask it in week one, not week six. If the answer is no, the options are a
provider with the right residency commitments, a customer-hosted model, or not doing it —
and knowing which of those you are in changes everything downstream.

---

## 2. Scaling from 20 to 10,000

The demo's 40 calls hide three things that only appear at volume.

**Rate limits become the schedule.** At 20 contracts a 4.5s throttle is invisible. At 10,000
it is 25 hours of wall clock. Real deployment needs concurrency with a shared token bucket
rather than a fixed sleep — the throttle in `qoe/adk_adapter.py` is a single-process
approximation and would need to become a distributed limiter.

**Cost stops being a rounding error in aggregate but never becomes the driver.** Inference is
$0.0003 per contract; 10,000 contracts is about $3. The human review at 60% escalation is
$51,000. Anyone tuning the model to save money at this scale is optimising 0.01% of the bill.
See `qoe/economics.py`.

**Partial failure becomes normal.** At 40 calls a failure is an event. At 20,000 it is a
Tuesday. The per-contract degradation in `qoe/agent.py` already handles this correctly:
a failed contract routes to the human gate rather than killing the batch. What is missing is
resumability — a run that dies at contract 7,000 currently restarts from zero. The cache
makes that cheap in money and expensive in time.

**What I would add before the first large run**
- Idempotent job identity so a re-run resumes rather than repeats
- Concurrency with a shared limiter, not per-process sleeps
- A dead-letter queue for contracts that fail all attempts
- Per-batch reconciliation gate: R1 must pass before results publish

---

## 3. Failure modes and what to do

Ordered by how often I expect them, not how dramatic they are.

### 3.1 Reconciliation fails (R1) — **stop the line**

**Symptom:** bridge ending ARR does not equal the sum of current ACV.

**Meaning:** a contract is in the wrong bucket, most likely an unrecognised `arr_bucket`
falling through to `flat`. The bridge will still tie internally — that is exactly why R1
exists.

**Do:** do not publish. Diff the assigned bucket against the ACV-implied bucket (R2 does
this) to find the contract. Fix the classification, re-run that contract only.

**Do not:** widen the tolerance. A failing reconciliation is the control working.

### 3.2 Daily quota exhausted

**Symptom:** `DailyQuotaExhausted`, run stops.

**Meaning:** free-tier per-model per-day allowance is gone. Does not refill until midnight
Pacific.

**Do:** nothing until tomorrow, or switch `QOE_MODEL`, or move to a paid tier deliberately.
Contracts already cached still process for free, so a re-run makes progress.

**Do not:** retry. The code already refuses to, because retrying a per-day limit only burns
wall clock and disguises a quota problem as a model problem.

### 3.3 Call budget tripped

**Symptom:** `CallBudgetExceeded`.

**Meaning:** the run tried to spend more than `QOE_MAX_CALLS`. Usually a larger
`N_CONTRACTS` than intended, or a retry storm.

**Do:** confirm the intended volume, then raise the budget deliberately. The breaker exists
so that "I meant to run 20" and "I ran 2,000" are different events.

### 3.4 Model returns an unrecognised category

**Symptom:** `off_enum_*` flag on a contract.

**Meaning:** the model produced a treatment or bucket outside the schema.

**Do:** nothing urgent — the contract is already forced to confidence 0.0 and routed to a
human. Track the rate. A rising rate means prompt drift or a model change.

**Watch for:** this reaching an `agent_auto` row. That would be a gate bug and is the one
condition here that is a genuine incident.

### 3.5 Extraction quality degrades silently

**Symptom:** nothing. This is the dangerous one.

**Meaning:** a provider ships a model update and reading accuracy drops. Nothing errors;
the numbers just get worse.

**Do:** pin the model version, never a floating alias. Keep a golden set of hand-labelled
contracts and run it on every deploy and on a schedule. Alert on drift in extraction
accuracy, not on exceptions.

**This is the argument for the golden set.** It is the only control that catches a silent
regression, and it is currently missing.

### 3.6 Cache poisoning

**Symptom:** a wrong answer that survives re-runs.

**Meaning:** a bad response was cached and is now served indefinitely.

**Do:** delete the specific cache entry, or the folder. Cost is re-running those calls.

**Prevent:** the cache key includes the instruction text, so a prompt change invalidates
automatically. It does *not* include the schema version — that is a gap worth closing.

---

## 4. Monitoring

**Page someone**
- R1 reconciliation failed on a published run
- An `off_enum_*` or `agent_call_failed` item reached `agent_auto`
- Extraction accuracy on the golden set drops more than 2 points

**Review daily, do not page**
- Escalation rate moving materially in either direction. Falling looks like efficiency and
  may be the gate eroding.
- Off-enum rate
- Call volume against budget

**Never alert on**
- Individual call failures. They are expected and already degrade correctly.
- End-to-end pipeline accuracy. Where a human resolved the item, that measures the human.

---

## 5. Rollback

Rollback is straightforward because the pipeline is stateless and the outputs are derived.

1. **Stop publishing.** The audit trail and cockpit are regenerated artifacts; withhold them.
2. **Revert the prompt or model version.** These are the only things that change behaviour.
   Both are in code, both are diffable.
3. **Invalidate affected cache entries** so the old behaviour is not served back.
4. **Re-run.** Deterministic tools plus `temperature=0` plus the cache means a re-run of
   unchanged contracts reproduces exactly.

**What cannot be rolled back:** a human decision already recorded. That is intentional —
review decisions are evidence, and evidence that can be rewritten is not evidence. Correcting
one appends a new decision rather than editing the old.

---

## 6. What I would not deploy without

Stated plainly, because being asked to ship without these is the moment to push back.

- **A golden set** of hand-labelled customer contracts, run on every deploy (§3.5)
- **R1 as a publish gate**, not a report line
- **A pinned model version** and an owner for upgrades
- **Named accountability** for the review queue — a queue nobody owns is an auto-approve
  with extra steps
- **A written statement of what the system does not do**, given to the customer
