"""
Phase 19 report core: the structured report document, reproducible calculations, resolved citations and the
validation engine. Report builders (builders.py) only add typed blocks to a ReportDoc; renderers (render.py) only
format a validated document. Nothing here writes narrative from model memory.

Every block carries an information class so a reader can tell a company's figure from a FoodIQ calculation, a
management statement, an analyst interpretation, an unverified value or a missing one.
"""
import ast
import hashlib
import json
import operator
import re
import sqlite3
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from backend.app.analytics.repository import _get_sqlite_path
from backend.app.registry.sources import excerpt_on_page

CALC_VERSION = "FIQ-CALC-2026.12.01"
TEMPLATE_VERSION = "FIQ-RPT-TPL-2026.12.01"
CLASSES = {
    "REPORTED": "Reported by the company",
    "DERIVED": "Calculated by FoodIQ from reported values",
    "MANAGEMENT_EXPLANATION": "Management's explanation (quoted or paraphrased, with page)",
    "ANALYST_INTERPRETATION": "Analyst interpretation (FoodIQ reviewer, not a company statement)",
    "UNVERIFIED": "Unverified value, excluded from calculations",
    "UNAVAILABLE": "Not available (not disclosed, not ingested or not computable)",
    "COMPARABILITY_LIMITATION": "Comparability restriction from the rule set",
    "DEFINITION": "Metric definition (company glossary or FoodIQ formula)",
    "DATABASE_COUNT": "Count computed from the FoodIQ database at generation time",
}
FORECAST_PATTERNS = re.compile(r"\b(forecast|projection|projected|we (?:project|predict)|predict(?:ed|ion)?|will (?:reach|achieve|grow|be)|"
                               r"expected to (?:reach|grow|achieve)|quarters? to parity|break-?even (?:by|in) (?:Q|FY)|monte carlo|scenario)\b", re.I)
CAUSAL_PATTERNS = re.compile(r"\b(because|due to|driven by|led by|caused by|as a result of|resulting from|attributable to)\b", re.I)
NUMBER = re.compile(r"(?<![A-Za-z])[-+]?\d[\d,]*(?:\.\d+)?")

_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv, ast.USub: operator.neg}


def safe_eval(expr: str, env: Dict[str, float]) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.UnaryOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.operand))
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id == "abs" and len(n.args) == 1:
            return abs(ev(n.args[0]))
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name) and n.id in env:
            return env[n.id]
        raise ValueError(f"unsupported element in formula: {ast.dump(n)[:60]}")
    return ev(ast.parse(expr, mode="eval"))


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    c = sqlite3.connect(_get_sqlite_path(db_path))
    c.row_factory = sqlite3.Row
    return c


