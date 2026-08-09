"""
End-to-end demo. Run from the repo root:

    python run_demo.py                 # offline stubs, no credentials needed
    QOE_USE_ADK=1 python run_demo.py   # real Gemini agents via Google ADK

Set N_CONTRACTS=2 for a cheap first live run.
"""
from __future__ import annotations
import os

# Load .env (keeps GOOGLE_API_KEY out of your shell history and out of git).
# Default: ./.env in the project root.
# Keeping secrets outside the repo? Point QOE_ENV_FILE at the file instead, e.g.
#   $env:QOE_ENV_FILE = "C:\\Users\\you\\secrets\\.env"
try:
    from dotenv import load_dotenv
    _env_path = os.getenv("QOE_ENV_FILE") or os.path.join(os.path.dirname(__file__), ".env")
    if os.path.exists(_env_path):
        # utf-8-sig: strips the BOM a Notepad-saved .env carries, which would otherwise
        # bind to the first key and make GOOGLE_API_KEY look absent. See smoke_test.py.
        load_dotenv(_env_path, encoding="utf-8-sig")
    else:
        print(f"[env] no .env found at {_env_path} — relying on shell environment")
except ImportError:
    pass

from qoe.generate import generate, write_dataset
from qoe.agent import DiligenceAgent
from qoe.evaluate import evaluate, confidence_calibration, format_confidence_calibration
from qoe.adk_adapter import get_agents


def _fmt(x):
    return f"${x:,.0f}" if isinstance(x, (int, float)) else str(x)


def _pct(x):
    """
    Metrics are legitimately None when their denominator is zero — model_auto_accuracy
    has no meaning if nothing was auto-approved, which is exactly what a live run with a
    hard-flagging classifier produces. Formatting that as a percentage crashed the demo
    after the pipeline had already done all its work.
    """
    return "n/a" if x is None else f"{x:.1%}"


def _meta(golden: bool):
    """Label, banner note, and whether this dataset's scores count as evidence."""
    if golden:
        return ("Golden · 10 hand-written contracts",
                "EVIDENCE — labels reasoned from ASC 606 independently of the contract text.",
                True)
    return ("Generated · 20 synthetic contracts",
            "VOLUME FIXTURE — labels and text come from the same rules, so accuracy here "
            "measures the generator. The ARR arithmetic is still valid.",
            False)


def _run_dataset(golden: bool):
    """
    Run the pipeline over one dataset and return (contracts, result, eval).

    Called for the dataset the user did NOT request, so the cockpit can carry both. It is
    free: every contract in both sets is already cached, so this costs no API calls.
    """
    from qoe.evaluate import evaluate as _eval
    if golden:
        from qoe.golden import load as load_golden
        cs = load_golden()
    else:
        cs = generate(n=int(os.getenv("N_CONTRACTS", "20")), seed=7)
    ex, cl = get_agents()
    res = DiligenceAgent(extractor=ex, classifier=cl).run(cs)
    return cs, res, _eval(cs, res, labels_independent=golden)


