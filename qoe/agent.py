"""
The orchestrator — deterministic Python, NOT an LLM agent. It sequences the two agents,
enforces the human gate, and hands final mappings to deterministic tools.

    contract text ──► [AGENT 1: Extractor]  "what does it say?"
                              │ facts
                              ▼
        + ACV figures ──► [AGENT 2: Classifier]  "what does it mean?"
                              │ proposal
                              ▼
                      [ human-approval gate ]  judgmental / low-confidence
                              │ final mapping
                              ▼
                   [ deterministic tools ]  ARR waterfall, retention

Every stage is logged so an error is traceable to reading vs reasoning.
"""
from __future__ import annotations
from dataclasses import asdict

from . import RunAborted
from .extract import Extractor, ExtractedFacts, RuleBasedExtractor
from .llm import Classifier, Proposal, RuleBasedClassifier
from .review import needs_review, human_decision
from .audit import AuditLog
from . import tools


def _failed_facts(err: Exception) -> ExtractedFacts:
    """A read that errored is not a clean read. Zero confidence sends it to the gate."""
    return ExtractedFacts(
        license_model="unknown", mentions_conversion=False, has_usage_component=False,
        has_side_letter=False, side_letter_summary="",
        notable_terms=[f"agent_call_failed:{type(err).__name__}"], confidence=0.0,
    )


def _failed_proposal(err: Exception) -> Proposal:
    """
    Same for reasoning. An empty bucket matches no branch in tools.arr_waterfall, so this
    must never survive to the math — and it cannot, because confidence 0.0 plus a flag
    guarantees needs_review() routes it to a human first.
    """
    return Proposal(
        rev_treatment="", arr_bucket="", confidence=0.0,
        rationale=f"model call failed: {err}",
        flags=[f"agent_call_failed:{type(err).__name__}"],
    )


class DiligenceAgent:
    def __init__(self, extractor: Extractor | None = None,
                 classifier: Classifier | None = None) -> None:
        self.extractor = extractor or RuleBasedExtractor()
        self.classifier = classifier or RuleBasedClassifier()
        self.audit = AuditLog()

    def run(self, contracts: list) -> dict:
        mappings: list[dict] = []
        auto = reviewed = corrected = failed = 0

        for c in contracts:
            cd = asdict(c) if not isinstance(c, dict) else c

            # A live model on a free tier will occasionally fail a call outright. Isolate
            # it per contract: one bad response should cost one contract's automation, not
            # the whole run. The failure routes to the human gate rather than being
            # retried into a different answer — silence is not a low-confidence opinion.
            call_failed = False

            # --- AGENT 1: read ---
            try:
                facts = self.extractor.extract(cd["contract_text"])
            except RunAborted:
                # Run-level, not contract-level: quota gone or budget spent. Every
                # remaining call would fail identically, so stop rather than emit the
                # same error twenty times and leave a half-real result behind.
                raise
            except Exception as e:      # noqa: BLE001 - degraded, never swallowed
                print(f"  [!] {cd['contract_id']} extraction failed -> human gate: {e}")
                facts, call_failed = _failed_facts(e), True

            # --- AGENT 2: reason ---
            if call_failed:
                # No point asking agent 2 to reason over a read that never happened — it
                # would burn a call against the quota to produce a guess with no evidence
                # behind it. Skip straight to the gate.
                proposal = _failed_proposal(RuntimeError("upstream extraction failed"))
            else:
                try:
                    proposal = self.classifier.propose(
                        facts, cd["prior_acv"], cd["current_acv"])
                except RunAborted:
                    raise
                except Exception as e:  # noqa: BLE001 - degraded, never swallowed
                    print(f"  [!] {cd['contract_id']} classification failed -> gate: {e}")
                    proposal, call_failed = _failed_proposal(e), True

            failed += int(call_failed)

            # --- human gate ---
            if needs_review(proposal):
                decision = human_decision(proposal, cd)
                final_treatment = decision["rev_treatment"]
                final_bucket = decision["arr_bucket"]
                source = "human_reviewed"
                reviewed += 1
                corrected += int(decision["corrected"])
            else:
                final_treatment = proposal.rev_treatment
                final_bucket = proposal.arr_bucket
                source = "agent_auto"
                auto += 1

            self.audit.log(
                contract_id=cd["contract_id"], customer=cd["customer"],
                # stage 1 — reading
                read_license_model=facts.license_model,
                read_conversion=facts.mentions_conversion,
                read_usage=facts.has_usage_component,
                read_side_letter=facts.has_side_letter,
                read_confidence=facts.confidence,
                # stage 2 — reasoning
                proposed_treatment=proposal.rev_treatment,
                proposed_bucket=proposal.arr_bucket,
                confidence=proposal.confidence, flags=proposal.flags,
                # The model's stated reasoning. Logged because a reviewer needs to see WHY
                # the model concluded what it did, not just what it concluded — a proposal
                # without a rationale is not reviewable, it is only approvable.
                rationale=proposal.rationale,
                # outcome
                routed_to=source, final_treatment=final_treatment, final_bucket=final_bucket,
                call_failed=call_failed,
            )
            mappings.append({
                "contract_id": cd["contract_id"], "customer": cd["customer"],
                "prior_acv": cd["prior_acv"], "current_acv": cd["current_acv"],
                "arr_bucket": final_bucket, "rev_treatment": final_treatment,
            })

        return {
            "mappings": mappings,
            "waterfall": tools.arr_waterfall(mappings),
            "retention": tools.retention(mappings),
            "counts": {"auto_approved": auto, "human_reviewed": reviewed,
                       "human_corrections": corrected, "call_failures": failed,
                       "total": len(contracts)},
            "audit": self.audit,
        }
