"""
Evaluation harness. The two-agent split buys us something a single agent cannot give:
we can attribute every failure to a stage.

    READING error   -> Agent 1 misread the contract (extraction wrong)
    REASONING error -> Agent 1 read it correctly, Agent 2 still concluded wrong

That distinction tells you where to spend effort: a better extraction prompt vs. a better
ASC 606 rubric. It is also the thing an interviewer will push on.
"""
from __future__ import annotations


def _read_ok(rec: dict, g) -> bool:
    """
    Did agent 1 read the contract correctly?

    license_model belongs in this check and was missing from it. Without it, an extractor
    that misreads 'hybrid' as 'subscription' looks like a clean read, so the wrong
    treatment agent 2 then derives from it gets charged to REASONING. That is the exact
    diagnostic the two-agent split exists to produce, pointing at the wrong stage — and it
    matters more with a live model, which misreads license models far more readily than
    the keyword-matching offline stub.
    """
    return (
        rec["read_license_model"] == g.license_type
        and rec["read_side_letter"] == g.has_side_letter
        and rec["read_usage"] == g.has_usage_component
        and rec["read_conversion"] == g.is_conversion
    )


def evaluate(contracts: list, result: dict, labels_independent: bool = False) -> dict:
    """
    `labels_independent` says whether the ground truth was reasoned separately from the
    contract text, or produced by the same rules that wrote it.

    It is not a formatting flag. On the generated set the label, the review requirement and
    the sentence all come from the same handful of variables in `generate.py`, so the model
    is graded against the logic that authored the prose it read. Those scores measure the
    generator's internal consistency and cannot measure the model. The gap is not
    theoretical: the generated set reports 100% gate recall against expert judgement and the
    golden set reports 71%, on the same code, because only the golden labels were reasoned
    independently.

    Accuracy claims therefore come from the golden set only. The generated set exists to
    give the bridge, ladder, cohort and concentration exhibits enough volume to be worth
    looking at — a job that does not require its labels to mean anything.
    """
    gt = {c.contract_id: c for c in contracts}
    audit = {r["contract_id"]: r for r in result["audit"].records}

    auto_total = auto_correct = 0
    model_wrong_total = model_wrong_caught = 0
    read_errors = reasoning_errors = 0

    for cid, rec in audit.items():
        g = gt[cid]

        # --- stage 1: did the extractor read the contract correctly? ---
        read_ok = _read_ok(rec, g)

        # --- stage 2: was the final proposal right? ---
        model_wrong = (rec["proposed_treatment"] != g.gt_rev_treatment
                       or rec["proposed_bucket"] != g.gt_arr_bucket)

        if model_wrong:
            model_wrong_total += 1
            model_wrong_caught += int(rec["routed_to"] == "human_reviewed")
            if not read_ok:
                read_errors += 1        # bad input caused the bad answer
            else:
                reasoning_errors += 1   # read it right, still got it wrong

        if rec["routed_to"] == "agent_auto":
            auto_total += 1
            auto_correct += int(not model_wrong)

    final_correct = sum(
        1 for cid, rec in audit.items()
        if rec["final_treatment"] == gt[cid].gt_rev_treatment
        and rec["final_bucket"] == gt[cid].gt_arr_bucket
    )
    extraction_correct = sum(1 for cid, rec in audit.items() if _read_ok(rec, gt[cid]))
    # --- gate recall against EXPERT JUDGEMENT, not against model errors ---------------
    #
    # `gate_recall_on_model_errors` below only counts contracts whose LABEL came out wrong.
    # A contract the model labelled correctly for entirely the wrong reason is invisible to
    # it — and that is the failure diligence actually fears, because nothing looks wrong.
    #
    # `gt_requires_review` is the expert's own view of which contracts are judgemental,
    # independent of whether the model happened to land on the right word. Measuring the
    # gate against that is the honest test, and it scores materially lower.
    #
    # Found by the golden set: two contracts (a ramp deal whose side letter the extractor
    # missed, and a seat-based deal whose mid-term true-ups are contract modifications) were
    # auto-approved at confidence 1.0 with the correct label and no flags. Both should have
    # been reviewed. Neither registered on any metric that existed before this one.
    need_review = [cid for cid in audit if gt[cid].gt_requires_review]
    escalated_of_needed = [cid for cid in need_review
                           if audit[cid]["routed_to"] == "human_reviewed"]
    missed_review = [cid for cid in need_review if audit[cid]["routed_to"] == "agent_auto"]
    auto_ids = [cid for cid in audit if audit[cid]["routed_to"] == "agent_auto"]

    n = len(audit)
    return {
        "n_contracts": n,
        "labels_independent": labels_independent,
        "gate_recall_vs_expert": (round(len(escalated_of_needed) / len(need_review), 3)
                                  if need_review else None),
        "review_misses": missed_review,
        "false_clear_rate": (round(len(missed_review) / len(auto_ids), 3)
                             if auto_ids else None),
        "extraction_accuracy": round(extraction_correct / n, 3) if n else None,
        "model_auto_accuracy": round(auto_correct / auto_total, 3) if auto_total else None,
        "auto_approved_share": round(auto_total / n, 3) if n else None,
        "gate_recall_on_model_errors": (round(model_wrong_caught / model_wrong_total, 3)
                                        if model_wrong_total else None),
        "final_pipeline_accuracy": round(final_correct / n, 3) if n else None,
        "auto_errors_escaped": auto_total - auto_correct,
        "reading_errors": read_errors,
        "reasoning_errors": reasoning_errors,
    }