def main() -> None:
    here = os.path.dirname(__file__)
    n = int(os.getenv("N_CONTRACTS", "20"))

    # Two datasets, deliberately different in kind.
    #   generated  volume, and the measured live results
    #   golden     ten hand-written contracts with hand-reasoned labels, which is the only
    #              set where the grading is not partly circular
    golden = os.getenv("QOE_DATASET") == "golden"
    if golden:
        from qoe.golden import load as load_golden
        contracts = load_golden()
        print(f"[dataset] golden — {len(contracts)} hand-written contracts, "
              f"labels reasoned independently of the text")
    else:
        contracts = generate(n=n, seed=7)
        write_dataset(contracts, os.path.join(here, "data"))
        print(f"[dataset] generated — {len(contracts)} synthetic contracts. "
              f"VOLUME FIXTURE ONLY:\n"
              f"           labels and text come from the same rules, so accuracy here "
              f"measures the\n"
              f"           generator, not the model. Use QOE_DATASET=golden for any "
              f"measured claim.")

    extractor, classifier = get_agents()
    print(f"[agent 1 · read]   {type(extractor).__name__}")
    print(f"[agent 2 · reason] {type(classifier).__name__}")

    agent = DiligenceAgent(extractor=extractor, classifier=classifier)
    result = agent.run(contracts)

    # Report quota spent. On a free tier the daily allowance is the scarce resource, and
    # the failure mode is not noticing you spent it — so make it visible every run rather
    # than something you discover in a console the next day.
    if os.getenv("QOE_USE_ADK") == "1":
        from qoe.adk_adapter import calls_made, _MAX_CALLS
        n_new = calls_made()
        print(f"\n[quota] {n_new} live API call{'' if n_new == 1 else 's'} this run "
              f"(budget {_MAX_CALLS}) · {2 * len(contracts) - n_new} served from cache")
    result["audit"].write(os.path.join(here, "out"))

    w, r, c = result["waterfall"], result["retention"], result["counts"]

    print("\n=== ARR WATERFALL (deterministic tool output) ===")
    for k in ["beginning_arr", "new", "expansion", "contraction", "churn", "conversion", "ending_arr"]:
        print(f"  {k:>14}: {_fmt(w[k])}")

    print("\n=== RETENTION (returning base) ===")
    print(f"  base ARR:              {_fmt(r['base_arr'])}")
    print(f"  gross $ retention:     {r['gross_dollar_retention']:.1%}")
    print(f"  net $ retention:       {r['net_dollar_retention']:.1%}")

    print("\n=== HUMAN-IN-THE-LOOP ECONOMICS ===")
    print(f"  auto-approved:         {c['auto_approved']}/{c['total']}")
    print(f"  routed to human:       {c['human_reviewed']}/{c['total']}")
    print(f"  human corrections:     {c['human_corrections']}")
    if c.get("call_failures"):
        print(f"  model call failures:   {c['call_failures']}  (degraded to human review)")

    ev = evaluate(contracts, result, labels_independent=golden)
    print("\n=== EVALUATION ===" if golden else
          "\n=== EVALUATION (NOT EVIDENCE — circular labels, see above) ===")
    print(f"  agent 1 extraction accuracy: {_pct(ev['extraction_accuracy'])}")
    print(f"  model auto-accuracy:         {_pct(ev['model_auto_accuracy'])}  (auto-approved only)")
    print(f"  auto-approved share:         {_pct(ev['auto_approved_share'])}")
    gr = ev["gate_recall_on_model_errors"]
    print(f"  gate recall on model errors: {'n/a (no errors)' if gr is None else _pct(gr)}")
    # The stricter of the two, and the one to believe. Measured against the expert's view of
    # which contracts are judgemental, not against whether the model's label came out wrong.
    print(f"  gate recall vs expert:       {_pct(ev['gate_recall_vs_expert'])}"
          f"   <- the honest one")
    if ev["review_misses"]:
        print(f"  REVIEW MISSES:               {', '.join(ev['review_misses'])}"
              f"   (auto-approved, expert wanted review)")
        print(f"  false-clear rate:            {_pct(ev['false_clear_rate'])} of auto-approvals")
    print(f"  final pipeline accuracy:     {_pct(ev['final_pipeline_accuracy'])}")
    print(f"  auto errors escaped:         {ev['auto_errors_escaped']}   (target: 0)")
    print(f"  -- error attribution --")
    print(f"     reading errors (agent 1):   {ev['reading_errors']}")
    print(f"     reasoning errors (agent 2): {ev['reasoning_errors']}")

    audit_csv = os.path.join(here, "out", "audit_trail.csv")
    if os.path.exists(audit_csv):
        print(format_confidence_calibration(confidence_calibration(audit_csv)))

    # The deliverable. ONE cockpit carrying BOTH datasets, switchable in the browser.
    #
    # Two files meant holding in your head which company was on screen, and getting it wrong
    # is silent — every number on the page stays internally consistent when you open the
    # other one. So the report always builds both: whichever dataset was requested becomes
    # the active tab, and the other is embedded alongside it.
    from qoe import history
    from qoe.report import write_report, build_dataset

    def _prepare(cs, label, note, is_evidence, res, evl):
        h = history.build_history(cs)
        problems = history.verify_anchors(cs, h)
        if problems:
            # A history that has drifted off its anchors describes a different company than
            # the one the agents classified. Fail loudly rather than quietly report it.
            raise AssertionError(f"history anchors broken ({label}):\n  "
                                 + "\n  ".join(problems[:5]))
        print(f"[history] {label}: {len(h['facts'])} product-months, anchors verified")
        return build_dataset(cs, res, evl, h, label, note, is_evidence)

    other_cs, other_res, other_ev = _run_dataset(not golden)
    mine = _prepare(contracts, *_meta(golden), result, ev)
    theirs = _prepare(other_cs, *_meta(not golden), other_res, other_ev)
    datasets = {"golden" if golden else "generated": mine,
                "generated" if golden else "golden": theirs}

    model_label = (f"live · {os.getenv('QOE_MODEL', 'gemini-3.5-flash-lite')}"
                   if os.getenv("QOE_USE_ADK") == "1" else "offline rule-based stubs")
    report = write_report(datasets, os.path.join(here, "out", "qoe_cockpit.html"),
                          model_label, active="golden" if golden else "generated")

    print(f"\nAudit trail -> out/audit_trail.csv (per-stage columns)")
    print(f"Cockpit     -> {os.path.relpath(report, here)}  (open in a browser)\n")


if __name__ == "__main__":
    main()
