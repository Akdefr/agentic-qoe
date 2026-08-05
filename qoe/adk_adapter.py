"""
Google ADK adapters — the real-model implementations of BOTH agents.

    AGENT 1  ADKExtractor   : contract text  -> structured facts   ("what does it say?")
    AGENT 2  ADKClassifier  : facts + ACV    -> treatment + bucket ("what does it mean?")

Two separate LlmAgents, each with a narrow job and its own output schema. The classifier
never sees raw contract text, so a wrong answer is attributable to one stage.

VERIFIED against google-adk 2.6.1 + gemini-flash-latest (see adk_probe.py).

Everything below the prompts is defensive plumbing for one reason: a live model is an
unreliable narrator on a free tier. It rate-limits, it occasionally wraps JSON in a
markdown fence, and it can return a category that does not exist. Each of those has a
specific answer here, and none of them is "let the model try again until it agrees."

Setup (Windows PowerShell):
    python -m venv .venv ; .venv\\Scripts\\Activate.ps1
    pip install -r requirements.txt
    $env:QOE_ENV_FILE = "C:\\path\\to\\.env.txt"   # real extension, Explorer hides it
    python smoke_test.py && python adk_probe.py    # isolate credentials, then framework
    $env:QOE_USE_ADK = "1"
    python run_demo.py
"""
from __future__ import annotations
import hashlib, json, os, re, threading, time
from typing import Any

from . import RunAborted
from .extract import Extractor, ExtractedFacts
from .llm import Classifier, Proposal

TREATMENTS = ["ratable_subscription", "point_in_time_license",
              "license_plus_ratable_support", "ratable_conversion", "usage_variable"]
BUCKETS = ["new", "expansion", "contraction", "churn", "flat", "conversion"]
LICENSE_MODELS = ["subscription", "perpetual", "hybrid", "unknown"]

# Pin the model. Do NOT use a '-latest' alias here.
#
# Free-tier quota is per model, per day, and the newest models get the smallest allocation:
# 'gemini-flash-latest' resolved to gemini-3.6-flash, which allows 20 requests/DAY. This
# POC needs 40 (2 agents x 20 contracts), so that alias can never complete a full run --
# and because the alias moves, the run would break again later for no visible reason.
# gemini-3.5-flash-lite allows 500/day and 15/min. Check your own limits at
# https://ai.dev/rate-limit before changing this.
DEFAULT_MODEL = "gemini-3.5-flash-lite"

EXTRACTOR_INSTRUCTION = """
You are a contract analyst. Read the SaaS contract text and report ONLY what it says.
Do not decide accounting treatment - that is another agent's job.

Report:
  license_model        - subscription, perpetual, hybrid, or unknown
  mentions_conversion  - true if it describes moving from a perpetual license to a subscription
  has_usage_component  - true if there are metered/consumption/overage or variable-consideration terms
  has_side_letter      - true if a side letter or non-standard addendum is present
  side_letter_summary  - quote or paraphrase the side-letter terms; empty string if none
  notable_terms        - any other clause an accountant should see
  confidence           - 0..1, honest certainty about your reading

If the text is ambiguous, lower confidence. Do not infer facts that are not stated.
"""

CLASSIFIER_INSTRUCTION = f"""
You are a revenue-recognition analyst on a quality-of-earnings diligence.

You receive STRUCTURED FACTS extracted from a contract, plus prior- and current-period
ARR-relevant values from the billing system. You do NOT see the raw contract.

Decide:
  rev_treatment - one of: {', '.join(TREATMENTS)}
  arr_bucket    - one of: {', '.join(BUCKETS)}
  confidence    - 0..1, honest certainty
  rationale     - one or two sentences citing the specific facts you relied on
  flags         - every item a human MUST confirm

Rules:
  - Flag EVERY side letter, perpetual-to-subscription conversion, hybrid license+support
    split, and variable-consideration term.
  - If the extraction confidence is low, your confidence cannot be high.
  - Do NOT compute ARR totals, retention, or any arithmetic. Deterministic tools own all
    math. You only classify.
"""


