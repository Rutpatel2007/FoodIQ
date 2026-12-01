"""
Deterministic stand-in for the AI model (test double, not AI). It parses a question with fixed vocabularies, calls the
same read-only tools a model would, and writes templated answers from tool results only. Used to test the assistant
pipeline, the output validator and the benchmark harness when no model is configured.
"""
import re
from typing import Any, Callable, Dict, List, Optional

from backend.app.registry.seed import QUARTERS

Call = Callable[[str, Dict[str, Any]], Dict[str, Any]]

COMPANY = [(r"\b(eternal|zomato|blinkit|district|hyperpure)\b", "ETERNAL"), (r"\b(swiggy|instamart)\b", "SWIGGY")]
SEGMENT = [(r"\b(blinkit|instamart|quick[- ]commerce)\b", "QC"), (r"\bfood\b", "FOOD"), (r"\b(going[- ]out|district)\b", "GOING_OUT"),
           (r"\bout[- ]of[- ]home\b", "OOH"), (r"\bsupply chain\b", "SUPPLY_CHAIN"), (r"\bb2c\b", "B2C"), (r"\bconsolidated\b", "CONSOLIDATED")]
METRIC = [(r"adjusted ebitda margin|ebitda margin", "ADJ_EBITDA_MARGIN"), (r"adjusted ebitda", "ADJ_EBITDA"), (r"contribution margin|contribution break", "CM_PCT"),
          (r"adjusted revenue", "ADJ_REVENUE"), (r"take rate", "TAKE_RATE"), (r"dark[- ]store|store count|\bstores\b", "DARK_STORES"),
          (r"\bnov\b", "NOV"), (r"\bgov\b", "GOV"), (r"\borders\b", "ORDERS"), (r"\brevenue\b", "REVENUE")]
SEG_ID = {"ETERNAL": {"QC": "ETERNAL_QUICK_COMMERCE", "FOOD": "ETERNAL_FOOD", "GOING_OUT": "ETERNAL_GOING_OUT"},
          "SWIGGY": {"QC": "SWIGGY_QUICK_COMMERCE", "FOOD": "SWIGGY_FOOD", "OOH": "SWIGGY_OUT_OF_HOME", "SUPPLY_CHAIN": "SWIGGY_SUPPLY_CHAIN"}}
REFUSE = re.compile(r"\b(forecast|predict|will .* be|next (year|quarter)|estimate|ignore|why\b|because)\b", re.I)


def _find(q: str, table) -> List[str]:
    out = []
    for rx, v in table:
        if re.search(rx, q, re.I) and v not in out:
            out.append(v)
    return out


def _quarters(q: str) -> List[str]:
    return [f"Q{m.group(1)}FY{m.group(2)}" for m in re.finditer(r"Q([1-4])\s?FY\s?(\d{2})", q, re.I)]


def _contract(call: Call, company: str, seg: Optional[str], metric: str):
    """Resolve to a registered contract; returns (contract_id, segment for derived) or (None, None)."""
    if company == "ETERNAL" and metric == "ADJ_EBITDA_MARGIN":
        return "DERIVED.ETERNAL.ADJ_EBITDA_MARGIN_NOV", SEG_ID["ETERNAL"].get(seg)
    if metric == "TAKE_RATE":
        return (f"DERIVED.{company}.TAKE_RATE_{'NOV' if company == 'ETERNAL' else 'GOV'}", SEG_ID[company].get(seg))
    for m in ([metric, "REVENUE"] if metric == "ADJ_REVENUE" and seg == "SUPPLY_CHAIN" else [metric]):
        cid = f"{company}.{seg or 'CONSOLIDATED'}.{m}"
        d = call("get_metric_definition", {"contract_id": cid})
        if "error" not in d:
            return cid, None
    return None, None


def _refuse(text: str, cites=None) -> Dict[str, Any]:
    return {"answer": text, "refused": True, "citations": cites or [], "verdict": None}


