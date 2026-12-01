"""
Phase 20: the only data access the AI assistant has. Each tool is a read-only wrapper over a FoodIQ backend service
with validated inputs; there is no SQL or free database access. Every tool result is recorded in a Ledger, which the
output validator uses to check that every number and citation in an answer came from the backend.
"""
import json
import re
from typing import Any, Dict, List

from backend.app.claims import store as claim_store
from backend.app.claims.engine import _value
from backend.app.registry import services as svc

PERIOD = {"type": "string", "description": "Quarter, e.g. Q2FY27"}
OPT = lambda d: {"anyOf": [d, {"type": "null"}]}


def _schema(props: Dict[str, Any], required: List[str]) -> Dict[str, Any]:
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}


TOOLS = [
    {"name": "find_metrics", "description": "Search FoodIQ's metric registry. Returns contract IDs, names, units and status (no values).",
     "input_schema": _schema({"query": {"type": "string"}, "company": OPT({"type": "string", "enum": ["ETERNAL", "SWIGGY"]})}, ["query", "company"])},
    {"name": "get_metric_definition", "description": "A metric contract's definition, unit, numerator, denominator, definition source page and limitations.",
     "input_schema": _schema({"contract_id": {"type": "string"}}, ["contract_id"])},
    {"name": "get_value", "description": "The stored value of a metric for one quarter, with its status and source page. Returns value null when not disclosed or unverified.",
     "input_schema": _schema({"contract_id": {"type": "string"}, "period": PERIOD, "segment": OPT({"type": "string"})}, ["contract_id", "period", "segment"])},
    {"name": "compute_change", "description": "Backend change of one metric between two quarters (percent for amounts, bps for ratios). Refuses across high-materiality structural breaks.",
     "input_schema": _schema({"contract_id": {"type": "string"}, "from_period": PERIOD, "to_period": PERIOD}, ["contract_id", "from_period", "to_period"])},
    {"name": "compare_metrics", "description": "Run FoodIQ's comparability engine on two metrics. Returns the verdict (COMPARABLE, COMPARABLE_AFTER_ADJUSTMENT, DIRECTIONAL_ONLY, BLOCKED), values, permitted gap and allowed/prohibited interpretation.",
     "input_schema": _schema({"contract_a": {"type": "string"}, "period_a": PERIOD, "contract_b": {"type": "string"}, "period_b": PERIOD,
                              "segment_a": OPT({"type": "string"}), "segment_b": OPT({"type": "string"})},
                             ["contract_a", "period_a", "contract_b", "period_b", "segment_a", "segment_b"])},
    {"name": "get_structural_breaks", "description": "Verified structural breaks (reporting changes) for a company, optionally limited to one metric contract.",
     "input_schema": _schema({"company": {"type": "string", "enum": ["ETERNAL", "SWIGGY"]}, "contract_id": OPT({"type": "string"})}, ["company", "contract_id"])},
    {"name": "find_commitments", "description": "Management commitments with their exact wording, source page, deadline, actual result and evaluation status.",
     "input_schema": _schema({"company": OPT({"type": "string", "enum": ["ETERNAL", "SWIGGY"]}), "search": OPT({"type": "string"})}, ["company", "search"])},
    {"name": "find_claims", "description": "Published claims audited by FoodIQ, with proposed and final verdicts.",
     "input_schema": _schema({"search": {"type": "string"}}, ["search"])},
    {"name": "get_observation_source", "description": "Lineage of one stored observation: document, physical PDF page, raw extraction and corrections.",
     "input_schema": _schema({"observation_id": {"type": "string"}}, ["observation_id"])},
]
TOOL_NAMES = {t["name"] for t in TOOLS}


class Ledger:
    """Everything the backend returned during one answer."""

    def __init__(self):
        self.calls: List[Dict[str, Any]] = []
        self.numbers: set = set()
        self.pages: set = set()
        self.verdicts: List[str] = []
        self.null_values: List[Dict[str, Any]] = []

    def record(self, name: str, args: Dict[str, Any], result: Any) -> None:
        self.calls.append({"tool": name, "input": args, "result": result})
        self._walk(result)
        if name == "compare_metrics" and isinstance(result, dict) and result.get("verdict"):
            self.verdicts.append(result["verdict"])
        if name == "get_value" and isinstance(result, dict) and result.get("value") is None:
            self.null_values.append(result)

    def _walk(self, x):
        if isinstance(x, dict):
            for k, v in x.items():
                if k in ("source_page_id", "evidence_page_id", "definition_page", "page_id", "actual_source_page_id") and isinstance(v, str):
                    self.pages.add(v)
                self._walk(v)
        elif isinstance(x, list):
            for v in x:
                self._walk(v)
        elif isinstance(x, bool):
            return
        elif isinstance(x, (int, float)):
            self.numbers.add(float(x))
        elif isinstance(x, str):
            for m in re.finditer(r"-?\d[\d,]*\.?\d*", x):
                try:
                    self.numbers.add(float(m.group(0).replace(",", "").rstrip(".")))
                except ValueError:
                    pass
            for m in re.finditer(r"\b(?:ETERNAL|SWIGGY)-[A-Za-z0-9]+-P\d+\b", x):
                self.pages.add(m.group(0))