class ReportDoc:
    def __init__(self, report_type: str, title: str, params: Dict[str, Any]):
        self.report_type, self.title, self.params = report_type, title, params
        self.sections: List[Dict[str, Any]] = []
        self.calcs: Dict[str, Dict[str, Any]] = {}
        self.citations: Dict[str, Dict[str, Any]] = {}
        self.observation_ids: set = set()
        self.methodology: List[str] = []
        self.limitations: List[str] = []

    # -------------------------------------------------------------- building
    def section(self, title: str, intro: Optional[str] = None) -> Dict[str, Any]:
        s = {"title": title, "intro": intro, "blocks": []}
        self.sections.append(s)
        return s

    def cite(self, page_id: Optional[str], observation_id: Optional[str] = None, excerpt: Optional[str] = None) -> Optional[str]:
        if not page_id:
            return None
        key = f"{page_id}|{excerpt or ''}"
        if key not in self.citations:
            self.citations[key] = {"ref": f"[{len(self.citations) + 1}]", "page_id": page_id, "observation_ids": [], "excerpt": excerpt}
        if observation_id and observation_id not in self.citations[key]["observation_ids"]:
            self.citations[key]["observation_ids"].append(observation_id)
            self.observation_ids.add(observation_id)
        return self.citations[key]["ref"]

    def calc(self, label: str, formula: str, inputs: Dict[str, Dict[str, Any]], unit: str, decimals: int = 2,
             steps: Optional[List[str]] = None, meta: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """inputs: name -> {value, contract_id, period, unit, observation_id, source_page_id, denominator?}. Returns the cell."""
        env = {k: v["value"] for k, v in inputs.items()}
        if any(v is None for v in env.values()):
            return cell(None, "UNAVAILABLE", unit=unit, note="input not available: " + ", ".join(k for k, v in env.items() if v is None))
        try:
            out = round(safe_eval(formula, env), decimals)
        except ZeroDivisionError:
            return cell(None, "UNAVAILABLE", unit=unit, note="division by zero")
        cid = f"CALC-{len(self.calcs) + 1:03d}"
        for v in inputs.values():
            if v.get("observation_id"):
                self.observation_ids.add(v["observation_id"])
            self.cite(v.get("source_page_id"), v.get("observation_id"))
        self.calcs[cid] = {"calc_id": cid, "label": label, "formula": formula, "inputs": inputs, "output": out, "unit": unit,
                           "rounding": f"round half to even, {decimals} decimals", "steps": steps or [], "calc_version": CALC_VERSION,
                           **(meta or {})}
        return cell(out, "DERIVED", unit=unit, calc=cid)

    def reported(self, point: Dict[str, Any], unit: str) -> Dict[str, Any]:
        """A cell from a registry series point (historical_series)."""
        if point is None:
            return cell(None, "UNAVAILABLE", unit=unit, note="no observation")
        ec = point.get("evidence_class")
        if point.get("value") is None:
            if ec == "UNVERIFIED":
                return cell(None, "UNVERIFIED", unit=unit, note="unverified estimate excluded", cite=self.cite(point.get("source_page_id")))
            return cell(None, "UNAVAILABLE", unit=unit, note="not disclosed")
        if ec == "DERIVED":
            return cell(point["value"], "DERIVED", unit=unit, note="registry formula")
        ref = self.cite(point.get("source_page_id"), point.get("observation_id"))
        return cell(point["value"], "REPORTED", unit=unit, cite=ref, observation_id=point.get("observation_id"),
                    corrected=(ec == "CORRECTED_AND_VERIFIED"))

    # -------------------------------------------------------------- output
    def to_dict(self) -> Dict[str, Any]:
        return {"report_type": self.report_type, "title": self.title, "params": self.params, "sections": self.sections,
                "calculations": list(self.calcs.values()), "citations": list(self.citations.values()),
                "observation_ids": sorted(self.observation_ids), "methodology": self.methodology, "limitations": self.limitations,
                "information_classes": CLASSES, "calc_version": CALC_VERSION, "template_version": TEMPLATE_VERSION}


def cell(v, cls: str, unit: Optional[str] = None, cite: Optional[str] = None, calc: Optional[str] = None, note: Optional[str] = None, **kw):
    return {"v": v, "cls": cls, "unit": unit, "cite": cite, "calc": calc, "note": note, **kw}


def stmt(text: str, cls: str, cites: Optional[List[str]] = None, calcs: Optional[List[str]] = None, quoted: bool = False):
    return {"kind": "statement", "text": text, "cls": cls, "cites": [c for c in (cites or []) if c], "calcs": calcs or [], "quoted": quoted}


def table(title: str, columns: List[str], rows: List[List[Any]], note: Optional[str] = None):
    return {"kind": "table", "title": title, "columns": columns, "rows": rows, "note": note}


# ====================================================================== citations
def resolve_citations(doc: Dict[str, Any], db_path: Optional[str] = None) -> None:
    with _conn(db_path) as c:
        for ct in doc["citations"]:
            r = c.execute("SELECT p.page_id, p.document_id, p.pdf_page_number, d.company_id, d.fiscal_year, d.fiscal_quarter, d.original_file_name, "
                          "d.total_pages FROM source_pages p JOIN source_documents d ON d.document_id=p.document_id WHERE p.page_id=?",
                          (ct["page_id"],)).fetchone()
            if r:
                ct.update(document_id=r["document_id"], company=r["company_id"], period=f"{r['fiscal_quarter']}{r['fiscal_year']}",
                          physical_page=r["pdf_page_number"], file_name=r["original_file_name"], resolved=1 <= r["pdf_page_number"] <= r["total_pages"],
                          pdf_url=f"/api/v1/evidence/documents/{r['document_id']}/pdf#page={r['pdf_page_number']}")
            else:
                ct.update(resolved=False)
            if ct.get("excerpt"):
                ct["excerpt_located"] = excerpt_on_page(ct["excerpt"], ct["page_id"]) is True


def fingerprint(observation_ids: List[str], db_path: Optional[str] = None) -> str:
    """Hash of every observation the report uses (value, page, type, status) plus the rule-set and calc versions."""
    from backend.app.registry.services import RULE_SET_VERSION
    h = hashlib.sha256()
    with _conn(db_path) as c:
        for oid in sorted(observation_ids):
            r = c.execute("SELECT observation_id, value, source_page_id, observation_type, validation_status FROM metric_observations "
                          "WHERE observation_id=?", (oid,)).fetchone()
            h.update(json.dumps(list(r) if r else [oid, "MISSING"]).encode())
        h.update(f"{RULE_SET_VERSION}|{CALC_VERSION}|{TEMPLATE_VERSION}".encode())
    return h.hexdigest()


# ====================================================================== validation
def _cells(doc):
    for s in doc["sections"]:
        for b in s["blocks"]:
            if b["kind"] == "table":
                for row in b["rows"]:
                    for x in row:
                        if isinstance(x, dict) and "cls" in x:
                            yield s, b, x


def _statements(doc):
    for s in doc["sections"]:
        if s.get("intro"):
            yield s, {"kind": "statement", "text": s["intro"], "cls": "STRUCTURE", "cites": [], "calcs": [], "quoted": False}
        for b in s["blocks"]:
            if b["kind"] == "statement":
                yield s, b


def validate(doc: Dict[str, Any], db_path: Optional[str] = None) -> Dict[str, Any]:
    checks: List[Dict[str, Any]] = []

    def add(rule, ok, severity, detail, items=None):
        checks.append({"rule": rule, "passed": bool(ok), "severity": severity, "detail": detail, "items": (items or [])[:20]})

    refs = {c["ref"]: c for c in doc["citations"]}
    calcs = {c["calc_id"]: c for c in doc["calculations"]}
    with _conn(db_path) as c:
        # 1. metric contracts exist
        cited_contracts = {i.get("contract_id") for k in calcs.values() for i in k["inputs"].values() if i.get("contract_id")}
        cited_contracts |= {x.get("contract_id") for _, _, x in _cells(doc) if x.get("contract_id")}
        missing = [cid for cid in cited_contracts if not c.execute("SELECT 1 FROM metric_contracts WHERE contract_id=?", (cid,)).fetchone()]
        add("Every referenced metric exists", not missing, "CRITICAL", f"{len(cited_contracts)} contracts referenced", missing)

        # 2. observations exist and match the database (consistency)
        bad = []
        for _, _, x in _cells(doc):
            if x.get("observation_id"):
                r = c.execute("SELECT value, observation_type FROM metric_observations WHERE observation_id=?", (x["observation_id"],)).fetchone()
                if not r or r["value"] is None or abs(r["value"] - x["v"]) > 1e-9 or r["observation_type"] == "MANAGEMENT_ESTIMATE":
                    bad.append(x["observation_id"])
        for k in calcs.values():
            for i in k["inputs"].values():
                if i.get("observation_id"):
                    r = c.execute("SELECT value FROM metric_observations WHERE observation_id=?", (i["observation_id"],)).fetchone()
                    if not r or r["value"] is None or abs(r["value"] - i["value"]) > 1e-9:
                        bad.append(i["observation_id"])
        add("Every observation exists and matches the database", not bad, "CRITICAL", f"{len(doc['observation_ids'])} observations used", bad)

    # 3. calculations reproducible
    irreproducible = []
    for k in calcs.values():
        try:
            again = round(safe_eval(k["formula"], {n: i["value"] for n, i in k["inputs"].items()}), int(re.search(r"(\d+) decimals", k["rounding"]).group(1)))
            if abs(again - k["output"]) > 1e-9:
                irreproducible.append(k["calc_id"])
        except Exception:
            irreproducible.append(k["calc_id"])
    add("Every calculation is reproducible from its stored inputs", not irreproducible, "CRITICAL", f"{len(calcs)} calculations re-run", irreproducible)

    # 4. citations resolve to real physical pages; quoted excerpts located
    unresolved = [c["page_id"] for c in doc["citations"] if not c.get("resolved")]
    add("Every citation resolves to a physical PDF page", not unresolved, "CRITICAL", f"{len(doc['citations'])} citations", unresolved)
    not_located = [c["page_id"] for c in doc["citations"] if c.get("excerpt") and not c.get("excerpt_located")]
    add("Every quoted excerpt is located on its page", not not_located, "CRITICAL", "quoted management statements checked", not_located)
    dangling = [r for _, b in _statements(doc) for r in b["cites"] if r not in refs] + [x["cite"] for _, _, x in _cells(doc) if x.get("cite") and x["cite"] not in refs]
    dangling += [x["calc"] for _, _, x in _cells(doc) if x.get("calc") and x["calc"] not in calcs]
    add("No dangling citation or calculation reference", not dangling, "CRITICAL", "", dangling)

    # 5. comparisons carry an approved verdict; no gap shown unless permitted
    comp_bad = []
    for s in doc["sections"]:
        for b in s["blocks"]:
            if b["kind"] == "comparison":
                if b.get("verdict") not in ("COMPARABLE", "COMPARABLE_AFTER_ADJUSTMENT", "DIRECTIONAL_ONLY", "BLOCKED"):
                    comp_bad.append(b.get("label"))
                if b.get("verdict") in ("DIRECTIONAL_ONLY", "BLOCKED") and b.get("gap") is not None:
                    comp_bad.append(b.get("label"))
    add("Every comparison has an approved verdict and no prohibited gap", not comp_bad, "CRITICAL", "", comp_bad)

    # 6. structural breaks respected
    crossed = [k["calc_id"] for k in calcs.values() if k.get("crosses_high_break")]
    add("No change is calculated across a high-materiality structural break", not crossed, "CRITICAL", "", crossed)

    # 7. missing values stay missing
    zeroed = [x for _, _, x in _cells(doc) if x["cls"] in ("UNAVAILABLE", "UNVERIFIED") and x["v"] is not None]
    add("Missing and unverified values are not shown as numbers", not zeroed, "CRITICAL", "", [str(z) for z in zeroed])

    # 8. no unsupported numerical statement
    unsupported = []
    for _, x in [(None, x) for _, _, x in _cells(doc)]:
        if x["cls"] == "REPORTED" and not x.get("cite"):
            unsupported.append(f"reported value {x['v']} without citation")
        if x["cls"] == "DERIVED" and not x.get("calc") and x.get("note") not in ("registry formula", "database count"):
            unsupported.append(f"derived value {x['v']} without calculation record")
    for _, b in _statements(doc):
        if b["cls"] in ("REPORTED", "DERIVED", "MANAGEMENT_EXPLANATION") and NUMBER.search(b["text"]) and not (b["cites"] or b["calcs"]):
            unsupported.append(b["text"][:120])
    add("No unsupported numerical statement", not unsupported, "CRITICAL", "", unsupported)

    # 9. no unsupported causal claim
    causal = [b["text"][:120] for _, b in _statements(doc) if CAUSAL_PATTERNS.search(b["text"])
              and not (b["cls"] in ("MANAGEMENT_EXPLANATION", "ANALYST_INTERPRETATION") and (b["cites"] or b["cls"] == "ANALYST_INTERPRETATION"))
              and b["cls"] not in ("STRUCTURE", "COMPARABILITY_LIMITATION")]
    add("Causal statements are attributed (management, with page) or labelled as interpretation", not causal, "CRITICAL", "", causal)

    # 10. no forecasting language outside quoted management statements
    fc = [b["text"][:120] for _, b in _statements(doc) if not b.get("quoted") and FORECAST_PATTERNS.search(b["text"])]
    fc += [s["title"] for s in doc["sections"] if FORECAST_PATTERNS.search(s["title"])]
    add("No forecasting language or projections", not fc, "CRITICAL", "", fc)

    critical_failed = [x["rule"] for x in checks if not x["passed"] and x["severity"] == "CRITICAL"]
    return {"status": "VERIFIED" if not critical_failed else "FAILED_VALIDATION", "critical_failures": critical_failed,
            "checks": checks, "validated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