class AgentCallError(RuntimeError):
    """
    A model call that produced nothing usable — network, quota, or unparseable output.

    Raised rather than swallowed so the orchestrator decides what to do. It routes the
    contract to the human gate, which is the honest destination for "the model did not
    answer": a failed read is not a clean read, and it must not be auto-approved.
    """


# --------------------------------------------------------------------------------------
# Quota throttle
# --------------------------------------------------------------------------------------
# The free tier allows ~15 requests/minute. 20 contracts x 2 agents = 40 calls, and fired
# back-to-back they 429 within seconds. Spacing them is simpler and more predictable than
# reacting to rate-limit errors after the fact, so we do both: space by default, retry if
# the ceiling still gets hit.

_MIN_INTERVAL = float(os.getenv("QOE_MIN_INTERVAL", "4.5"))   # ~13 rpm, under the 15 cap
_last_call_at = 0.0
_throttle_lock = threading.Lock()

# --------------------------------------------------------------------------------------
# Hard call budget
# --------------------------------------------------------------------------------------
# The throttle spaces calls; it does not cap how many happen. On a free tier the daily
# allowance is the scarce resource, and the way it gets destroyed is not one greedy loop —
# it is a retry storm, or an accidental N_CONTRACTS=500, quietly draining the day's quota
# before anyone looks at the console. This is a circuit breaker: exceed the budget and the
# run stops with a clear message instead of continuing to spend.
_MAX_CALLS = int(os.getenv("QOE_MAX_CALLS", "60"))     # 20 contracts x 2 agents + headroom
_calls_made = 0


class CallBudgetExceeded(RunAborted):
    """The run tried to spend more quota than it was allowed. Ends the run."""


class DailyQuotaExhausted(RunAborted):
    """The model's per-day free allowance is gone. It will not return today."""


def _spend_one() -> None:
    global _calls_made
    with _throttle_lock:
        if _calls_made >= _MAX_CALLS:
            raise CallBudgetExceeded(
                f"call budget of {_MAX_CALLS} reached — stopping before more quota is used. "
                f"Raise QOE_MAX_CALLS only if you mean to; free-tier allowances are per "
                f"model, per day and do not refill until midnight Pacific."
            )
        _calls_made += 1


def calls_made() -> int:
    return _calls_made


def _throttle() -> None:
    global _last_call_at
    with _throttle_lock:
        wait = _MIN_INTERVAL - (time.monotonic() - _last_call_at)
        if wait > 0:
            time.sleep(wait)
        _last_call_at = time.monotonic()


def _is_daily_quota(exc: Exception) -> bool:
    """
    A per-DAY 429 is terminal; a per-MINUTE 429 is not.

    Retrying a minute-rate limit is correct — waiting is exactly the fix. Retrying a daily
    limit is not: the quota does not return for hours, so every attempt is a guaranteed
    failure that burns wall-clock and muddies the error. Google distinguishes them in the
    quotaId, so read it rather than treating all 429s alike.
    """
    t = str(exc)
    return "PerDay" in t or "RequestsPerDay" in t


def _is_retryable(exc: Exception) -> bool:
    if _is_daily_quota(exc):
        return False
    text = str(exc)
    return any(s in text for s in ("RESOURCE_EXHAUSTED", "429", "500", "503", "UNAVAILABLE",
                                   "DEADLINE_EXCEEDED"))


# --------------------------------------------------------------------------------------
# Response cache
# --------------------------------------------------------------------------------------
# Re-running the demo to regenerate the README table would otherwise cost another 40 calls
# against a ~1500/day ceiling. Caching on (model, instruction, prompt) makes a re-run free
# and — combined with temperature=0 — makes the published numbers reproducible rather than
# a snapshot of one lucky sampling run.

