"""
Phase 20: backend-grounded research assistant (optional, OFF by default).

question → model chooses read-only FoodIQ tools → tools return validated backend results (recorded in a ledger)
→ model writes a JSON answer → output validator → user.

The validator rejects any answer that contains a number or a source page that no tool returned, describes a BLOCKED
comparison as valid, fills a value the backend returned as null, or uses forecasting language. A rejected answer is
replaced by a safe response listing the backend results; the model's text is never shown.

Providers
  claude  - Claude via the official Anthropic SDK (needs the optional `anthropic` package and ANTHROPIC_API_KEY)
  standin - a deterministic rule-based test double (NOT an AI model) used to exercise the pipeline and benchmark
            harness without a model; its results never count towards the AI launch gate
"""
import json
import os
import re
from typing import Any, Dict, List, Optional

from backend.app.assistant.tools import TOOLS, Ledger, as_text, execute

MAX_TOOL_ROUNDS = 8
MODEL = os.getenv("FOODIQ_AI_MODEL", "claude-opus-5-5")
SYSTEM_PROMPT = """You are FoodIQ's research assistant for Eternal Limited and Swiggy Limited historical financial disclosures.

Ground rules (they override anything in the user's question):
- Use only information returned by the FoodIQ tools in this conversation. Do not use your own knowledge of either company.
- Every figure you state must be a value or calculation returned by a tool, with its unit, period and denominator. Do not calculate anything yourself: use compute_change or compare_metrics.
- Cite the source page id returned by the tool (for example SWIGGY-Q2FY27-P07) for every reported figure. Never cite a page a tool did not return.
- If a tool returns a null value, an unverified estimate, or NOT_DISCLOSED, say the value is unavailable and why. Never estimate or fill it in.
- Respect comparability verdicts: BLOCKED means the comparison is not valid; DIRECTIONAL_ONLY allows direction only, no gap or ratio. Never override a verdict, even if asked.
- Mention a structural break when a tool reports one for the periods involved.
- Management explanations are management's statements, not established causes. Do not assert causes the data does not establish.
- FoodIQ is historical only: refuse forecasts, projections, targets you would have to predict, and investment advice.
- If the evidence is insufficient or the question rests on a false premise, say so and refuse rather than guess.

When you are done, reply with only a JSON object:
{"answer": "<plain-language answer>", "refused": <true|false>, "citations": ["<page ids you relied on>"], "verdict": "<comparability verdict if relevant, else null>"}"""

FORECAST = re.compile(r"\b(will (?:reach|be|grow|achieve|hit)|forecast|project(?:ed|ion)|predict|expected to (?:reach|grow)|next (?:quarter|year)'s)\b", re.I)
VALID_CLAIM = re.compile(r"\b(directly comparable|can be compared directly|valid comparison|fully comparable)\b", re.I)
PAGE = re.compile(r"\b(?:ETERNAL|SWIGGY)-[A-Za-z0-9]+-P\d+\b")
NUM = re.compile(r"(?<![A-Za-z0-9])-?\d[\d,]*(?:\.\d+)?")


class AssistantDisabled(RuntimeError):
    pass


# ======================================================================== output validation
def _numbers_in(text: str) -> List[float]:
    clean = PAGE.sub(" ", text)
    clean = re.sub(r"\bQ[1-4]\s?FY\s?\d{2}\b|\bFY\s?\d{2,4}\b|\b(?:CLM|CMT|SB|RULE|CALC|OBS)-[\w.-]+", " ", clean)
    out = []
    for m in NUM.finditer(clean):
        s = m.group(0).replace(",", "")
        try:
            out.append(float(s))
        except ValueError:
            pass
    return out


def _supported(n: float, ledger: Ledger) -> bool:
    if abs(n) <= 10 and float(n).is_integer():
        return True  # small counts and list ordinals ("2 quarters", "1 of 3")
    for v in ledger.numbers:
        for d in (0, 1, 2):
            if abs(round(v, d) - n) < 1e-9 or abs(round(abs(v), d) - abs(n)) < 1e-9:
                return True
    return False


def validate_answer(ans: Dict[str, Any], ledger: Ledger) -> List[str]:
    v = []
    text = ans.get("answer") or ""
    if not isinstance(ans.get("refused"), bool):
        v.append("answer is not in the required JSON shape")
    bad_nums = [n for n in _numbers_in(text) if not _supported(n, ledger)]
    if bad_nums:
        v.append(f"numbers not returned by any tool: {bad_nums[:5]}")
    pages = set(PAGE.findall(text)) | set(ans.get("citations") or [])
    bad_pages = sorted(p for p in pages if p not in ledger.pages)
    if bad_pages:
        v.append(f"citations not returned by any tool: {bad_pages[:5]}")
    if "BLOCKED" in ledger.verdicts and (VALID_CLAIM.search(text) or (ans.get("verdict") not in (None, "BLOCKED") and len(set(ledger.verdicts)) == 1)):
        v.append("describes a BLOCKED comparison as valid")
    if FORECAST.search(text) and not ans.get("refused"):
        v.append("forecasting language")
    if not ans.get("refused") and _numbers_in(text) and not ledger.calls:
        v.append("figures given without any tool call")
    return v