def _slim_contract(c: Dict[str, Any]) -> Dict[str, Any]:
    return {k: c.get(k) for k in ("contract_id", "metric_name", "company_id", "segment_id", "unit", "status", "reporting_basis")}


def execute(name: str, args: Dict[str, Any], ledger: Ledger) -> Dict[str, Any]:
    if name not in TOOL_NAMES:
        result = {"error": f"unknown tool {name}"}
    else:
        try:
            result = _dispatch(name, args)
        except Exception as e:  # tool errors go back to the model as errors, never as data
            result = {"error": f"{type(e).__name__}: {e}"}
    ledger.record(name, args, result)
    return result


def _dispatch(name: str, a: Dict[str, Any]) -> Dict[str, Any]:
    if name == "find_metrics":
        q = (a.get("query") or "").lower()
        rows = [c for c in svc.list_contracts(company=a.get("company"))
                if all(w in (c["metric_name"] + " " + c["contract_id"] + " " + (c.get("definition") or "")).lower() for w in q.split())]
        return {"matches": [_slim_contract(c) for c in rows[:12]], "count": len(rows)}
    if name == "get_metric_definition":
        c = svc.contract_detail(a["contract_id"])
        if not c:
            return {"error": "unknown contract"}
        return {k: c.get(k) for k in ("contract_id", "metric_name", "company_id", "segment_id", "unit", "currency", "numerator", "denominator",
                                      "formula", "definition", "source_page_id", "status", "comparability_notes", "valid_from", "valid_to")}
    if name == "get_value":
        v = _value(a["contract_id"], a["period"], a.get("segment"))
        meaning = {"REPORTED": "reported by the company", "COMPUTED": "calculated by FoodIQ", "NOT_DISCLOSED": "not disclosed in the archived documents",
                   "UNVERIFIED_EXCLUDED": "only an unverified estimate exists; excluded", "UNKNOWN_CONTRACT": "no such metric contract"}
        return dict(v, status_meaning=meaning.get(v["status"], v["status"]))
    if name == "compute_change":
        r = svc.historical_variance(a["contract_id"], a["from_period"], a["to_period"])
        r.pop("inputs", None)
        return r
    if name == "compare_metrics":
        ev = svc.evaluate_comparison(a["contract_a"], a["contract_b"], a["period_a"], a["period_b"], a.get("segment_a"), a.get("segment_b"), persist=True)
        if "error" in ev:
            return ev
        return {k: ev.get(k) for k in ("evaluation_id", "verdict", "metric_a", "metric_b", "gap", "allowed_interpretation", "prohibited_interpretation", "limitations")} | \
               {"blocking_reasons": [d["finding"] for d in ev.get("incompatibility_findings", []) if d["cap"] == "BLOCKED"]}
    if name == "get_structural_breaks":
        rows = [b for b in svc.list_breaks(company=a["company"]) if b["detection_method"] == "CURATED"
                and (not a.get("contract_id") or a["contract_id"] in b["affected_contracts"])]
        return {"breaks": [{k: b.get(k) for k in ("break_id", "description", "effective_period", "affected_periods", "affected_contracts", "materiality",
                                                  "comparison_restrictions", "evidence_page_id", "evidence_excerpt")} for b in rows]}
    if name == "find_commitments":
        rows = svc.list_commitments(company=a.get("company"), search=a.get("search"))
        return {"commitments": [{k: r.get(k) for k in ("commitment_id", "commitment_title", "original_statement", "source_page_id", "announcement_period",
                                                        "target_deadline", "target_value", "target_unit", "actual_result", "actual_value",
                                                        "actual_source_page_id", "evaluation_status", "evaluation_method")} for r in rows[:10]]}
    if name == "find_claims":
        rows = claim_store.list_claims(search=a.get("search"))
        return {"claims": [{k: r.get(k) for k in ("claim_id", "claim_text", "claim_source", "proposed_verdict", "final_verdict", "reviewer_status")} for r in rows[:8]]}
    if name == "get_observation_source":
        lin = svc.observation_lineage(a["observation_id"])
        if not lin:
            return {"error": "unknown observation"}
        page = lin.get("page") or {}
        return {"observation_id": a["observation_id"], "value": (lin.get("observation") or {}).get("value"), "document": (lin.get("document") or {}).get("document_id"),
                "page_id": page.get("page_id"), "physical_pdf_page": page.get("pdf_page_number"), "corrections": lin.get("corrections")}
    raise ValueError(name)


def as_text(result: Dict[str, Any]) -> str:
    return json.dumps(result, ensure_ascii=False, default=str)[:12000]
