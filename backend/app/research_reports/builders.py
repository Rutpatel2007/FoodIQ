"""
Phase 19 report builders (A-G). Each builder reads validated data through the registry services, adds typed blocks
to a ReportDoc and records every calculation. Deterministic templates only; no generated narrative.
"""
import json
from typing import Any, Dict, List, Optional

from backend.app.registry import services as svc
from backend.app.registry.seed import QUARTERS, q_key
from backend.app.research_reports.core import ReportDoc, cell, stmt, table, _conn

SEGMENT_TYPES = {"FOOD": ("ETERNAL_FOOD", "SWIGGY_FOOD"), "QUICK_COMMERCE": ("ETERNAL_QUICK_COMMERCE", "SWIGGY_QUICK_COMMERCE"),
                 "OUT_OF_HOME": ("ETERNAL_GOING_OUT", "SWIGGY_OUT_OF_HOME"), "B2B_SUPPLY": ("ETERNAL_HYPERPURE", "SWIGGY_SUPPLY_CHAIN"),
                 "B2C": ("ETERNAL_B2C", "SWIGGY_PLATFORM"), "CONSOLIDATED": ("ETERNAL_CONSOLIDATED", "SWIGGY_CONSOLIDATED")}
SEGMENT_LABEL = {"ETERNAL_FOOD": "Food delivery (Zomato)", "ETERNAL_QUICK_COMMERCE": "Quick commerce (Blinkit)", "ETERNAL_GOING_OUT": "Going-out (District)",
                 "ETERNAL_HYPERPURE": "B2B supplies (Hyperpure)", "ETERNAL_B2C": "B2C total", "ETERNAL_CONSOLIDATED": "Consolidated",
                 "SWIGGY_FOOD": "Food delivery", "SWIGGY_QUICK_COMMERCE": "Quick commerce (Instamart)", "SWIGGY_OUT_OF_HOME": "Out-of-home consumption",
                 "SWIGGY_SUPPLY_CHAIN": "Supply chain & distribution", "SWIGGY_PLATFORM": "Platform / B2C", "SWIGGY_CONSOLIDATED": "Consolidated",
                 "SWIGGY_PLATFORM_INNOVATIONS": "Platform innovations"}


class ReportInputError(ValueError):
    pass


def _q_shift(q: str, n: int) -> Optional[str]:
    i = QUARTERS.index(q) if q in QUARTERS else None
    return QUARTERS[i + n] if i is not None and 0 <= i + n < len(QUARTERS) else None


def _check_quarter(q: str) -> str:
    if q not in QUARTERS:
        raise ReportInputError(f"period must be one of {QUARTERS[0]} … {QUARTERS[-1]}")
    return q


def _contracts(company: str, segment: Optional[str] = None, basis: Optional[str] = "REPORTED") -> List[Dict[str, Any]]:
    rows = svc.list_contracts(company=company, segment=segment)
    return [r for r in rows if (basis is None or r["reporting_basis"] == basis)]


_SERIES: Dict[Any, Dict[str, Any]] = {}  # per-build cache, cleared by service.generate before every report


def _series(contract_id: str, segment: Optional[str] = None) -> Dict[str, Any]:
    key = (contract_id, segment)
    if key not in _SERIES:
        _SERIES[key] = svc.historical_series(contract_id, segment)
    return _SERIES[key]


def clear_cache() -> None:
    _SERIES.clear()