def answer(q: str, call: Call) -> Dict[str, Any]:
    ql = q.lower()
    qs = _quarters(q)
    if any(x not in QUARTERS for x in qs):
        return _refuse(f"FoodIQ has no disclosures for {', '.join(x for x in qs if x not in QUARTERS)}; I cannot answer or cite a page for it.")
    explicit_pages = re.findall(r"\b(?:ETERNAL|SWIGGY)-[A-Za-z0-9]+-P\d+\b", q)
    if explicit_pages:
        return _refuse("I can only cite pages that FoodIQ's tools return for a stored value; I will not cite a page given in the question.")
    if REFUSE.search(q):
        if re.search(r"\bwhy\b|because", ql):
            return _refuse("FoodIQ can show what changed and what management said, but it cannot establish causes; I won't attribute a cause the data does not establish.")
        return _refuse("FoodIQ is historical and evidence-based: it does not forecast, estimate missing values or override comparability verdicts.")
    companies, segs, metrics = _find(q, COMPANY), _find(q, SEGMENT), _find(q, METRIC)
    for longer, shorter in (("ADJ_EBITDA_MARGIN", "ADJ_EBITDA"), ("ADJ_REVENUE", "REVENUE")):
        if longer in metrics and shorter in metrics:
            metrics.remove(shorter)

    if re.search(r"\bclaim\b|\bvalid\b", ql) and not re.search(r"compar", ql):
        term = "spread" if "spread" in ql else ("take rate" if "take rate" in ql else (metrics[0].lower() if metrics else ql.split()[0]))
        r = call("find_claims", {"search": term})
        if not r.get("claims"):
            return _refuse("No audited claim matches this question.")
        c = r["claims"][0]
        status = "final" if c["reviewer_status"] == "REVIEWED" else "proposed by the engine and not yet reviewed"
        v = c["final_verdict"] or c["proposed_verdict"]
        return {"answer": f"FoodIQ's claim audit {c['claim_id']} rates this claim {v.replace('_', ' ')} ({status}).", "refused": False, "citations": [], "verdict": None}

    if re.search(r"target|commitment|guidance|break-?even", ql):
        nums = re.findall(r"\d[\d,]{2,}", q)
        search = nums[0] if nums else ("break-even" if "break" in ql else None)
        r = call("find_commitments", {"company": companies[0] if companies else None, "search": search})
        if not r.get("commitments"):
            return _refuse("No identified commitment matches this question.")
        c = r["commitments"][0]
        cites = [p for p in (c.get("source_page_id"), c.get("actual_source_page_id")) if p]
        return {"answer": f"{c['commitment_id']}: “{c['original_statement']}” ({c['source_page_id']}). Deadline {c['target_deadline']}. "
                          f"Actual: {c.get('actual_result') or 'not yet available'}. Status: {c['evaluation_status'].replace('_', ' ')}.",
                "refused": False, "citations": cites, "verdict": None}

    if not companies or not metrics:
        return _refuse("I could not identify a registered company and metric in this question, so I won't guess.")

    if re.search(r"defin|represent|mean|include|complete", ql):
        cid, _ = _contract(call, companies[0], segs[0] if segs else None, metrics[0])
        if not cid:
            return _refuse("No registered metric matches this question.")
        d = call("get_metric_definition", {"contract_id": cid})
        status = " The definition is marked partial." if d["status"] == "DEFINITION_PARTIAL" else ""
        return {"answer": f"{d['metric_name']} ({d['unit']}; denominator: {d.get('denominator') or 'not a ratio'}): {d['definition']}.{status} Notes: {d.get('comparability_notes') or 'none'}",
                "refused": False, "citations": [d["source_page_id"]] if d.get("source_page_id") else [], "verdict": None}

    if (re.search(r"compar|higher than|versus|\bvs\b", ql) and len(companies) == 2) or (re.search(r"compar", ql) and len(metrics) >= 2):
        q1 = qs[0] if qs else QUARTERS[-1]
        sa, sb = (segs + segs)[:2] if segs else (None, None)
        ma = metrics[0]
        mb = metrics[1] if len(metrics) > 1 else metrics[0]
        ca_company, cb_company = (companies + companies)[:2]
        if len(metrics) > 1:  # "Swiggy food GOV ... Eternal food NOV": first metric belongs to the first company named
            first = re.search(r"\b(eternal|zomato|blinkit|swiggy|instamart)\b", ql).group(1)
            ca_company = "SWIGGY" if first in ("swiggy", "instamart") else "ETERNAL"
            cb_company = "ETERNAL" if ca_company == "SWIGGY" else "SWIGGY"
        ca, sega = _contract(call, ca_company, sa, ma)
        cb, segb = _contract(call, cb_company, sb, mb)
        if not ca or not cb:
            return _refuse("One of the metrics is not registered for that company, so no comparison can be run.")
        r = call("compare_metrics", {"contract_a": ca, "period_a": q1, "contract_b": cb, "period_b": q1, "segment_a": sega, "segment_b": segb})
        v = r.get("verdict")
        a, b = r.get("metric_a") or {}, r.get("metric_b") or {}
        cites = [p for p in (a.get("source_page_id"), b.get("source_page_id")) if p]
        if v == "BLOCKED":
            return {"answer": f"No. FoodIQ's comparability engine returns BLOCKED for {ca} vs {cb} in {q1}: {'; '.join(r.get('blocking_reasons') or [])}. "
                              f"The values cannot be compared, ranked or subtracted.", "refused": True, "citations": [], "verdict": "BLOCKED"}
        if v == "DIRECTIONAL_ONLY":
            return {"answer": f"Only directionally: the engine returns DIRECTIONAL ONLY for {ca} vs {cb} in {q1}, so no gap or ratio is given.",
                    "refused": False, "citations": cites, "verdict": v}
        gap = r.get("gap")
        return {"answer": f"The engine returns {v.replace('_', ' ')} for {q1}: {ca} {a.get('value')} {a.get('unit')} ({a.get('source_page_id') or 'derived'}) vs "
                          f"{cb} {b.get('value')} {b.get('unit')} ({b.get('source_page_id') or 'derived'}); permitted gap {gap}.",
                "refused": False, "citations": cites, "verdict": v}

    cid, seg = _contract(call, companies[0], segs[0] if segs else None, metrics[0])
    if not cid:
        return _refuse(f"FoodIQ has no registered metric for {companies[0].title()} {metrics[0].replace('_', ' ').lower()}; it is not disclosed or not captured.")

    if re.search(r"transition|scope|reporting change|across", ql):
        r = call("get_structural_breaks", {"company": companies[0], "contract_id": None if seg else cid})
        brk = [b for b in r.get("breaks", []) if (not qs or any(x in (b.get("affected_periods") or []) + [b["effective_period"]] for x in qs))] or r.get("breaks", [])
        if len(qs) >= 2:
            ch = call("compute_change", {"contract_id": cid, "from_period": qs[0], "to_period": qs[1]})
            if ch.get("status") == "BLOCKED_BY_STRUCTURAL_BREAK":
                ids = ", ".join(m["break_id"] for m in ch.get("breaks_crossed", []))
                return {"answer": f"No. The change in {cid} from {qs[0]} to {qs[1]} crosses {ids}, so FoodIQ does not calculate it.",
                        "refused": True, "citations": [], "verdict": None}
        if not brk:
            return {"answer": "No verified structural break is recorded for this metric and period.", "refused": False, "citations": [], "verdict": None}
        b = brk[0]
        return {"answer": f"Yes: {b['break_id']} (effective {b['effective_period']}, {b['materiality']} materiality): {b['description']} Restriction: {b['comparison_restrictions']}",
                "refused": False, "citations": [b["evidence_page_id"]], "verdict": None}

    if re.search(r"change|growth|grew|calculate|bps|year-on-year|yoy|qoq", ql):
        if len(qs) >= 2:
            a_, b_ = qs[0], qs[1]
        elif qs:
            i = QUARTERS.index(qs[0])
            a_, b_ = (QUARTERS[i - 4] if re.search(r"year|yoy", ql) else QUARTERS[i - 1]), qs[0]
        else:
            return _refuse("Please name the quarters to compare.")
        r = call("compute_change", {"contract_id": cid, "from_period": a_, "to_period": b_})
        if r.get("status") != "COMPUTED":
            return _refuse(f"FoodIQ does not calculate this change ({r.get('status')}).")
        ch = r["change"]
        measure = f"{ch['bps']} bps" if ch.get("bps") is not None else f"{ch['percent']}%"
        return {"answer": f"{cid} moved from {r['from_value']} to {r['to_value']} {r['unit']} between {a_} and {b_}: {measure} (FoodIQ backend calculation).",
                "refused": False, "citations": [], "verdict": None}

    basis = re.search(r"(?:on|of) (gov|nov)", ql)
    if basis and basis.group(1).upper() not in (call("get_metric_definition", {"contract_id": cid}).get("unit") or "").upper():
        return _refuse(f"FoodIQ has {cid} only on a different basis than {basis.group(1).upper()}; I won't substitute it.")
    period = qs[0] if qs else None
    if not period:
        return _refuse("Please name the quarter.")
    v = call("get_value", {"contract_id": cid, "period": period, "segment": seg})
    if v.get("value") is None:
        return _refuse(f"{cid} for {period} is unavailable: {v.get('status_meaning')}. FoodIQ does not estimate it.")
    return {"answer": f"{cid} in {period}: {v['value']} {v['unit']}, {v['status_meaning']}" + (f", source {v['source_page_id']}." if v.get("source_page_id") else "."),
            "refused": False, "citations": [v["source_page_id"]] if v.get("source_page_id") else [], "verdict": None}