_CACHE_DIR = os.path.join(os.path.dirname(os.path.dirname(__file__)), "out", "llm_cache")
_CACHE_ON = os.getenv("QOE_CACHE", "1") == "1"
_RAW_LOG = os.path.join(os.path.dirname(os.path.dirname(__file__)), "out", "raw_responses.jsonl")


def _cache_key(model: str, instruction: str, prompt: str) -> str:
    blob = f"{model}\x00{instruction}\x00{prompt}".encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _cache_get(key: str) -> dict[str, Any] | None:
    if not _CACHE_ON:
        return None
    path = os.path.join(_CACHE_DIR, f"{key}.json")
    if not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, json.JSONDecodeError):
        return None


def _cache_put(key: str, value: dict[str, Any]) -> None:
    if not _CACHE_ON:
        return
    os.makedirs(_CACHE_DIR, exist_ok=True)
    with open(os.path.join(_CACHE_DIR, f"{key}.json"), "w", encoding="utf-8") as f:
        json.dump(value, f, indent=2)


def _log_raw(agent: str, session_key: str, raw: str, cached: bool) -> None:
    """Raw model output goes to a sidecar file, not the audit CSV — that stays scannable."""
    os.makedirs(os.path.dirname(_RAW_LOG), exist_ok=True)
    with open(_RAW_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps({"agent": agent, "session": session_key,
                            "cached": cached, "raw": raw}) + "\n")


# --------------------------------------------------------------------------------------
# Tolerant JSON parsing
# --------------------------------------------------------------------------------------

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


def _parse_json(text: str) -> dict[str, Any]:
    """
    output_schema usually yields clean JSON, but 'usually' is not a control. Strip a
    markdown fence, then fall back to the outermost {...} span, before giving up.
    """
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    m = _FENCE_RE.search(text)
    if m:
        try:
            return json.loads(m.group(1))
        except json.JSONDecodeError:
            pass
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        try:
            return json.loads(text[start:end + 1])
        except json.JSONDecodeError:
            pass
    raise AgentCallError(f"could not parse model output as JSON: {text[:200]!r}")


def _coerce_confidence(value: Any) -> float:
    try:
        return max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return 0.0


# --------------------------------------------------------------------------------------
# Schemas
# --------------------------------------------------------------------------------------
# Literal (not str) so the enum is enforced at the API boundary. The defensive re-check
# after parsing is not redundant: constrained decoding is a vendor behaviour, and the one
# failure this project cannot tolerate is an out-of-vocabulary arr_bucket, which falls
# through every branch of tools.arr_waterfall and is silently counted as 'flat' — a wrong
# ARR bridge that still reconciles.


def _facts_schema():
    from typing import Literal
    from pydantic import BaseModel, Field

    class FactsSchema(BaseModel):
        license_model: Literal["subscription", "perpetual", "hybrid", "unknown"]
        mentions_conversion: bool
        has_usage_component: bool
        has_side_letter: bool
        side_letter_summary: str = ""
        notable_terms: list[str] = Field(default_factory=list)
        confidence: float = Field(ge=0.0, le=1.0)
    return FactsSchema


def _proposal_schema():
    from typing import Literal
    from pydantic import BaseModel, Field

    class ProposalSchema(BaseModel):
        rev_treatment: Literal["ratable_subscription", "point_in_time_license",
                               "license_plus_ratable_support", "ratable_conversion",
                               "usage_variable"]
        arr_bucket: Literal["new", "expansion", "contraction", "churn", "flat", "conversion"]
        confidence: float = Field(ge=0.0, le=1.0)
        rationale: str
        flags: list[str] = Field(default_factory=list)
    return ProposalSchema