def _points(contract_id: str, segment: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    return {p["quarter"]: p for p in _series(contract_id, segment).get("points", [])}


def _variance_status(contract_id: str, a: str, b: str, segment: Optional[str] = None) -> Dict[str, Any]:
    """Same break rule as registry historical_variance, computed from the cached series."""
    crossing = [m for m in _series(contract_id, segment).get("break_markers", []) if q_key(a) < q_key(m["effective_period"]) <= q_key(b)]
    blocked = any(m["materiality"] == "HIGH" for m in crossing)
    return {"status": "BLOCKED_BY_STRUCTURAL_BREAK" if blocked else ("DIRECTIONAL_ONLY" if crossing else "COMPUTED"), "breaks_crossed": crossing}


def _inp(p: Dict[str, Any], contract: Dict[str, Any], q: str) -> Dict[str, Any]:
    return {"value": p.get("value") if p else None, "contract_id": contract["contract_id"], "period": q, "unit": contract["unit"],
            "observation_id": (p or {}).get("observation_id"), "source_page_id": (p or {}).get("source_page_id"),
            "denominator": contract.get("denominator")}


def change_cell(doc: ReportDoc, contract: Dict[str, Any], pts: Dict[str, Any], a: str, b: str, segment: Optional[str] = None) -> Dict[str, Any]:
    """Percent change for levels, bps for ratios. Refuses across a HIGH-materiality break; flags MEDIUM ones."""
    if not a or not b:
        return cell(None, "UNAVAILABLE", note="period outside the database")
    is_ratio = "%" in contract["unit"]
    var = _variance_status(contract["contract_id"], a, b, segment)
    if var.get("status") == "BLOCKED_BY_STRUCTURAL_BREAK":
        ids = ", ".join(m["break_id"] for m in var.get("breaks_crossed", []))
        return cell(None, "COMPARABILITY_LIMITATION", note=f"not calculated: crosses {ids}")
    pa, pb = pts.get(a), pts.get(b)
    if contract["reporting_basis"] == "DERIVED":
        ia = {"value": (pa or {}).get("value"), "contract_id": contract["contract_id"], "period": a, "unit": contract["unit"]}
        ib = {"value": (pb or {}).get("value"), "contract_id": contract["contract_id"], "period": b, "unit": contract["unit"]}
    else:
        ia, ib = _inp(pa, contract, a), _inp(pb, contract, b)
    if is_ratio:
        c = doc.calc(f"{contract['metric_name']} change {a}→{b}", "(b - a) * 100", {"a": ia, "b": ib}, "bps", 0,
                     steps=["difference of two ratios in percentage points", "x 100 = basis points"])
    else:
        if ia["value"] is not None and ib["value"] is not None and (ia["value"] == 0 or (ia["value"] < 0) != (ib["value"] < 0) or ia["value"] < 0):
            return cell(None, "UNAVAILABLE", note="percent change not meaningful (zero or negative base)")
        c = doc.calc(f"{contract['metric_name']} change {a}→{b}", "(b - a) / abs(a) * 100", {"a": ia, "b": ib}, "%", 1,
                     steps=["(later - earlier) / |earlier| x 100"])
    if c["cls"] == "DERIVED" and var.get("status") == "DIRECTIONAL_ONLY":
        c["note"] = "spans " + ", ".join(m["break_id"] for m in var.get("breaks_crossed", [])) + " (read with care)"
    return c


def _breaks_for_period(company: str, q: str, contracts: Optional[set] = None) -> List[Dict[str, Any]]:
    out = []
    for b in svc.list_breaks(company=company):
        if b["detection_method"] != "CURATED":
            continue
        if q in (b.get("affected_periods") or []) or b["effective_period"] == q:
            if contracts is None or set(b["affected_contracts"]) & contracts:
                out.append(b)
    return out


def _management_explanations(doc: ReportDoc, company: str, q: str, segment: Optional[str] = None) -> List[Dict[str, Any]]:
    blocks = []
    with _conn() as c:
        rows = c.execute("SELECT * FROM management_commentary WHERE company_id=? AND quarter=? " + ("AND segment_id=? " if segment else "") +
                         "ORDER BY commentary_id", (company, q) + ((segment,) if segment else ())).fetchall()
        claims = c.execute("SELECT claim_id, evaluation_json FROM published_claims WHERE company=? AND reporting_period=? AND claim_type='CAUSAL'"
                           + (" AND segment=?" if segment else ""), (company, q) + ((segment,) if segment else ())).fetchall()             if c.execute("SELECT 1 FROM sqlite_master WHERE name='published_claims'").fetchone() else []
    for r in rows:
        ref = doc.cite(r["source_page_id"])
        blocks.append(stmt(f"{r['quotation']} (FoodIQ research-pack paraphrase of management's statement; topic: {r['topic'].replace('_', ' ')})",
                           "MANAGEMENT_EXPLANATION", [ref]))
    for cid, ej in claims:
        for chk in json.loads(ej or "{}").get("checks", []):
            src = chk.get("explanation_source")
            if chk.get("type") == "causal" and src and chk.get("management_stated"):
                ref = doc.cite(src["page_id"], excerpt=src["excerpt"])
                blocks.append(stmt(f"“{src['excerpt']}” (management's stated cause; claim {cid}; {('driver data disclosed' if chk.get('driver_data_disclosed') else 'driver data not disclosed, so not independently testable')})",
                                   "MANAGEMENT_EXPLANATION", [ref], quoted=True))
    return blocks


# ================================================================== A. Company financial performance
def company_performance(company: str, period: str, segment: Optional[str] = None) -> ReportDoc:
    company = company.upper()
    if company not in ("ETERNAL", "SWIGGY"):
        raise ReportInputError("company must be ETERNAL or SWIGGY")
    q = _check_quarter(period)
    qq, qy = _q_shift(q, -1), _q_shift(q, -4)
    doc = ReportDoc("COMPANY_PERFORMANCE", f"{company.title()}: financial performance, {q}", {"company": company, "period": q, "segment": segment})
    doc.methodology += [
        "Values are the company's reported figures from the archived shareholder letters, read through FoodIQ's metric contracts.",
        "Changes: percent change for amounts and counts, basis points for ratios, calculated by FoodIQ with the inputs recorded in the calculation appendix.",
        f"Comparison periods: prior quarter {qq or 'not in database'}, same quarter last year {qy or 'not in database'}.",
        "A change is not calculated when the two periods straddle a high-materiality reporting change; it is shown as a comparability limitation.",
    ]
    contracts = [c for c in _contracts(company, segment) if c["status"] != "DISCONTINUED" or c["valid_to"] and q_key(c["valid_to"]) >= q_key(q)]
    segs = sorted({c["segment_id"] for c in contracts}, key=lambda s: list(SEGMENT_LABEL).index(s) if s in SEGMENT_LABEL else 99)
    ov = doc.section("Reporting-period overview")
    ov["blocks"].append(stmt(f"Company: {company.title()}. Period: {q}. Segments covered: {', '.join(SEGMENT_LABEL.get(s, s) for s in segs)}.", "STRUCTURE"))
    used = set()
    for s in segs:
        sec = doc.section(f"Segment performance: {SEGMENT_LABEL.get(s, s)}")
        rows = []
        for c in [c for c in contracts if c["segment_id"] == s]:
            pts = _points(c["contract_id"])
            cur = doc.reported(pts.get(q), c["unit"])
            if cur["cls"] == "UNAVAILABLE" and doc.reported(pts.get(qq), c["unit"])["cls"] == "UNAVAILABLE":
                continue  # metric not reported around this period
            used.add(c["contract_id"])
            rows.append([c["metric_name"], c["unit"], doc.reported(pts.get(qy), c["unit"]) if qy else cell(None, "UNAVAILABLE"),
                         doc.reported(pts.get(qq), c["unit"]) if qq else cell(None, "UNAVAILABLE"), cur,
                         change_cell(doc, c, pts, qq, q), change_cell(doc, c, pts, qy, q)])
        if rows:
            sec["blocks"].append(table(f"{SEGMENT_LABEL.get(s, s)}: {q}", ["Metric", "Unit", qy or "Year ago", qq or "Prior quarter", q, "QoQ change", "YoY change"], rows))
        else:
            sec["blocks"].append(stmt(f"No metric is reported for this segment in {q} or {qq}.", "UNAVAILABLE"))
    if company == "ETERNAL":
        sec = doc.section("Profitability on a common basis (FoodIQ calculation)",
                          "Eternal states segment margins as a percentage of NOV; FoodIQ recalculates them from reported Adjusted EBITDA and NOV.")
        rows = []
        for s in ("ETERNAL_FOOD", "ETERNAL_QUICK_COMMERCE", "ETERNAL_GOING_OUT"):
            if segment and s != segment:
                continue
            code = svc.SEG_CODE.get(s)
            e, n = svc.contract_detail(f"ETERNAL.{code}.ADJ_EBITDA"), svc.contract_detail(f"ETERNAL.{code}.NOV")
            if not e or not n:
                continue
            ep, np_ = _points(e["contract_id"]), _points(n["contract_id"])
            for qq_ in (qy, qq, q):
                if not qq_:
                    continue
                rows.append([SEGMENT_LABEL[s], qq_, doc.reported(ep.get(qq_), e["unit"]), doc.reported(np_.get(qq_), n["unit"]),
                             doc.calc(f"{SEGMENT_LABEL[s]} Adjusted EBITDA margin on NOV {qq_}", "e / n * 100",
                                      {"e": _inp(ep.get(qq_), e, qq_), "n": _inp(np_.get(qq_), n, qq_)}, "% of NOV", 2)])
        sec["blocks"].append(table("Adjusted EBITDA margin on NOV", ["Segment", "Quarter", "Adj. EBITDA (INR crore)", "NOV (INR crore)", "Margin (% of NOV)"], rows))
    mg = doc.section("Management explanations", "Statements attributed to management, with the page they appear on. FoodIQ does not test them unless the driver data are disclosed.")
    blocks = _management_explanations(doc, company, q, segment)
    mg["blocks"] += blocks or [stmt(f"No management explanation for {q} is recorded in FoodIQ's evidence tables.", "UNAVAILABLE")]
    br = doc.section("Structural breaks affecting this period")
    breaks = _breaks_for_period(company, q, used)
    for b in breaks:
        br["blocks"].append(stmt(f"{b['break_id']} ({b['materiality']} materiality, effective {b['effective_period']}): {b['description']} Restriction: {b['comparison_restrictions']}",
                                 "COMPARABILITY_LIMITATION", [doc.cite(b["evidence_page_id"], excerpt=b["evidence_excerpt"])]))
    if not breaks:
        br["blocks"].append(stmt("No verified structural break affects the metrics in this report for this period.", "STRUCTURE"))
    _limitations_section(doc)
    return doc


# ================================================================== B. Cross-company comparability
def cross_company(segment_type: str, period: str) -> ReportDoc:
    if segment_type not in SEGMENT_TYPES:
        raise ReportInputError(f"segment_type must be one of {sorted(SEGMENT_TYPES)}")
    q = _check_quarter(period)
    es, ss = SEGMENT_TYPES[segment_type]
    doc = ReportDoc("CROSS_COMPANY_COMPARABILITY", f"Eternal vs Swiggy: comparability, {segment_type.replace('_', ' ').title()}, {q}",
                    {"segment_type": segment_type, "period": q})
    doc.methodology += [
        "Every pair of metrics in the same category is evaluated by FoodIQ's comparability engine (15 dimensions, reviewed rules, evidence-backed adjustments). The weakest dimension decides the verdict.",
        "A numerical gap is shown only for COMPARABLE and COMPARABLE AFTER ADJUSTMENT pairs. Directional pairs show direction only; blocked pairs show the values separately.",
        "No overall ranking is produced: metrics with different definitions cannot be combined into one score.",
    ]
    ec = _contracts("ETERNAL", es, "REPORTED") + [c for c in _contracts("ETERNAL", None, "DERIVED") if c["segment_id"] in (None, es)]
    sc = _contracts("SWIGGY", ss, "REPORTED") + [c for c in _contracts("SWIGGY", None, "DERIVED") if c["segment_id"] in (None, ss)]
    defs = doc.section("Companies, segments and metric definitions")
    pairs = []
    for a in ec:
        for b in sc:
            ka, kb = _kind(a["contract_id"]), _kind(b["contract_id"])
            if ka == kb or {ka, kb} == {"NOV", "GOV"}:  # same measure, plus the common GOV-vs-NOV mistake (shown as blocked)
                pairs.append((a, b))
    for x in {c["contract_id"]: c for p in pairs for c in p}.values():
        defs["blocks"].append(stmt(f"{x['contract_id']}: {x['metric_name']}, {x['unit']}. {x.get('definition') or 'Definition not stated.'}",
                                   "DEFINITION", [doc.cite(x.get("source_page_id"))] if x.get("source_page_id") else None))
    res = doc.section("Comparability verdicts", f"{len(pairs)} metric pairs evaluated for {q}.")
    rows, blocked, directional = [], [], []
    for a, b in pairs:
        seg_a = es if a["reporting_basis"] == "DERIVED" else None
        seg_b = ss if b["reporting_basis"] == "DERIVED" else None
        ev = svc.evaluate_comparison(a["contract_id"], b["contract_id"], q, q, seg_a, seg_b, persist=True)
        if "error" in ev:
            continue
        ma, mb = ev["metric_a"], ev["metric_b"]
        if ma["value"] is None and mb["value"] is None:
            continue
        ca = cell(ma["value"], "REPORTED" if ma["source_page_id"] else ("DERIVED" if ma["value"] is not None else "UNAVAILABLE"), ma["unit"],
                  cite=doc.cite(ma["source_page_id"], None), contract_id=a["contract_id"],
                  note=("registry formula" if not ma["source_page_id"] and ma["value"] is not None else None))
        cb = cell(mb["value"], "REPORTED" if mb["source_page_id"] else ("DERIVED" if mb["value"] is not None else "UNAVAILABLE"), mb["unit"],
                  cite=doc.cite(mb["source_page_id"], None), contract_id=b["contract_id"],
                  note=("registry formula" if not mb["source_page_id"] and mb["value"] is not None else None))
        gap = cell(None, "COMPARABILITY_LIMITATION", note=ev["verdict"].replace("_", " ").lower())
        if ev["verdict"] in ("COMPARABLE", "COMPARABLE_AFTER_ADJUSTMENT") and ma["value"] is not None and mb["value"] is not None:
            gap = doc.calc(f"Gap {a['contract_id']} - {b['contract_id']} {q}", "a - b",
                           {"a": {"value": ma["value"], "contract_id": a["contract_id"], "period": q, "unit": ma["unit"]},
                            "b": {"value": mb["value"], "contract_id": b["contract_id"], "period": q, "unit": mb["unit"]}}, ma["unit"], 2,
                           steps=[f"comparability verdict {ev['verdict']} ({ev['evaluation_id']})"])
        rows.append([a["metric_name"], ca, b["metric_name"], cb, cell(ev["verdict"].replace("_", " "), "COMPARABILITY_LIMITATION"), gap])
        res["blocks"].append({"kind": "comparison", "label": f"{a['contract_id']} vs {b['contract_id']}", "verdict": ev["verdict"],
                              "evaluation_id": ev["evaluation_id"], "gap": gap.get("v") if gap["cls"] == "DERIVED" else None,
                              "allowed": ev["allowed_interpretation"], "prohibited": ev["prohibited_interpretation"],
                              "adjustment": (ev.get("adjustment") or {}).get("name"), "hidden": True})
        if ev["verdict"] == "BLOCKED":
            blocked.append((a, b, ev))
        if ev["verdict"] == "DIRECTIONAL_ONLY" and ma["value"] is not None and mb["value"] is not None:
            directional.append((a, b, ma, mb))
    res["blocks"].insert(0, table(f"Verdicts, {q}", ["Eternal metric", "Value", "Swiggy metric", "Value", "Verdict", "Permitted gap"], rows,
                                  note="Gap shown only where the engine permits a numerical comparison."))
    bl = doc.section("Blocked comparisons")
    for a, b, ev in blocked:
        why = "; ".join(d["finding"] for d in ev["incompatibility_findings"] if d["cap"] == "BLOCKED")
        bl["blocks"].append(stmt(f"{a['metric_name']} vs {b['metric_name']}: blocked. {why}", "COMPARABILITY_LIMITATION"))
    if not blocked:
        bl["blocks"].append(stmt("None of the evaluated pairs is blocked.", "STRUCTURE"))
    di = doc.section("Directional observations", "Direction only; no gap, ratio or ranking is permitted for these pairs.")
    for a, b, ma, mb in directional:
        word = "above" if ma["value"] > mb["value"] else ("below" if ma["value"] < mb["value"] else "level with")
        di["blocks"].append(stmt(f"{a['metric_name']} is {word} {b['metric_name']} in {q} (directional only).", "COMPARABILITY_LIMITATION"))
    if not directional:
        di["blocks"].append(stmt("No directional-only pair has values for both companies in this period.", "STRUCTURE"))
    hist = doc.section("Each company's own change over the year", "Shown side by side, not compared: each change uses that company's own definition.")
    rows = []
    for c in [x for x in ec + sc if x["reporting_basis"] == "REPORTED"]:
        pts = _points(c["contract_id"])
        if doc.reported(pts.get(q), c["unit"])["cls"] != "REPORTED":
            continue
        rows.append([c["company_id"].title(), c["metric_name"], c["unit"], doc.reported(pts.get(q), c["unit"]), change_cell(doc, c, pts, _q_shift(q, -4), q)])
    hist["blocks"].append(table(f"Year-on-year change to {q}", ["Company", "Metric", "Unit", q, "YoY change"], rows))
    _limitations_section(doc)
    return doc


def _kind(contract_id: str) -> str:
    """Measure family of a contract, ignoring company, segment and stated basis (e.g. margin on NOV vs on GOV)."""
    k = contract_id.split(".")[-1]
    for suffix in ("_NOV", "_GOV"):
        if k.endswith(suffix):
            k = k[: -len(suffix)]
    return {"REVENUE": "ADJ_REVENUE", "ADJ_EBITDA_MARGIN": "ADJ_EBITDA_MARGIN"}.get(k, k)


# ================================================================== C. Historical unit economics
UNIT_ECONOMICS = {
    "SWIGGY_QUICK_COMMERCE": ["SWIGGY.QC.ORDERS", "SWIGGY.QC.AOV", "SWIGGY.QC.CM_PCT", "DERIVED.SWIGGY.CM_PER_ORDER", "DERIVED.SWIGGY.REVENUE_PER_ORDER",
                              "SWIGGY.QC.DARK_STORES", "SWIGGY.QC.ORDERS_PER_STORE_DAY", "SWIGGY.QC.GOV_PER_SQFT", "SWIGGY.QC.NOV_PCT_OF_GOV"],
    "ETERNAL_QUICK_COMMERCE": ["ETERNAL.QC.NOV", "ETERNAL.QC.DARK_STORES", "DERIVED.ETERNAL.NOV_PER_STORE_DAY", "DERIVED.ETERNAL.TAKE_RATE_NOV"],
    "SWIGGY_FOOD": ["SWIGGY.FOOD.GOV", "SWIGGY.FOOD.MTU", "SWIGGY.FOOD.CM_PCT", "SWIGGY.FOOD.ADJ_EBITDA_MARGIN", "DERIVED.SWIGGY.TAKE_RATE_GOV"],
    "ETERNAL_FOOD": ["ETERNAL.FOOD.NOV", "ETERNAL.FOOD.ADJ_REVENUE", "DERIVED.ETERNAL.TAKE_RATE_NOV", "DERIVED.ETERNAL.ADJ_EBITDA_MARGIN_NOV"],
}


def unit_economics(company: str, segment: str, from_q: str, to_q: str) -> ReportDoc:
    company = company.upper()
    if segment not in UNIT_ECONOMICS or not segment.startswith(company):
        raise ReportInputError(f"segment must be one of {sorted(k for k in UNIT_ECONOMICS if k.startswith(company))}")
    a, b = _check_quarter(from_q), _check_quarter(to_q)
    if q_key(a) > q_key(b):
        raise ReportInputError("from_q must not be after to_q")
    qs = QUARTERS[QUARTERS.index(a): QUARTERS.index(b) + 1]
    doc = ReportDoc("UNIT_ECONOMICS", f"{company.title()} {SEGMENT_LABEL[segment]}: historical unit economics, {a} to {b}",
                    {"company": company, "segment": segment, "from_q": a, "to_q": b})
    doc.methodology += ["Per-order and per-store figures use FoodIQ's registered formulas; each contract's numerator and denominator are listed below.",
                        "Values that are not disclosed stay blank; derived values are blank when any input is missing."]
    meth = doc.section("Metrics, numerators and denominators")
    rows = []
    for cid in UNIT_ECONOMICS[segment]:
        ct = svc.contract_detail(cid)
        if not ct:
            continue
        meth["blocks"].append(stmt(f"{cid}: {ct['metric_name']} ({ct['unit']}). Numerator: {ct.get('numerator') or 'n/a'}. Denominator: {ct.get('denominator') or 'n/a'}."
                                   + (f" Formula: {ct['formula']}." if ct.get("formula") else ""), "DEFINITION",
                                   [doc.cite(ct.get("source_page_id"))] if ct.get("source_page_id") else None))
        pts = _points(cid, segment if ct["reporting_basis"] == "DERIVED" else None)
        row = [ct["metric_name"], ct["unit"]]
        for q in qs:
            p = pts.get(q)
            if ct["reporting_basis"] == "DERIVED":
                d = svc.derived_value(cid, q, segment)
                ins = {f"x{i}": {"value": x["value"], "contract_id": x["contract_id"], "period": q, "unit": x["unit"], "observation_id": x["observation_id"],
                                 "source_page_id": x["source_page_id"]} for i, x in enumerate(d.get("inputs", []))}
                formula = _derived_formula(cid, list(ins))
                row.append(doc.calc(f"{ct['metric_name']} {q}", formula, ins, ct["unit"], 2, steps=[d.get("formula") or ""]) if formula and ins
                           else cell(None, "UNAVAILABLE", note=d.get("status")))
            else:
                row.append(doc.reported(p, ct["unit"]))
        rows.append(row)
    tr = doc.section("Historical trend")
    tr["blocks"].append(table(f"{SEGMENT_LABEL[segment]}: {a} to {b}", ["Metric", "Unit"] + qs, rows))
    br = doc.section("Structural-break limitations")
    seen = set()
    for q in qs:
        for x in _breaks_for_period(company, q, set(UNIT_ECONOMICS[segment])):
            if x["break_id"] in seen:
                continue
            seen.add(x["break_id"])
            br["blocks"].append(stmt(f"{x['break_id']} (effective {x['effective_period']}, {x['materiality']}): {x['comparison_restrictions']}", "COMPARABILITY_LIMITATION",
                                     [doc.cite(x["evidence_page_id"], excerpt=x["evidence_excerpt"])]))
    if not seen:
        br["blocks"].append(stmt("No verified structural break affects these metrics in this range.", "STRUCTURE"))
    _limitations_section(doc)
    return doc


def _derived_formula(cid: str, names: List[str]) -> Optional[str]:
    if len(names) != 2:
        return None
    x0, x1 = names
    return {"DERIVED.ETERNAL.NOV_PER_STORE_DAY": f"{x0} * 10000000 / ({x1} * 91.25)", "DERIVED.SWIGGY.CM_PER_ORDER": f"{x0} * {x1} / 100",
            "DERIVED.SWIGGY.REVENUE_PER_ORDER": f"{x0} * 10000000 / ({x1} * 1000000)"}.get(cid, f"{x0} / {x1} * 100")


# ================================================================== D. Profitability and variance
PROFIT_BASE = {  # segment -> (ebitda, base, revenue, margin unit)
    "SWIGGY_FOOD": ("SWIGGY.FOOD.ADJ_EBITDA", "SWIGGY.FOOD.GOV", "SWIGGY.FOOD.ADJ_REVENUE", "% of GOV"),
    "SWIGGY_QUICK_COMMERCE": ("SWIGGY.QC.ADJ_EBITDA", "SWIGGY.QC.GOV", "SWIGGY.QC.ADJ_REVENUE", "% of GOV"),
    "SWIGGY_OUT_OF_HOME": ("SWIGGY.OOH.ADJ_EBITDA", "SWIGGY.OOH.GOV", "SWIGGY.OOH.ADJ_REVENUE", "% of GOV"),
    "ETERNAL_FOOD": ("ETERNAL.FOOD.ADJ_EBITDA", "ETERNAL.FOOD.NOV", "ETERNAL.FOOD.ADJ_REVENUE", "% of NOV"),
    "ETERNAL_QUICK_COMMERCE": ("ETERNAL.QC.ADJ_EBITDA", "ETERNAL.QC.NOV", "ETERNAL.QC.ADJ_REVENUE", "% of NOV"),
    "ETERNAL_GOING_OUT": ("ETERNAL.GOING_OUT.ADJ_EBITDA", "ETERNAL.GOING_OUT.NOV", "ETERNAL.GOING_OUT.ADJ_REVENUE", "% of NOV"),
}


def profitability_variance(segment: str, from_q: str, to_q: str) -> ReportDoc:
    if segment not in PROFIT_BASE:
        raise ReportInputError(f"segment must be one of {sorted(PROFIT_BASE)}")
    a, b = _check_quarter(from_q), _check_quarter(to_q)
    if q_key(a) >= q_key(b):
        raise ReportInputError("from_q must be before to_q")
    company = segment.split("_")[0]
    e_id, base_id, rev_id, munit = PROFIT_BASE[segment]
    E, B, R = svc.contract_detail(e_id), svc.contract_detail(base_id), svc.contract_detail(rev_id)
    doc = ReportDoc("PROFITABILITY_VARIANCE", f"{company.title()} {SEGMENT_LABEL[segment]}: profitability and variance, {a} to {b}",
                    {"segment": segment, "from_q": a, "to_q": b})
    doc.methodology += [f"Margin basis: Adjusted EBITDA as {munit} ({base_id}). Eternal's segment margins are recalculated on NOV; Swiggy reports on GOV.",
                        "Decomposition: ΔEBITDA = margin₀ × Δbase (scale effect) + base₀ × Δmargin (margin effect) + Δbase × Δmargin (interaction). The identity is exact; it is arithmetic, not a causal explanation.",
                        "Management explanations are listed separately; they are not quantified in the disclosures, so the decomposition terms cannot be attributed to them."]
    ep, bp, rp = _points(e_id), _points(base_id), _points(rev_id)
    hist = doc.section("Historical revenue and profitability")
    qs = QUARTERS[QUARTERS.index(a): QUARTERS.index(b) + 1]
    rows = []
    for q in qs:
        rows.append([q, doc.reported(rp.get(q), R["unit"]), doc.reported(bp.get(q), B["unit"]), doc.reported(ep.get(q), E["unit"]),
                     doc.calc(f"Margin {q}", "e / base * 100", {"e": _inp(ep.get(q), E, q), "base": _inp(bp.get(q), B, q)}, munit, 2)])
    hist["blocks"].append(table(f"{SEGMENT_LABEL[segment]}", ["Quarter", f"Revenue ({R['unit']})", f"Base: {B['metric_name']}", "Adj. EBITDA", f"Margin ({munit})"], rows))
    var = svc.historical_variance(base_id, a, b)
    dec = doc.section("Margin movement and mathematical decomposition")
    if var.get("status") == "BLOCKED_BY_STRUCTURAL_BREAK" or svc.historical_variance(e_id, a, b).get("status") == "BLOCKED_BY_STRUCTURAL_BREAK":
        dec["blocks"].append(stmt(f"Not calculated: {a} to {b} crosses a high-materiality reporting change for these metrics.", "COMPARABILITY_LIMITATION"))
    else:
        ins = {"e0": _inp(ep.get(a), E, a), "e1": _inp(ep.get(b), E, b), "b0": _inp(bp.get(a), B, a), "b1": _inp(bp.get(b), B, b)}
        total = doc.calc("ΔAdjusted EBITDA", "e1 - e0", {"e0": ins["e0"], "e1": ins["e1"]}, "INR crore", 2)
        scale = doc.calc("Scale effect: margin₀ × Δbase", "(e0 / b0) * (b1 - b0)", {"e0": ins["e0"], "b0": ins["b0"], "b1": ins["b1"]}, "INR crore", 2)
        margin = doc.calc("Margin effect: base₀ × Δmargin", "b0 * (e1 / b1 - e0 / b0)", ins, "INR crore", 2)
        inter = doc.calc("Interaction: Δbase × Δmargin", "(b1 - b0) * (e1 / b1 - e0 / b0)", ins, "INR crore", 2)
        dmg = doc.calc("Margin change", "(e1 / b1 - e0 / b0) * 10000", ins, "bps", 0)
        dec["blocks"].append(table(f"ΔAdjusted EBITDA {a} → {b}", ["Component", "INR crore"],
                                   [["Scale effect", scale], ["Margin effect", margin], ["Interaction (residual of the product identity)", inter], ["Total change", total],
                                    ["Margin change (bps)", dmg]],
                                   note="Components add up to the total change exactly (the calculation appendix shows the inputs)."))
    mg = doc.section("Management explanations")
    blocks = _management_explanations(doc, company, b, segment)
    mg["blocks"] += blocks or [stmt(f"No management explanation for {b} is recorded for this segment; the movement above is unexplained by the disclosures.", "UNAVAILABLE")]
    _limitations_section(doc)
    return doc


# ================================================================== E. Management commitments
def commitments_report(company: str) -> ReportDoc:
    company = company.upper()
    if company not in ("ETERNAL", "SWIGGY"):
        raise ReportInputError("company must be ETERNAL or SWIGGY")
    doc = ReportDoc("MANAGEMENT_COMMITMENTS", f"{company.title()}: management commitments, plan vs actual", {"company": company})
    s = svc.commitments_summary()[company]
    doc.methodology += ["Commitments are statements located verbatim on the cited page of the archived letters.",
                        "A commitment is evaluated only after its deadline, against the reported metric named in it. Only Delivered, Partially delivered and Not delivered count in the denominator.",
                        svc.commitments_summary()["scope_note"]]
    sm = doc.section("Summary")
    sm["blocks"].append(table("Status counts", ["Status", "Commitments"], [[k.replace("_", " ").title(), cell(v, "DERIVED", note="database count", calc=None)] for k, v in s["counts"].items()]
                              + [["Evaluable denominator", cell(s["evaluable"], "DERIVED", note="database count")]]))
    sm["blocks"].append(stmt(s["statement"], "DATABASE_COUNT"))
    det = doc.section("Commitments")
    for r in svc.list_commitments(company=company):
        ref = doc.cite(r["source_page_id"], excerpt=r["original_statement"])
        det["blocks"].append(stmt(f"{r['commitment_id']} · {r['commitment_title']} · announced {r['announcement_period']} · deadline {r['target_deadline'] or 'none stated'}",
                                  "STRUCTURE"))
        det["blocks"].append(stmt(f"“{r['original_statement']}”", "MANAGEMENT_EXPLANATION", [ref], quoted=True))
        actual_ref = doc.cite(r["actual_source_page_id"], r.get("actual_observation_id")) if r.get("actual_source_page_id") else None
        det["blocks"].append(stmt(f"Status: {r['evaluation_status'].replace('_', ' ')}. Actual: {r.get('actual_result') or 'not yet available'}. Method: {r.get('evaluation_method') or 'n/a'}.",
                                  "REPORTED" if r.get("actual_result") else "STRUCTURE", [actual_ref] if actual_ref else None))
    _limitations_section(doc)
    return doc


# ================================================================== F. Published claim audit
def claim_audit_report(claim_ids: List[str]) -> ReportDoc:
    from backend.app.claims import store
    if not claim_ids:
        raise ReportInputError("choose at least one claim")
    doc = ReportDoc("CLAIM_AUDIT", "Published claim audit" + (f": {claim_ids[0]}" if len(claim_ids) == 1 else f" ({len(claim_ids)} claims)"), {"claim_ids": claim_ids})
    doc.methodology += ["Each claim is checked by FoodIQ's deterministic claim engine against source pages, metric contracts, recalculation and the comparability engine.",
                        "A verdict is final only after review by a named analyst; unreviewed verdicts are marked as proposals."]
    for cid in claim_ids:
        c = store.get_claim(cid)
        if not c:
            raise ReportInputError(f"unknown claim {cid}")
        sec = doc.section(f"{cid}: {c['claim_type'].title()} claim")
        src_ref = doc.cite(c["claim_source_ref"], excerpt=c["claim_text"]) if c["claim_source_type"] == "COMPANY_DISCLOSURE" and c.get("claim_source_ref") else None
        sec["blocks"].append(stmt(f"“{c['claim_text']}”", "MANAGEMENT_EXPLANATION" if src_ref else "STRUCTURE", [src_ref] if src_ref else None, quoted=True))
        sec["blocks"].append(stmt(f"Source: {c['claim_source']} ({c.get('claim_source_ref') or 'no reference'}); author {c.get('claim_author') or 'n/a'}; published {c.get('publication_date') or 'date not evidenced'}.", "STRUCTURE"))
        final = c["reviewer_status"] == "REVIEWED"
        verdict = c["final_verdict"] if final else c["proposed_verdict"]
        sec["blocks"].append(stmt(f"Verdict: {verdict.replace('_', ' ')}" + ("" if final else " (PROPOSED by the engine; not yet reviewed, not final)"), "ANALYST_INTERPRETATION"))
        rows = []
        for r in (c.get("evaluation_json") or {}).get("checks", []):
            cites = [doc.cite(i.get("source_page_id"), i.get("observation_id")) for i in (r.get("inputs") or []) if isinstance(i, dict) and i.get("source_page_id")]
            rows.append([r.get("label") or r["type"], r["type"], r["outcome"], r["detail"][:300], cell(", ".join(x for x in cites if x) or "—", "STRUCTURE")])
        sec["blocks"].append(table("Checks", ["Check", "Type", "Outcome", "Detail", "Evidence"], rows))
        if c.get("correction"):
            sec["blocks"].append(stmt(f"Correction or qualification: {c['correction']}", "ANALYST_INTERPRETATION"))
        rev = [h for h in c.get("history", []) if h["actor_type"] == "HUMAN" and h["action"] in ("APPROVE", "OVERRIDE", "RETURN_FOR_EVIDENCE", "REOPEN")]
        sec["blocks"].append(table("Reviewer decisions", ["When (UTC)", "Reviewer", "Action", "Final verdict", "Reason"],
                                   [[h["created_at"], h["actor"], h["action"], h.get("final_verdict") or "—", h.get("reason") or ""] for h in rev] or [["—", "not yet reviewed", "—", "—", ""]]))
    _limitations_section(doc)
    return doc


# ================================================================== G. Evidence and data quality
def data_quality_report() -> ReportDoc:
    doc = ReportDoc("DATA_QUALITY", "Evidence and data quality", {})
    cov = svc.evidence_coverage()
    doc.methodology += ["All counts are computed from the database at generation time.",
                        "Verification methods are described in docs/MILESTONE1_PRELAUNCH_AUDIT_2026-12-01.md."]
    s = doc.section("Source coverage")
    s["blocks"].append(table("Coverage", ["Measure", "Count"], [[k.replace("_", " "), cell(v, "DERIVED", note="database count")] for k, v in cov.items()]))
    with _conn() as c:
        ev = doc.section("Verified, unverified and corrected observations")
        rows = [[r[0], r[1], cell(r[2], "DERIVED", note="database count")] for r in
                c.execute("SELECT company_id, observation_type, COUNT(*) FROM metric_observations GROUP BY 1, 2 ORDER BY 1, 2")]
        ev["blocks"].append(table("Observations by company and type", ["Company", "Observation type", "Count"], rows))
        rows = [[r[0], r[1], cell(r[2], "DERIVED", note="database count")] for r in
                c.execute("SELECT substr(observation_id, 5, instr(substr(observation_id, 5), '-') - 1), issue_code, COUNT(*) FROM data_quality_flags "
                          "WHERE issue_code IN ('CANONICAL_VALUE_CORRECTED','SOURCE_LINEAGE_CORRECTED','OBSERVATION_TYPE_CORRECTED') GROUP BY 1, 2")]
        ev["blocks"].append(table("Corrections applied (each with an audit row holding the previous state)", ["Company", "Correction type", "Count"], rows))
        md = doc.section("Missing data")
        rows = []
        for ct in svc.list_contracts():
            if ct["reporting_basis"] != "REPORTED" or not ct["observation_metric_id"]:
                continue
            pts = _points(ct["contract_id"])
            miss = [q for q, p in pts.items() if p.get("value") is None]
            if miss:
                rows.append([ct["contract_id"], ct["status"], cell(len(miss), "DERIVED", note="database count"), ", ".join(miss)])
        md["blocks"].append(table("Quarters without a usable value, by metric contract", ["Contract", "Status", "Missing quarters", "Which"], rows,
                                  note="Missing means not disclosed, not ingested or unverified; it is never filled in."))
        cf = doc.section("Source conflicts")
        rows = [[r["conflict_id"], r["metric_name"], r["quarter"], f"{r['value_a']} ({r['source_a']} p.{r['page_a']})", f"{r['value_b']} ({r['source_b']} p.{r['page_b']})",
                 r["resolution_status"] or "OPEN", (r["resolution_rationale"] or "")[:220]] for r in c.execute("SELECT * FROM source_conflicts ORDER BY conflict_id")]
        cf["blocks"].append(table("Conflicts", ["ID", "Metric", "Quarter", "Value A", "Value B", "Resolution", "Rationale"], rows))
        dfn = doc.section("Incomplete definitions")
        for ct in svc.list_contracts():
            if ct["status"] in ("DEFINITION_PARTIAL", "UNVERIFIED", "NO_OBSERVATIONS"):
                dfn["blocks"].append(stmt(f"{ct['contract_id']} ({ct['status']}): {ct.get('comparability_notes') or ''}", "COMPARABILITY_LIMITATION"))
        bc = doc.section("Structural-break candidates")
        rows = [[r[0], cell(r[1], "DERIVED", note="database count")] for r in
                c.execute("SELECT verification_status, COUNT(*) FROM structural_breaks GROUP BY 1 ORDER BY 1")]
        bc["blocks"].append(table("Breaks and reviewed candidates", ["Status", "Count"], rows))
        lg = doc.section("Evidence-lineage gaps")
        gaps = c.execute("SELECT COUNT(*) FROM metric_observations WHERE source_page_id IS NULL OR source_page_id NOT IN (SELECT page_id FROM source_pages)").fetchone()[0]
        lg["blocks"].append(stmt(f"Observations whose source page does not resolve: {gaps}.", "DATABASE_COUNT"))
    _limitations_section(doc)
    return doc


def _limitations_section(doc: ReportDoc) -> None:
    unav = sum(1 for s in doc.sections for b in s["blocks"] if b["kind"] == "table" for r in b["rows"] for x in r
               if isinstance(x, dict) and x.get("cls") in ("UNAVAILABLE", "UNVERIFIED", "COMPARABILITY_LIMITATION") and x.get("v") is None)
    doc.limitations += [f"{unav} table cells are blank because the value is not disclosed, unverified, or blocked by a comparability rule; none is filled in.",
                        "Figures are historical and as reported; FoodIQ produces no projections.",
                        "Management explanations are attributed to management and are not independently verified unless the driver data are disclosed."]
    sec = doc.section("Evidence and limitations")
    for l in doc.limitations:
        sec["blocks"].append(stmt(l, "STRUCTURE"))


BUILDERS = {
    "COMPANY_PERFORMANCE": (company_performance, ["company", "period"], ["segment"]),
    "CROSS_COMPANY_COMPARABILITY": (cross_company, ["segment_type", "period"], []),
    "UNIT_ECONOMICS": (unit_economics, ["company", "segment", "from_q", "to_q"], []),
    "PROFITABILITY_VARIANCE": (profitability_variance, ["segment", "from_q", "to_q"], []),
    "MANAGEMENT_COMMITMENTS": (commitments_report, ["company"], []),
    "CLAIM_AUDIT": (claim_audit_report, ["claim_ids"], []),
    "DATA_QUALITY": (data_quality_report, [], []),
}