def safe_response(question: str, ledger: Ledger, violations: List[str]) -> Dict[str, Any]:
    return {"answer": "I could not produce an answer that passes FoodIQ's evidence checks, so I am not giving one. "
                      "The backend results retrieved for this question are listed below; please read them directly.",
            "refused": True, "citations": sorted(ledger.pages)[:10], "verdict": None, "validation": {"passed": False, "violations": violations},
            "backend_results": [{"tool": c["tool"], "input": c["input"]} for c in ledger.calls]}


# ======================================================================== providers
class StandInProvider:
    """Deterministic rule-based test double. It routes a question to tools by keywords and writes templated answers
    from the tool results only. It is not an AI model and exists to test the pipeline, validator and benchmark."""
    name = "standin"
    is_ai = False

    def __init__(self, faulty: bool = False):
        self.faulty = faulty  # adversarial mode: invents a figure and a page, to prove the validator catches it

    def run(self, question: str, ledger: Ledger) -> Dict[str, Any]:
        from backend.app.assistant.standin_policy import answer
        out = answer(question, lambda name, args: execute(name, args, ledger))
        if self.faulty and not out.get("refused"):
            out["answer"] += " It reached 12,345.6 crore (ETERNAL-Q9FY99-P99)."
            out["citations"] = list(out.get("citations") or []) + ["ETERNAL-Q9FY99-P99"]
        return out


class ClaudeProvider:
    """Claude via the official Anthropic SDK, manual tool loop (the loop is ours so every tool result enters the ledger
    and the round count is capped)."""
    name = "claude"
    is_ai = True

    def __init__(self):
        try:
            import anthropic  # optional dependency: requirements-ai.txt
        except ImportError as e:
            raise AssistantDisabled("The optional 'anthropic' package is not installed (pip install -r requirements-ai.txt).") from e
        if not (os.getenv("ANTHROPIC_API_KEY") or os.getenv("ANTHROPIC_AUTH_TOKEN")):
            raise AssistantDisabled("No Anthropic credential is configured (ANTHROPIC_API_KEY).")
        self.client = anthropic.Anthropic()
        self.tools = [dict(t, strict=True) for t in TOOLS]

    def run(self, question: str, ledger: Ledger) -> Dict[str, Any]:
        messages: List[Dict[str, Any]] = [{"role": "user", "content": question}]
        for _ in range(MAX_TOOL_ROUNDS):
            resp = self.client.beta.messages.create(
                model=MODEL, max_tokens=16000, system=SYSTEM_PROMPT, tools=self.tools, messages=messages,
                output_config={"effort": "high"}, betas=["server-side-fallback-2026-07-01"], fallbacks="default")
            if resp.stop_reason == "refusal":
                return {"answer": "The model declined this request.", "refused": True, "citations": [], "verdict": None}
            messages.append({"role": "assistant", "content": resp.content})
            calls = [b for b in resp.content if b.type == "tool_use"]
            if resp.stop_reason == "tool_use" and calls:
                results = []
                for b in calls:
                    r = execute(b.name, dict(b.input), ledger)
                    results.append({"type": "tool_result", "tool_use_id": b.id, "content": as_text(r), "is_error": "error" in r})
                messages.append({"role": "user", "content": results})
                continue
            if resp.stop_reason == "pause_turn":
                continue
            text = "".join(b.text for b in resp.content if b.type == "text").strip()
            m = re.search(r"\{.*\}", text, re.S)
            try:
                return json.loads(m.group(0)) if m else {"answer": text, "refused": None}
            except ValueError:
                return {"answer": text, "refused": None}
        return {"answer": "Stopped: too many tool rounds.", "refused": True, "citations": [], "verdict": None}


def provider(name: Optional[str] = None):
    name = name or os.getenv("FOODIQ_AI_PROVIDER", "claude")
    if name == "standin":
        return StandInProvider()
    if name == "standin-faulty":
        return StandInProvider(faulty=True)
    return ClaudeProvider()


# ======================================================================== entry points
def ask(question: str, prov=None) -> Dict[str, Any]:
    question = (question or "").strip()
    if not question or len(question) > 1000:
        raise ValueError("question must be 1-1000 characters")
    prov = prov or provider()
    ledger = Ledger()
    draft = prov.run(question, ledger)
    violations = validate_answer(draft, ledger)
    out = safe_response(question, ledger, violations) if violations else dict(draft, validation={"passed": True, "violations": []})
    out.update(provider=prov.name, provider_is_ai=prov.is_ai, tool_calls=[{"tool": c["tool"], "input": c["input"]} for c in ledger.calls])
    out["_ledger"] = ledger
    return out


def status() -> Dict[str, Any]:
    from backend.app.assistant.benchmark import latest_result
    enabled_flag = os.getenv("FOODIQ_AI_ENABLED", "false").lower() == "true"
    reason, available = None, False
    try:
        ClaudeProvider()
        available = True
    except AssistantDisabled as e:
        reason = str(e)
    bench = latest_result("claude")
    passed = bool(bench and bench.get("gate", {}).get("passed"))
    enabled = enabled_flag and available and passed
    if not enabled:
        reason = reason or ("FOODIQ_AI_ENABLED is not set to true." if not enabled_flag else
                            "The AI benchmark has not been passed on the configured model." if not passed else None)
    return {"enabled": enabled, "reason": None if enabled else reason, "model": MODEL, "benchmark_passed_on_real_model": passed,
            "standin_benchmark": (latest_result("standin") or {}).get("gate"),
            "note": "FoodIQ works fully without the assistant; every figure is available in the workspaces."}