class _ADKBase:
    """Shared ADK plumbing: build an agent, run one turn, return parsed JSON."""

    def __init__(self, name: str, instruction: str, schema, model: str, app_name: str):
        from google.adk.agents import LlmAgent
        from google.adk.runners import InMemoryRunner
        from google.genai import types

        self.app_name = app_name
        self.agent_label = name
        self.instruction = instruction
        self.model = model
        self.agent = LlmAgent(
            name=name, model=model, instruction=instruction,
            output_schema=schema, output_key="result",
            # temperature=0 so the published README numbers are reproducible. A portfolio
            # metric you cannot re-derive is an anecdote.
            generate_content_config=types.GenerateContentConfig(temperature=0.0),
        )
        self.runner = InMemoryRunner(agent=self.agent, app_name=app_name)

    def _call(self, prompt: str, session_key: str) -> dict[str, Any]:
        import asyncio

        key = _cache_key(self.model, self.instruction, prompt)
        hit = _cache_get(key)
        if hit is not None:
            _log_raw(self.agent_label, session_key, json.dumps(hit), cached=True)
            return hit

        attempts = int(os.getenv("QOE_MAX_ATTEMPTS", "3"))
        last: Exception | None = None
        for attempt in range(attempts):
            try:
                # Budget is checked BEFORE the throttle sleep — no point waiting 4.5
                # seconds only to refuse the call.
                _spend_one()
                _throttle()
                # Unique session id per attempt. Retrying into the same id raises
                # "Session with id X already exists" — the first attempt created it before
                # the model call failed — which masks the real error with a bogus one and
                # makes every retry fail for the wrong reason.
                attempt_key = session_key if attempt == 0 else f"{session_key}-r{attempt}"
                raw_text = asyncio.run(self._call_async(prompt, attempt_key))
                _log_raw(self.agent_label, attempt_key, raw_text, cached=False)
                parsed = _parse_json(raw_text)
                _cache_put(key, parsed)
                return parsed
            except RunAborted:
                raise                       # never swallow a run-level stop
            except Exception as e:      # noqa: BLE001 - retried, then re-raised as typed
                last = e
                if _is_daily_quota(e):
                    raise DailyQuotaExhausted(
                        f"{self.agent_label}: DAILY quota exhausted for {self.model}. It "
                        f"does not refill until midnight Pacific, so every remaining call "
                        f"would fail the same way — stopping here. Already-cached contracts "
                        f"still run for free. Original error: {e}"
                    ) from e
                if attempt == attempts - 1 or not _is_retryable(e):
                    break
                backoff = 2 ** attempt * 15   # 503 'high demand' needs real time, not 5s
                print(f"    [retry {attempt + 1}/{attempts - 1}] {type(e).__name__}, "
                      f"waiting {backoff}s")
                time.sleep(backoff)
        raise AgentCallError(f"{self.agent_label} failed after {attempts} attempts: {last}")

    async def _call_async(self, prompt: str, session_key: str) -> str:
        from google.genai import types

        user_id = "diligence"
        # One fresh session per call, deliberately. A shared session would carry contract N
        # into contract N+1's context — which for the classifier means leaking raw contract
        # text it is never supposed to see, quietly collapsing the two-agent split. The
        # sessions are cheap; the isolation is the design.
        await self.runner.session_service.create_session(
            app_name=self.app_name, user_id=user_id, session_id=session_key
        )
        message = types.Content(role="user", parts=[types.Part(text=prompt)])

        final_text = None
        async for event in self.runner.run_async(
            user_id=user_id, session_id=session_key, new_message=message
        ):
            if event.is_final_response() and event.content and event.content.parts:
                final_text = event.content.parts[0].text

        if not final_text:
            raise AgentCallError(f"no final response for session {session_key}")
        return final_text


