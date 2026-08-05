"""
The golden set — hand-written contracts with hand-reasoned labels.

`generate.py` writes both the contract text and its ground-truth label from the same rules.
Grading a model against that is partly circular: it is being scored against the logic that
produced the sentence it read. It is the strongest available criticism of the 100% extraction
figure, and no amount of extra synthetic volume answers it.

These ten contracts do. The prose was written first, burying terms in sentences the way real
paper does; the label was then reasoned from ASC 606 against that prose. Neither was
generated, and neither was derived from the other.

Two roles, and both matter:

  REGRESSION   the labels do not move, so a prompt edit or a provider's silent model update
               shows up as a measurable drop rather than as nothing at all. This is the only
               control that catches quiet degradation — see docs/RUNBOOK.md section 3.5.

  EVIDENCE     two contracts are marked `taxonomy_limited`: their correct treatment cannot be
               expressed by the five-label enum at all. They are included deliberately. A
               test set containing only questions the schema can answer can never reveal that
               the schema is the problem.

Run it:
    QOE_DATASET=golden python run_demo.py
"""
from __future__ import annotations
import json, os

from .generate import Contract

_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "data", "golden",
                     "contracts.json")


def load(path: str | None = None) -> list[Contract]:
    """Load the golden contracts as ordinary Contract objects."""
    with open(path or _PATH, encoding="utf-8") as f:
        raw = json.load(f)

    out: list[Contract] = []
    for c in raw["contracts"]:
        # One line per contract. The golden set exists to test READING and REASONING, and a
        # product-level split would only add generated detail to a hand-written fixture —
        # reintroducing exactly the machine-made structure this set exists to avoid.
        lines = [{"product": c["product"],
                  "prior_acv": c["prior_acv"],
                  "current_acv": c["current_acv"]}]
        out.append(Contract(
            contract_id=c["contract_id"], customer=c["customer"], product=c["product"],
            license_type=c["license_type"],
            prior_acv=c["prior_acv"], current_acv=c["current_acv"],
            has_side_letter=c["has_side_letter"], side_letter_note=c["side_letter_note"],
            is_conversion=c["is_conversion"], has_usage_component=c["has_usage_component"],
            contract_text=c["contract_text"],
            gt_rev_treatment=c["gt_rev_treatment"], gt_arr_bucket=c["gt_arr_bucket"],
            gt_requires_review=c["gt_requires_review"], lines=lines,
        ))
    return out


def metadata(path: str | None = None) -> dict[str, dict]:
    """Per-contract rationale and taxonomy flag, keyed by contract id."""
    with open(path or _PATH, encoding="utf-8") as f:
        raw = json.load(f)
    return {c["contract_id"]: {"rationale": c["label_rationale"],
                               "taxonomy_limited": c.get("taxonomy_limited", False)}
            for c in raw["contracts"]}
