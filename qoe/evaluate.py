"""
Evaluation harness. The two-agent split buys us something a single agent cannot give:
we can attribute every failure to a stage.

    READING error   -> Agent 1 misread the contract (extraction wrong)
    REASONING error -> Agent 1 read it correctly, Agent 2 still concluded wrong

That distinction tells you where to spend effort: a better extraction prompt vs. a better
ASC 606 rubric. It is also the first thing a skeptical reviewer will push on.
"""
from __future__ import annotations

import csv
from collections import Counter

from .review import CONFIDENCE_THRESHOLD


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


def _load_audit_csv(path: str) -> list[dict]:
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _proposal_incorrect(rec: dict) -> bool:
    return rec["final_treatment"] != rec["proposed_treatment"]


def _threshold_candidates(confidences: list[float]) -> list[float]:
    """
    Every cut T where 'escalate if confidence < T' changes its answer.

    Includes the configured gate threshold, each distinct confidence score (a contract
    at 0.95 stops escalating exactly at T=0.95), and one step above each score (where
    that contract starts escalating).
    """
    distinct = sorted(set(confidences))
    candidates = {CONFIDENCE_THRESHOLD}
    for c in distinct:
        candidates.add(c)
        if c < distinct[-1]:
            candidates.add(round(c + 0.01, 2))
    return sorted(candidates)


def confidence_calibration(audit_csv_path: str) -> dict:
    """
    Measure whether stated confidence separates correct from incorrect proposals.

    Reads the cached audit trail only — no pipeline re-run, no API calls. A proposal is
    incorrect when the human changed the treatment (final != proposed).
    """
    rows = _load_audit_csv(audit_csv_path)
    confidences = [float(r["confidence"]) for r in rows]
    incorrect = [_proposal_incorrect(r) for r in rows]
    n_errors = sum(incorrect)

    dist = Counter(confidences)
    conf_min, conf_max = min(confidences), max(confidences)

    correct_confs = [c for c, bad in zip(confidences, incorrect) if not bad]
    incorrect_confs = [c for c, bad in zip(confidences, incorrect) if bad]

    distinct = sorted(set(confidences))
    sweep = []
    prev = None
    for t in _threshold_candidates(confidences):
        escalated = sum(1 for c in confidences if c < t)
        caught = sum(1 for c, bad in zip(confidences, incorrect) if bad and c < t)
        key = (escalated, caught)
        is_named = abs(t - CONFIDENCE_THRESHOLD) < 1e-9 or t in distinct
        if key == prev and not is_named:
            continue
        prev = key
        label = f"{t:.2f}"
        if abs(t - CONFIDENCE_THRESHOLD) < 1e-9:
            label = f"{t:.2f} (configured)"
        sweep.append({
            "threshold": t,
            "threshold_label": label,
            "escalated": escalated,
            "n_contracts": len(rows),
            "errors_caught": caught,
            "n_errors": n_errors,
        })

    flag_escalated = sum(1 for r in rows if r["flags"].strip())
    flag_caught = sum(1 for r, bad in zip(rows, incorrect)
                      if bad and r["flags"].strip())

    return {
        "n_contracts": len(rows),
        "confidence_distribution": dict(sorted(dist.items())),
        "confidence_min": conf_min,
        "confidence_max": conf_max,
        "configured_threshold": CONFIDENCE_THRESHOLD,
        "mean_confidence_correct": (round(sum(correct_confs) / len(correct_confs), 4)
                                    if correct_confs else None),
        "mean_confidence_incorrect": (round(sum(incorrect_confs) / len(incorrect_confs), 4)
                                      if incorrect_confs else None),
        "n_correct": len(correct_confs),
        "n_incorrect": len(incorrect_confs),
        "threshold_sweep": sweep,
        "flag_rule": {
            "escalated": flag_escalated,
            "n_contracts": len(rows),
            "errors_caught": flag_caught,
            "n_errors": n_errors,
        },
    }


def format_confidence_calibration(report: dict) -> str:
    """Plain-text summary in the same style as run_demo.py evaluation output."""
    lines = ["\n=== CONFIDENCE CALIBRATION (cached audit trail) ==="]

    lines.append("  confidence distribution:")
    for conf, count in report["confidence_distribution"].items():
        lines.append(f"    {conf:.2f}: {count} contract{'s' if count != 1 else ''}")
    floor_gap = report["confidence_min"] - report["configured_threshold"]
    lines.append(
        f"  range: {report['confidence_min']:.2f} - {report['confidence_max']:.2f} "
        f"(floor {floor_gap:.2f} above configured {report['configured_threshold']:.2f} threshold)"
    )

    mc = report["mean_confidence_correct"]
    mi = report["mean_confidence_incorrect"]
    lines.append(
        f"  mean confidence, correct proposals:   {mc:.4f}  (n={report['n_correct']})"
        if mc is not None else "  mean confidence, correct proposals:   n/a"
    )
    if mi is not None:
        if report["n_incorrect"] == 1:
            lines.append(
                f"  mean confidence, incorrect proposals: {mi:.4f}  "
                f"(n=1 - not evidence of separation)"
            )
        else:
            lines.append(
                f"  mean confidence, incorrect proposals: {mi:.4f}  "
                f"(n={report['n_incorrect']})"
            )
    else:
        lines.append("  mean confidence, incorrect proposals: n/a (no errors)")

    lines.append("")
    lines.append("  threshold sweep (escalate if confidence < T):")
    for row in report["threshold_sweep"]:
        lines.append(
            f"    T={row['threshold_label']:>14}: "
            f"{row['escalated']}/{row['n_contracts']} escalated, "
            f"{row['errors_caught']}/{row['n_errors']} errors caught"
        )

    fr = report["flag_rule"]
    lines.append("")
    lines.append("  flag-only rule (escalate if flags non-empty):")
    lines.append(
        f"    {'':>18} "
        f"{fr['escalated']}/{fr['n_contracts']} escalated, "
        f"{fr['errors_caught']}/{fr['n_errors']} errors caught"
    )

    # Interpretation — separability at a usable threshold, not a calibration claim.
    configured = next(
        (r for r in report["threshold_sweep"]
         if abs(r["threshold"] - report["configured_threshold"]) < 1e-9),
        None,
    )
    configured_fired = configured and configured["escalated"] > 0
    catching_rows = [r for r in report["threshold_sweep"] if r["errors_caught"] > 0]
    if catching_rows and not configured_fired:
        best = catching_rows[0]
        lines.append("")
        lines.append(
            f"  configured {report['configured_threshold']:.2f} threshold fired "
            f"{configured['escalated']}/{report['n_contracts']} times. "
            f"The only cut that catches the error is T~{best['threshold']:.2f} "
            f"({best['escalated']}/{report['n_contracts']} escalated) - a threshold "
            f"that could not have been chosen before seeing which contract was wrong. "
            f"Flags catch the same error at {fr['escalated']}/{report['n_contracts']} "
            f"escalation cost, chosen from domain reasoning rather than fitted to the run."
        )

    return "\n".join(lines)