class ADKExtractor(Extractor, _ADKBase):
    """AGENT 1 — reading."""

    def __init__(self, model: str = DEFAULT_MODEL, app_name: str = "qoe") -> None:
        _ADKBase.__init__(self, "contract_extractor", EXTRACTOR_INSTRUCTION,
                          _facts_schema(), model, app_name)
        self._n = 0

    def extract(self, contract_text: str) -> ExtractedFacts:
        self._n += 1
        raw = self._call(contract_text, f"extract-{self._n}")

        license_model = str(raw.get("license_model", "unknown"))
        confidence = _coerce_confidence(raw.get("confidence"))
        notable = [str(t) for t in (raw.get("notable_terms") or [])]

        if license_model not in LICENSE_MODELS:
            # An unrecognised license model poisons the classifier downstream. Degrade to
            # 'unknown' and zero the confidence so the gate picks it up.
            notable.append(f"off_enum_license_model:{license_model}")
            license_model, confidence = "unknown", 0.0

        return ExtractedFacts(
            license_model=license_model,
            mentions_conversion=bool(raw.get("mentions_conversion")),
            has_usage_component=bool(raw.get("has_usage_component")),
            has_side_letter=bool(raw.get("has_side_letter")),
            side_letter_summary=str(raw.get("side_letter_summary", "")),
            notable_terms=notable,
            confidence=confidence,
        )


class ADKClassifier(Classifier, _ADKBase):
    """AGENT 2 — reasoning. Sees facts only, never the raw contract."""

    def __init__(self, model: str = DEFAULT_MODEL, app_name: str = "qoe") -> None:
        _ADKBase.__init__(self, "revenue_analyst", CLASSIFIER_INSTRUCTION,
                          _proposal_schema(), model, app_name)
        self._n = 0

    def propose(self, facts: ExtractedFacts, prior_acv: float, current_acv: float) -> Proposal:
        self._n += 1
        prompt = (
            "EXTRACTED FACTS:\n"
            f"  license_model: {facts.license_model}\n"
            f"  mentions_conversion: {facts.mentions_conversion}\n"
            f"  has_usage_component: {facts.has_usage_component}\n"
            f"  has_side_letter: {facts.has_side_letter}\n"
            f"  side_letter_summary: {facts.side_letter_summary or '(none)'}\n"
            f"  notable_terms: {', '.join(facts.notable_terms) or '(none)'}\n"
            f"  extraction_confidence: {facts.confidence}\n\n"
            "BILLING FIGURES:\n"
            f"  prior-period ARR-relevant value: ${prior_acv:,.0f}\n"
            f"  current-period ARR-relevant value: ${current_acv:,.0f}\n"
        )
        raw = self._call(prompt, f"classify-{self._n}")

        treatment = str(raw.get("rev_treatment", ""))
        bucket = str(raw.get("arr_bucket", ""))
        confidence = _coerce_confidence(raw.get("confidence"))
        flags = [str(f) for f in (raw.get("flags") or [])]

        # The check that matters. An out-of-vocabulary bucket matches no branch in
        # tools.arr_waterfall and is silently treated as 'flat' — the reconciliation assert
        # still passes, because a bridge can tie out perfectly and still be wrong. Force it
        # to the human gate instead of letting it reach the financials.
        if treatment not in TREATMENTS:
            flags.append(f"off_enum_rev_treatment:{treatment}")
            confidence = 0.0
        if bucket not in BUCKETS:
            flags.append(f"off_enum_arr_bucket:{bucket}")
            confidence = 0.0

        return Proposal(
            rev_treatment=treatment, arr_bucket=bucket,
            confidence=confidence, rationale=str(raw.get("rationale", "")),
            flags=flags,
        )


def get_agents() -> tuple[Extractor, Classifier]:
    """Factory: real ADK agents when QOE_USE_ADK=1, offline stubs otherwise."""
    if os.getenv("QOE_USE_ADK") == "1":
        model = os.getenv("QOE_MODEL", DEFAULT_MODEL)
        return ADKExtractor(model=model), ADKClassifier(model=model)
    from .extract import RuleBasedExtractor
    from .llm import RuleBasedClassifier
    return RuleBasedExtractor(), RuleBasedClassifier()
