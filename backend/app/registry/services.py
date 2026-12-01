"""
Phases 12-17 services (2026-12-01): metric registry, evidence lineage, comparability engine, definition drift,
historical analysis and management commitments. All values come from the database; nothing is hard-coded.
"""
import json
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

from backend.app.analytics.repository import _get_sqlite_path, sanitize_for_json
from backend.app.registry.seed import QUARTERS, q_key
from backend.app.registry.sources import page_text, resolve_pdf

RULE_SET_VERSION = "FIQ-CMP-2026.12.01"
VERDICT_ORDER = ["COMPARABLE", "COMPARABLE_AFTER_ADJUSTMENT", "DIRECTIONAL_ONLY", "BLOCKED"]
TIER_TO_VERDICT = {"DIRECT": "COMPARABLE", "ADJUSTED": "COMPARABLE_AFTER_ADJUSTMENT", "DIRECTIONAL": "DIRECTIONAL_ONLY", "INCOMPARABLE": "BLOCKED"}
SEGMENT_TYPE = {
    "ETERNAL_FOOD": "FOOD", "SWIGGY_FOOD": "FOOD", "ETERNAL_QUICK_COMMERCE": "QUICK_COMMERCE", "SWIGGY_QUICK_COMMERCE": "QUICK_COMMERCE",
    "ETERNAL_GOING_OUT": "OUT_OF_HOME", "SWIGGY_OUT_OF_HOME": "OUT_OF_HOME", "ETERNAL_HYPERPURE": "B2B_SUPPLY",
    "SWIGGY_SUPPLY_CHAIN": "B2B_SUPPLY", "ETERNAL_B2C": "B2C", "SWIGGY_PLATFORM": "B2C", "ETERNAL_CONSOLIDATED": "CONSOLIDATED",
    "SWIGGY_CONSOLIDATED": "CONSOLIDATED", "SWIGGY_PLATFORM_INNOVATIONS": "OTHER", "ETERNAL_OTHERS": "OTHER",
}


def _conn(db_path: Optional[str] = None) -> sqlite3.Connection:
    c = sqlite3.connect(_get_sqlite_path(db_path))
    c.row_factory = sqlite3.Row
    return c


def _rows(c, sql, args=()) -> List[Dict[str, Any]]:
    return [dict(r) for r in c.execute(sql, args).fetchall()]


def _q(fy_q: str) -> str:
    return fy_q


# =================================================================================================
# Phase 12 - Metric registry
# =================================================================================================
def list_contracts(company: Optional[str] = None, segment: Optional[str] = None, category: Optional[str] = None,
                   status: Optional[str] = None, search: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    sql, args = "SELECT * FROM metric_contracts WHERE 1=1", []
    for col, val in (("company_id", company), ("segment_id", segment), ("metric_category", category), ("status", status)):
        if val:
            sql += f" AND upper({col}) = upper(?)"
            args.append(val)
    if search:
        sql += " AND (lower(metric_name) LIKE ? OR lower(contract_id) LIKE ? OR lower(COALESCE(definition,'')) LIKE ?)"
        args += [f"%{search.lower()}%"] * 3
    with _conn(db_path) as c:
        rows = _rows(c, sql + " ORDER BY company_id, contract_id", args)
        counts = {(r[0], r[1]): r[2] for r in c.execute("SELECT metric_id, segment_id, COUNT(*) FROM metric_observations GROUP BY 1,2")}
        breaks = _rows(c, "SELECT break_id, affected_contracts, verification_status, detection_method FROM structural_breaks")
    for r in rows:
        r["observation_count"] = counts.get((r["observation_metric_id"], r["segment_id"]), 0) if r["observation_metric_id"] else None
        r["structural_breaks"] = [b["break_id"] for b in breaks if r["contract_id"] in json.loads(b["affected_contracts"]) and b["detection_method"] == "CURATED"]
        r["input_contracts"] = json.loads(r["input_contracts"]) if r["input_contracts"] else None
    return rows


def contract_detail(contract_id: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    rows = [r for r in list_contracts(db_path=db_path) if r["contract_id"] == contract_id]
    if not rows:
        return None
    d = rows[0]
    with _conn(db_path) as c:
        d["versions"] = _rows(c, "SELECT * FROM metric_contract_versions WHERE contract_id=? ORDER BY version", (contract_id,))
        d["structural_break_records"] = [b for b in _rows(c, "SELECT * FROM structural_breaks") if contract_id in json.loads(b["affected_contracts"])]
        if d["observation_metric_id"]:
            d["observations"] = _rows(c, "SELECT observation_id, fiscal_quarter||fiscal_year AS quarter, value, observation_type, validation_status, "
                                         "source_page_id FROM metric_observations WHERE metric_id=? AND segment_id=?",
                                      (d["observation_metric_id"], d["segment_id"]))
            d["observations"].sort(key=lambda r: q_key(r["quarter"]))
            d["comparability_rules"] = _rows(c, "SELECT * FROM comparability_rules WHERE metric_a_id=? OR metric_b_id=?",
                                             (d["observation_metric_id"], d["observation_metric_id"]))
        else:
            d["observations"], d["comparability_rules"] = [], []
    d["definition_source_text_found"] = None
    d["validation_issues"] = [i for i in validate_registry(db_path)["issues"] if i["contract_id"] == contract_id]
    return sanitize_for_json(d)


def validate_registry(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Reports (never repairs) registry problems."""
    issues = []
    with _conn(db_path) as c:
        contracts = _rows(c, "SELECT * FROM metric_contracts")
        versions = _rows(c, "SELECT * FROM metric_contract_versions")
        rules = _rows(c, "SELECT * FROM comparability_rules")
        obs_pairs = {(r[0], r[1]) for r in c.execute("SELECT DISTINCT metric_id, segment_id FROM metric_observations")}
    ids = {x["contract_id"] for x in contracts}
    seen = {}
    for x in contracts:
        add = lambda code, sev, msg: issues.append({"contract_id": x["contract_id"], "code": code, "severity": sev, "message": msg})
        if x["canonical_key"] in seen:
            add("DUPLICATE_CANONICAL_KEY", "ERROR", f"Duplicates {seen[x['canonical_key']]}")
        seen[x["canonical_key"]] = x["contract_id"]
        if not x["unit"]:
            add("MISSING_UNIT", "ERROR", "No unit")
        if "%" in (x["unit"] or "") and not x["denominator"]:
            add("PERCENT_WITHOUT_DENOMINATOR", "ERROR", "Percentage metric without a denominator")
        if x["reporting_basis"] != "DERIVED" and not x["source_page_id"]:
            add("MISSING_SOURCE_REFERENCE", "WARNING", "No definition source page")
        if x["status"] in ("DEFINITION_PARTIAL", "UNVERIFIED", "NO_OBSERVATIONS"):
            add(f"STATUS_{x['status']}", "REVIEW", x["comparability_notes"] or x["status"])
        if x["reporting_basis"] == "DERIVED":
            for inp in json.loads(x["input_contracts"] or "[]"):
                if inp not in ids:
                    add("UNKNOWN_FORMULA_INPUT", "ERROR", f"Input {inp} is not registered")
        if x["valid_from"] and x["valid_from"] not in QUARTERS:
            add("INVALID_PERIOD", "ERROR", f"valid_from {x['valid_from']}")
    by_c = {}
    for v in versions:
        by_c.setdefault(v["contract_id"], []).append(v)
    for cid, vs in by_c.items():
        vs.sort(key=lambda v: v["version"])
        for a, b in zip(vs, vs[1:]):
            if a["valid_to"] and b["valid_from"] and q_key(b["valid_from"]) <= q_key(a["valid_to"]):
                issues.append({"contract_id": cid, "code": "OVERLAPPING_VERSIONS", "severity": "ERROR", "message": f"v{a['version']} and v{b['version']} overlap"})
    active = {}
    for v in versions:
        if v["status"] == "ACTIVE":
            active.setdefault(v["contract_id"], 0)
            active[v["contract_id"]] += 1
    for cid, n in active.items():
        if n > 1:
            issues.append({"contract_id": cid, "code": "CONFLICTING_ACTIVE_DEFINITIONS", "severity": "ERROR", "message": f"{n} active versions"})
    registered_metrics = {x["observation_metric_id"] for x in contracts if x["observation_metric_id"]}
    for r in rules:
        for m in (r["metric_a_id"], r["metric_b_id"]):
            if m not in registered_metrics:
                issues.append({"contract_id": None, "code": "RULE_REFERENCES_UNREGISTERED_METRIC", "severity": "ERROR", "message": f"{r['rule_id']}: {m}"})
        if r["comparability_tier"] == "DIRECT" and not r["methodology_caveats"]:
            issues.append({"contract_id": None, "code": "COMPARABLE_WITHOUT_CONTRACT_EVIDENCE", "severity": "ERROR", "message": r["rule_id"]})
    unregistered = sorted(p for p in obs_pairs if not any(x["observation_metric_id"] == p[0] and x["segment_id"] == p[1] for x in contracts))
    for m, s in unregistered:
        issues.append({"contract_id": None, "code": "OBSERVATIONS_WITHOUT_CONTRACT", "severity": "ERROR", "message": f"{m} / {s}"})
    counts = {}
    for i in issues:
        counts[i["severity"]] = counts.get(i["severity"], 0) + 1
    return {"contracts": len(contracts), "versions": len(versions), "issue_counts": counts, "issues": issues,
            "errors": counts.get("ERROR", 0)}


# =================================================================================================
# Phase 15 - Evidence lineage
# =================================================================================================
def observation_value(contract: Dict[str, Any], quarter: str, c: sqlite3.Connection) -> Optional[Dict[str, Any]]:
    if not contract.get("observation_metric_id"):
        return None
    r = c.execute("SELECT * FROM metric_observations WHERE metric_id=? AND segment_id=? AND fiscal_quarter||fiscal_year=?",
                  (contract["observation_metric_id"], contract["segment_id"], quarter)).fetchone()
    return dict(r) if r else None


def evidence_class(obs: Dict[str, Any], corrected: bool) -> str:
    if obs is None:
        return "UNAVAILABLE"
    if obs["observation_type"] == "MANAGEMENT_ESTIMATE":
        return "UNVERIFIED"
    if obs["observation_type"] == "DERIVED":
        return "DERIVED"
    if corrected:
        return "CORRECTED_AND_VERIFIED"
    return "REPORTED"


def observation_lineage(observation_id: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with _conn(db_path) as c:
        o = c.execute("SELECT * FROM metric_observations WHERE observation_id=?", (observation_id,)).fetchone()
        if not o:
            return None
        o = dict(o)
        doc = dict(c.execute("SELECT * FROM source_documents WHERE document_id=?", (o["source_document_id"],)).fetchone() or {})
        page = dict(c.execute("SELECT page_id, pdf_page_number, printed_page_number, section_hint, has_raster_tables FROM source_pages WHERE page_id=?",
                              (o["source_page_id"],)).fetchone() or {})
        contract = c.execute("SELECT * FROM metric_contracts WHERE observation_metric_id=? AND segment_id=?",
                             (o["metric_id"], o["segment_id"])).fetchone()
        contract = dict(contract) if contract else None
        flags = _rows(c, "SELECT flag_id, issue_code, severity, issue_description, audit_trail, created_at FROM data_quality_flags WHERE observation_id=?",
                      (observation_id,))
        derived = _rows(c, "SELECT contract_id, metric_name, formula FROM metric_contracts WHERE reporting_basis='DERIVED' AND input_contracts LIKE ?",
                        (f'%"{contract["contract_id"]}"%',)) if contract else []
    corrections = []
    for f in flags:
        if f["flag_id"].startswith("DQ-CORR-"):
            a = json.loads(f["audit_trail"])
            corrections.append({"correction_id": a["correction_id"], "type": a["correction_type"], "original_value": a["original_value"],
                                "corrected_value": a["corrected_value"], "original_page": a["original_source_page_id"],
                                "evidence": f"{a['evidence_document_id']} PDF p.{a['evidence_pdf_page']}", "evidence_type": a["evidence_type"],
                                "reason": a["reason"], "verification": a["validation_status"], "recorded_at": f["created_at"]})
    pdf = resolve_pdf(o["source_document_id"], _get_sqlite_path(db_path)) if o.get("source_document_id") else None
    text = page_text(o["source_page_id"]) if o.get("source_page_id") else None
    chain = [
        {"stage": "SOURCE_PDF", "present": pdf is not None, "detail": doc.get("original_file_name"),
         "checksum_verified": pdf is not None},
        {"stage": "PHYSICAL_PAGE", "present": bool(page), "detail": page.get("page_id")},
        {"stage": "EXTRACTED_TEXT_OR_TABLE", "present": bool(text), "detail": "text layer / OCR" if text else "no extracted text for this page"},
        {"stage": "RAW_EXTRACTED_VALUE", "present": o.get("raw_source_value") is not None, "detail": o.get("raw_source_value")},
        {"stage": "CORRECTION", "present": bool(corrections), "detail": f"{len(corrections)} correction(s)" if corrections else "none"},
        {"stage": "VALIDATED_OBSERVATION", "present": True, "detail": f"{o['value']} ({o['validation_status']})"},
        {"stage": "METRIC_DEFINITION", "present": contract is not None, "detail": contract["contract_id"] if contract else None},
        {"stage": "DERIVED_CALCULATIONS", "present": bool(derived), "detail": [d["contract_id"] for d in derived]},
    ]
    return sanitize_for_json({
        "observation": o, "evidence_class": evidence_class(o, bool([x for x in corrections if "VALUE" in x["type"]])),
        "document": {k: doc.get(k) for k in ("document_id", "company_id", "document_type", "fiscal_year", "fiscal_quarter", "publication_date",
                                             "original_file_name", "file_checksum_sha256", "total_pages", "extraction_status")},
        "page": {**page, "printed_page_note": "Printed page numbers for Eternal pages were estimated at ingestion and are not verified; use the physical page."},
        "pdf_available": pdf is not None,
        "pdf_url": f"/api/v1/evidence/documents/{o['source_document_id']}/pdf#page={page.get('pdf_page_number')}" if pdf and page else None,
        "page_text_excerpt": text[:1500] if text else None,
        "contract": contract, "corrections": corrections, "derived_uses": derived, "lineage_chain": chain,
        "lineage_complete": all(s["present"] for s in chain if s["stage"] not in ("CORRECTION", "DERIVED_CALCULATIONS", "EXTRACTED_TEXT_OR_TABLE")),
    })


def _contract(c, contract_id) -> Optional[Dict[str, Any]]:
    r = c.execute("SELECT * FROM metric_contracts WHERE contract_id=?", (contract_id,)).fetchone()
    return dict(r) if r else None


DERIVED_SEGMENT_INPUTS = {
    "DERIVED.ETERNAL.TAKE_RATE_NOV": ("ADJ_REVENUE", "NOV", lambda a, b: a / b * 100 if b and b > 0 else None, 2),
    "DERIVED.SWIGGY.TAKE_RATE_GOV": ("ADJ_REVENUE", "GOV", lambda a, b: a / b * 100 if b and b > 0 else None, 2),
    "DERIVED.ETERNAL.ADJ_EBITDA_MARGIN_NOV": ("ADJ_EBITDA", "NOV", lambda a, b: a / b * 100 if b and b > 0 else None, 2),
}
SEG_CODE = {"ETERNAL_FOOD": "FOOD", "ETERNAL_QUICK_COMMERCE": "QC", "ETERNAL_GOING_OUT": "GOING_OUT",
            "SWIGGY_FOOD": "FOOD", "SWIGGY_QUICK_COMMERCE": "QC", "SWIGGY_OUT_OF_HOME": "OOH"}


def derived_value(contract_id: str, quarter: str, segment_id: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Computes a derived contract with full input lineage; NULL whenever any input is missing."""
    with _conn(db_path) as c:
        dc = _contract(c, contract_id)
        if not dc or dc["reporting_basis"] != "DERIVED":
            return {"error": "not a derived contract"}
        seg = segment_id or dc["segment_id"]
        company = dc["company_id"]
        if seg and not seg.startswith(company + "_"):
            return {"contract_id": contract_id, "segment_id": seg, "quarter": quarter, "result": None, "status": "NOT_COMPUTABLE",
                    "inputs": [], "formula": dc["formula"], "unit": dc["unit"],
                    "limitations": f"Segment {seg} does not belong to {company}; cross-company inputs are never combined."}
        if contract_id in DERIVED_SEGMENT_INPUTS:
            num_key, den_key, fn, nd = DERIVED_SEGMENT_INPUTS[contract_id]
            code = SEG_CODE.get(seg)
            ids = [f"{company}.{code}.{num_key}", f"{company}.{code}.{den_key}"] if code else []
        elif contract_id == "DERIVED.ETERNAL.NOV_PER_STORE_DAY":
            ids, fn, nd = ["ETERNAL.QC.NOV", "ETERNAL.QC.DARK_STORES"], (lambda n, s: n * 1e7 / (s * 91.25) if s else None), 0
        elif contract_id == "DERIVED.SWIGGY.CM_PER_ORDER":
            ids, fn, nd = ["SWIGGY.QC.AOV", "SWIGGY.QC.CM_PCT"], (lambda a, m: a * m / 100), 2
        elif contract_id == "DERIVED.SWIGGY.REVENUE_PER_ORDER":
            ids, fn, nd = ["SWIGGY.QC.ADJ_REVENUE", "SWIGGY.QC.ORDERS"], (lambda r, o: r * 1e7 / (o * 1e6) if o else None), 2
        else:
            ids, fn, nd = [], None, 2
        inputs = []
        for cid in ids:
            ct = _contract(c, cid)
            obs = observation_value(ct, quarter, c) if ct else None
            usable = obs is not None and obs["observation_type"] != "MANAGEMENT_ESTIMATE"
            inputs.append({"contract_id": cid, "registered": ct is not None, "observation_id": obs["observation_id"] if obs else None,
                           "value": obs["value"] if usable else None, "unit": ct["unit"] if ct else None, "period": quarter,
                           "denominator": ct["denominator"] if ct else None, "source_page_id": obs["source_page_id"] if obs else None,
                           "status": "OK" if usable else ("UNVERIFIED_EXCLUDED" if obs else "NOT_DISCLOSED")})
    vals = [i["value"] for i in inputs]
    result = round(fn(*vals), nd) if ids and fn and all(v is not None for v in vals) and fn(*vals) is not None else None
    limitation = dc["comparability_notes"]
    if contract_id == "DERIVED.ETERNAL.TAKE_RATE_NOV" and seg == "ETERNAL_QUICK_COMMERCE" and q_key(quarter) >= q_key("Q2FY26"):
        # From Q2FY26 Blinkit revenue includes the full value of goods sold (1P), so revenue / NOV is no longer a take rate
        result, limitation = None, "Not meaningful from Q2FY26: Blinkit revenue includes the value of goods sold (SB-ETERNAL-BLINKIT-1P)."
    return sanitize_for_json({"contract_id": contract_id, "segment_id": seg, "quarter": quarter, "formula": dc["formula"],
                              "rounding": dc["rounding_rule"], "unit": dc["unit"], "inputs": inputs, "result": result,
                              "status": "COMPUTED" if result is not None else "NOT_COMPUTABLE",
                              "missing_input_behaviour": dc["missing_input_behaviour"], "limitations": limitation,
                              "calculation_version": RULE_SET_VERSION})


def evidence_coverage(db_path: Optional[str] = None) -> Dict[str, Any]:
    with _conn(db_path) as c:
        q = lambda sql: c.execute(sql).fetchone()[0]
        out = {
            "source_documents": q("SELECT COUNT(*) FROM source_documents"),
            "physical_pages": q("SELECT COALESCE(SUM(total_pages),0) FROM source_documents"),
            "indexed_pages": q("SELECT COUNT(*) FROM source_pages"),
            "observations": q("SELECT COUNT(*) FROM metric_observations"),
            "verified_observations": q("SELECT COUNT(*) FROM metric_observations WHERE observation_type IN ('REPORTED','OCR_VERIFIED','DERIVED') AND validation_status IN ('PASSED','CORRECTED','RESTATED')"),
            "unverified_observations": q("SELECT COUNT(*) FROM metric_observations WHERE observation_type='MANAGEMENT_ESTIMATE'"),
            "corrected_observations": q("SELECT COUNT(DISTINCT observation_id) FROM data_quality_flags WHERE flag_id LIKE 'DQ-CORR-%' AND issue_code='CANONICAL_VALUE_CORRECTED'"),
            "derived_observations": q("SELECT COUNT(*) FROM metric_observations WHERE observation_type='DERIVED'"),
            "observations_missing_source_page": q("SELECT COUNT(*) FROM metric_observations mo LEFT JOIN source_pages sp ON sp.page_id=mo.source_page_id WHERE sp.page_id IS NULL"),
            "observations_without_contract": q("SELECT COUNT(*) FROM metric_observations mo WHERE NOT EXISTS (SELECT 1 FROM metric_contracts mc WHERE mc.observation_metric_id=mo.metric_id AND mc.segment_id=mo.segment_id)"),
            "derived_contracts": q("SELECT COUNT(*) FROM metric_contracts WHERE reporting_basis='DERIVED'"),
            "derived_contracts_missing_formula": q("SELECT COUNT(*) FROM metric_contracts WHERE reporting_basis='DERIVED' AND (formula IS NULL OR input_contracts IS NULL)"),
            "source_conflicts": q("SELECT COUNT(*) FROM source_conflicts"),
            "source_conflicts_open": q("SELECT COUNT(*) FROM source_conflicts WHERE resolution_status IS NULL OR resolution_status IN ('OPEN','PARTLY_RESOLVED')"),
        }
    docs = list_documents(db_path)
    out["documents_with_verified_pdf"] = sum(1 for d in docs if d["pdf_available"])
    return out


def list_documents(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with _conn(db_path) as c:
        docs = _rows(c, "SELECT d.*, (SELECT COUNT(*) FROM source_pages p WHERE p.document_id=d.document_id) AS indexed_pages, "
                        "(SELECT COUNT(*) FROM metric_observations o WHERE o.source_document_id=d.document_id) AS observation_count FROM source_documents d "
                        "ORDER BY company_id, document_id")
    for d in docs:
        d.pop("file_path", None)  # never expose local paths
        d["pdf_available"] = resolve_pdf(d["document_id"], _get_sqlite_path(db_path)) is not None
        d["pdf_url"] = f"/api/v1/evidence/documents/{d['document_id']}/pdf" if d["pdf_available"] else None
    return docs


# =================================================================================================
# Phase 13 - Comparability engine
# =================================================================================================
EVIDENCE_ADJUSTMENTS = {
    frozenset({"DERIVED.ETERNAL.ADJ_EBITDA_MARGIN_NOV", "SWIGGY.FOOD.ADJ_EBITDA_MARGIN"}): dict(
        name="Recompute Eternal food Adjusted EBITDA margin on GOV",
        formula="eternal_food_adj_ebitda / eternal_food_gov x 100",
        valid_periods=["Q1FY25", "Q2FY25", "Q3FY25", "Q4FY25", "Q1FY26"],
        inputs=["ETERNAL.FOOD.ADJ_EBITDA", "ETERNAL.FOOD.GOV"],
        limitations="Both margins are then on GOV, but GOV definitions differ in detail (ETERNAL-April2025-P28 vs SWIGGY-Q2FY27-P18) and segment cost allocation is company-specific. Eternal GOV is not disclosed after Q1FY26.",
        resolves_breaks=["SB-ETERNAL-MARGIN-BASIS"],
        cross_check="Eternal's own Annexure margin table shows food delivery Adjusted EBITDA margin as % of GOV (ETERNAL-Q1FY26-P12).",
    ),
}


def _value_for(c, contract: Dict[str, Any], quarter: Optional[str], segment: Optional[str]) -> Tuple[Optional[float], Optional[str], str]:
    if not quarter:
        return None, None, "NO_PERIOD"
    if contract["reporting_basis"] == "DERIVED":
        d = derived_value(contract["contract_id"], quarter, segment)
        return d.get("result"), None, d.get("status", "NOT_COMPUTABLE")
    o = observation_value(contract, quarter, c)
    if o is None:
        return None, None, "NOT_DISCLOSED"
    if o["observation_type"] == "MANAGEMENT_ESTIMATE":
        return None, o["source_page_id"], "UNVERIFIED_EXCLUDED"
    return o["value"], o["source_page_id"], "REPORTED"


def _denominator(contract: Dict[str, Any]) -> Optional[str]:
    u = (contract.get("unit") or "")
    if "%" in u:
        m = re.search(r"of (.+)$", u)
        return (m.group(1) if m else contract.get("denominator") or "").strip().upper() or None
    return None


def _order_value_kind(contract: Dict[str, Any]) -> Optional[str]:
    if contract.get("metric_category") != "ORDER_VALUE":
        return None
    k = contract["contract_id"].split(".")[-1]
    return k if k in ("GOV", "NOV") else None


def _breaks_for(c, contract_id: str) -> List[Dict[str, Any]]:
    return [b for b in _rows(c, "SELECT * FROM structural_breaks WHERE detection_method = 'CURATED'")
            if contract_id in json.loads(b["affected_contracts"])]


def evaluate_comparison(contract_a: str, contract_b: str, period_a: Optional[str] = None, period_b: Optional[str] = None,
                        segment_a: Optional[str] = None, segment_b: Optional[str] = None, persist: bool = True,
                        db_path: Optional[str] = None) -> Dict[str, Any]:
    """Rule-based, dimension-by-dimension comparability evaluation. The weakest dimension decides the verdict."""
    with _conn(db_path) as c:
        A, B = _contract(c, contract_a), _contract(c, contract_b)
        if not A or not B:
            return {"error": "Unknown contract", "contract_a": contract_a, "contract_b": contract_b}
        seg_a, seg_b = segment_a or A["segment_id"], segment_b or B["segment_id"]
        unit_a, unit_b = A["unit"], B["unit"]
        va, pa_page, sa = _value_for(c, A, period_a, seg_a)
        vb, pb_page, sb = _value_for(c, B, period_b, seg_b)
        rule = None
        if A["observation_metric_id"] and B["observation_metric_id"]:
            r = c.execute("SELECT * FROM comparability_rules WHERE (metric_a_id=? AND metric_b_id=?) OR (metric_a_id=? AND metric_b_id=?)",
                          (A["observation_metric_id"], B["observation_metric_id"], B["observation_metric_id"], A["observation_metric_id"])).fetchone()
            rule = dict(r) if r else None
        breaks_a, breaks_b = _breaks_for(c, A["contract_id"]), _breaks_for(c, B["contract_id"])
    same_company = A["company_id"] == B["company_id"]
    dims = []

    def dim(name, cap, finding, evidence=None):
        dims.append({"dimension": name, "cap": cap, "finding": finding, "evidence": evidence})

    dim("1 Metric definition", "COMPARABLE" if A["metric_category"] == B["metric_category"] else "BLOCKED",
        f"{A['metric_category']} vs {B['metric_category']}" + ("" if A["metric_category"] == B["metric_category"] else ": different kinds of metric"),
        [A["source_page_id"], B["source_page_id"]])
    oa, ob = _order_value_kind(A), _order_value_kind(B)
    if oa and ob and oa != ob:  # added 2026-12-01: GOV and NOV are different measures for every segment, not only food
        dim("1b Order value measure", "BLOCKED", f"{oa} vs {ob}: GOV is gross of discounts, NOV is net of discounts; they measure different things",
            [A["source_page_id"], B["source_page_id"]])
    ta, tb = SEGMENT_TYPE.get(seg_a, seg_a), SEGMENT_TYPE.get(seg_b, seg_b)
    dim("2 Business segment", "COMPARABLE" if ta == tb else "BLOCKED", f"{ta} vs {tb}")
    dim("3 Numerator", "COMPARABLE" if (A["numerator"] or "") == (B["numerator"] or "") else "DIRECTIONAL_ONLY",
        "Same stated numerator" if (A["numerator"] or "") == (B["numerator"] or "") else "Numerators are worded differently in each company's definition")
    da, db_ = _denominator(A), _denominator(B)
    if da or db_:
        dim("4 Denominator", "COMPARABLE" if da == db_ else "BLOCKED", f"{da or 'none'} vs {db_ or 'none'}")
    else:
        dim("4 Denominator", "COMPARABLE", "Not a ratio")
    dim("5 Unit", "COMPARABLE" if A["unit"] == B["unit"] else "BLOCKED", f"{A['unit']} vs {B['unit']}")
    dim("6 Currency", "COMPARABLE" if (A["currency"] or "") == (B["currency"] or "") else "BLOCKED", f"{A['currency'] or 'n/a'} vs {B['currency'] or 'n/a'}")
    if same_company:
        dim("7 Reporting period", "COMPARABLE", f"Time comparison {period_a} -> {period_b}")
    else:
        dim("7 Reporting period", "COMPARABLE" if period_a == period_b else "BLOCKED",
            f"{period_a} vs {period_b}" + ("" if period_a == period_b else ": cross-company comparison needs the same quarter"))
    dim("8 Reporting frequency", "COMPARABLE" if A["reporting_frequency"] == B["reporting_frequency"] else "BLOCKED",
        f"{A['reporting_frequency']} vs {B['reporting_frequency']}")
    # 9-11 accounting treatment, business model and consolidation scope: structural breaks
    hit = []
    for b in breaks_a + breaks_b:
        periods = json.loads(b["affected_periods"] or "[]")
        if same_company and A["contract_id"] == B["contract_id"] and period_a and period_b:
            lo, hi = sorted([period_a, period_b], key=q_key)
            crosses = q_key(lo) < q_key(b["effective_period"]) <= q_key(hi)
            if crosses:
                hit.append((b, "BLOCKED" if b["materiality"] == "HIGH" else "DIRECTIONAL_ONLY", f"crosses {b['break_id']} effective {b['effective_period']}"))
        elif not same_company and ((period_a in periods and b in breaks_a) or (period_b in periods and b in breaks_b)):
            hit.append((b, "BLOCKED" if b["materiality"] == "HIGH" else "DIRECTIONAL_ONLY", f"{b['break_id']} affects {b['effective_period']}+"))
    if hit:
        for b, cap, msg in hit:
            dim("9-11 Accounting / business model / scope (structural break)", cap, f"{msg}: {b['comparison_restrictions']}", [b["evidence_page_id"]])
    else:
        dim("9-11 Accounting / business model / scope (structural break)", "COMPARABLE", "No verified structural break applies to these periods")
    same_def = (A["definition"] or "") == (B["definition"] or "")
    dim("12 Inclusion and exclusion rules", "COMPARABLE" if same_def else "DIRECTIONAL_ONLY",
        "Identical definition" if same_def else "Definitions differ in wording; equivalence of inclusions/exclusions is not established")
    in_a = not A["valid_to"] or (period_a and q_key(period_a) <= q_key(A["valid_to"]))
    in_b = not B["valid_to"] or (period_b and q_key(period_b) <= q_key(B["valid_to"]))
    dim("13 Definition validity", "COMPARABLE" if in_a and in_b else "BLOCKED",
        "Periods within definition validity" if in_a and in_b else "A period is outside a definition's validity (metric discontinued)")
    rel_cap = "COMPARABLE"
    rel_msg = []
    for x in (A, B):
        if x["status"] == "UNVERIFIED" or x["reporting_basis"] == "UNVERIFIED_ESTIMATE":
            rel_cap = "BLOCKED"
            rel_msg.append(f"{x['contract_id']} is unverified")
        elif x["status"] == "DEFINITION_PARTIAL" and rel_cap != "BLOCKED":
            rel_cap = "DIRECTIONAL_ONLY"
            rel_msg.append(f"{x['contract_id']} has only a partial definition in the corpus")
    dim("14 Source reliability", rel_cap, "; ".join(rel_msg) or "Both definitions sourced")
    avail = va is not None and vb is not None
    dim("15 Data availability", "COMPARABLE" if avail else "BLOCKED", f"A: {sa}, B: {sb}")
    # Explicit reviewed rule for this pair (cross-company); none means never better than directional
    if not same_company:
        if rule:
            rv = TIER_TO_VERDICT[rule["comparability_tier"]]
            # A reviewed rule records the definition comparison; text-wording differences no longer cap the verdict on their own
            for d in dims:
                if d["dimension"].startswith(("3 ", "12 ")) and d["cap"] != "BLOCKED":
                    d["cap"] = rv if VERDICT_ORDER.index(rv) > VERDICT_ORDER.index("COMPARABLE") else "COMPARABLE"
                    d["finding"] += f" (reviewed in {rule['rule_id']})"
            dim("Reviewed rule", rv, f"{rule['rule_id']}: {rule['methodology_caveats']}")
        elif frozenset({A["contract_id"], B["contract_id"]}) not in EVIDENCE_ADJUSTMENTS:
            dim("Reviewed rule", "DIRECTIONAL_ONLY", "No reviewed rule for this pair: similar names are not evidence of equivalence")

    adjustment = None
    adj = EVIDENCE_ADJUSTMENTS.get(frozenset({A["contract_id"], B["contract_id"]}))
    if adj:
        eternal_is_a = A["company_id"] == "ETERNAL"
        e_period = period_a if eternal_is_a else period_b
        with _conn(db_path) as c:
            ins = [_value_for(c, _contract(c, i), e_period, None) for i in adj["inputs"]]
        ok = e_period in adj["valid_periods"] and all(v[0] is not None for v in ins)
        adjusted = round(ins[0][0] / ins[1][0] * 100, 2) if ok else None
        adjustment = {"name": adj["name"], "formula": adj["formula"], "cross_check": adj.get("cross_check"), "inputs": [{"contract_id": i, "value": v[0], "source_page_id": v[1]} for i, v in zip(adj["inputs"], ins)],
                      "adjusted_value": adjusted, "applies": ok, "limitations": adj["limitations"]}
        # replace the denominator/definition failures with the adjustment result
        resolved = adj.get("resolves_breaks", [])
        dims[:] = [d for d in dims if not d["dimension"].startswith(("1 ", "3 ", "4 ", "5 ", "12 "))
                   and not (d["dimension"].startswith("9-11") and ok and any(rb in d["finding"] for rb in resolved))]
        dim("Adjustment", "COMPARABLE_AFTER_ADJUSTMENT" if ok else "BLOCKED",
            f"{adj['name']}: " + (f"adjusted Eternal value {adjusted}% of GOV" if ok else f"not possible for {e_period} (inputs not disclosed)"))
        if ok:
            if eternal_is_a:
                va, unit_a = adjusted, "% of GOV (adjusted)"
            else:
                vb, unit_b = adjusted, "% of GOV (adjusted)"
    verdict = max((d["cap"] for d in dims), key=VERDICT_ORDER.index)
    allowed = {"COMPARABLE": "Direct numerical comparison, difference and ratio of the two values.",
               "COMPARABLE_AFTER_ADJUSTMENT": "Comparison of the adjusted values only, with the stated limitations.",
               "DIRECTIONAL_ONLY": "Compare direction and trend; do not compute or rank a precise gap.",
               "BLOCKED": "None: present the values separately, if at all."}[verdict]
    prohibited = {"COMPARABLE": "Ignoring the stated definitions.",
                  "COMPARABLE_AFTER_ADJUSTMENT": "Comparing the unadjusted values; describing the result as directly comparable.",
                  "DIRECTIONAL_ONLY": "Exact gaps, percentage differences or rankings on level.",
                  "BLOCKED": "Any subtraction, ratio, ranking, chart overlay or conclusion drawn from these two values together."}[verdict]
    result = {
        "evaluation_id": f"CMP-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}",
        "rule_set_version": RULE_SET_VERSION, "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "metric_a": {"contract_id": A["contract_id"], "name": A["metric_name"], "company": A["company_id"], "segment": seg_a, "period": period_a,
                     "value": va, "unit": unit_a, "denominator": da, "value_status": sa, "source_page_id": pa_page, "definition_page": A["source_page_id"]},
        "metric_b": {"contract_id": B["contract_id"], "name": B["metric_name"], "company": B["company_id"], "segment": seg_b, "period": period_b,
                     "value": vb, "unit": unit_b, "denominator": db_, "value_status": sb, "source_page_id": pb_page, "definition_page": B["source_page_id"]},
        "verdict": verdict, "rules_evaluated": dims,
        "compatibility_findings": [d for d in dims if d["cap"] == "COMPARABLE"],
        "incompatibility_findings": [d for d in dims if d["cap"] != "COMPARABLE"],
        "adjustment": adjustment, "gap": (round(va - vb, 2) if verdict in ("COMPARABLE", "COMPARABLE_AFTER_ADJUSTMENT") and va is not None and vb is not None else None),
        "allowed_interpretation": allowed, "prohibited_interpretation": prohibited,
        "limitations": "; ".join(filter(None, [A["comparability_notes"], B["comparability_notes"], adjustment["limitations"] if adjustment else None])),
    }
    result = sanitize_for_json(result)
    if persist:
        with _conn(db_path) as c:
            c.execute("INSERT INTO comparability_evaluations VALUES (?,?,?,?,?,?,?,?,?)",
                      (result["evaluation_id"], A["contract_id"], B["contract_id"], period_a, period_b, verdict, RULE_SET_VERSION,
                       json.dumps(result), result["evaluated_at"]))
    return result


def evaluation_history(limit: int = 50, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    with _conn(db_path) as c:
        rows = _rows(c, "SELECT evaluation_id, contract_a, contract_b, period_a, period_b, verdict, rule_set_version, evaluated_at "
                        "FROM comparability_evaluations ORDER BY evaluated_at DESC LIMIT ?", (limit,))
    return rows


# =================================================================================================
# Phase 14 - Definition drift
# =================================================================================================
def list_breaks(company: Optional[str] = None, status: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    sql, args = "SELECT * FROM structural_breaks WHERE 1=1", []
    if company:
        sql += " AND upper(company_id)=upper(?)"
        args.append(company)
    if status:
        sql += " AND verification_status=?"
        args.append(status)
    with _conn(db_path) as c:
        rows = _rows(c, sql, args)
        versions = _rows(c, "SELECT contract_id, version, valid_from, valid_to, break_id FROM metric_contract_versions WHERE break_id IS NOT NULL")
    for r in rows:
        r["affected_contracts"] = json.loads(r["affected_contracts"])
        r["affected_periods"] = json.loads(r["affected_periods"] or "[]")
        r["linked_versions"] = [v for v in versions if v["break_id"] == r["break_id"]]
        r["evidence_pdf_page"] = int(r["evidence_page_id"].rsplit("-P", 1)[1]) if r["evidence_page_id"] else None
    rows.sort(key=lambda r: (q_key(r["effective_period"]), r["detection_method"] != "CURATED"))
    return sanitize_for_json(rows)


# =================================================================================================
# Phase 16 - Historical analysis
# =================================================================================================
def historical_series(contract_id: str, segment_id: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    with _conn(db_path) as c:
        ct = _contract(c, contract_id)
        if not ct:
            return {"error": "Unknown contract"}
        points = []
        if ct["reporting_basis"] != "DERIVED" and ct.get("observation_metric_id"):
            # one query for the whole series and one for its corrections (2026-12-02 performance fix)
            obs = {r["fiscal_quarter"] + r["fiscal_year"]: dict(r) for r in c.execute(
                "SELECT * FROM metric_observations WHERE metric_id=? AND segment_id=?", (ct["observation_metric_id"], ct["segment_id"]))}
            corrected = {r[0] for r in c.execute(
                "SELECT f.observation_id FROM data_quality_flags f JOIN metric_observations o ON o.observation_id=f.observation_id "
                "WHERE f.issue_code='CANONICAL_VALUE_CORRECTED' AND o.metric_id=? AND o.segment_id=?", (ct["observation_metric_id"], ct["segment_id"]))}
        else:
            obs, corrected = {}, set()
        for q in QUARTERS:
            if ct["reporting_basis"] == "DERIVED":
                d = derived_value(contract_id, q, segment_id, db_path)
                points.append({"quarter": q, "value": d.get("result"), "evidence_class": "DERIVED" if d.get("result") is not None else "UNAVAILABLE",
                               "inputs": d.get("inputs"), "observation_id": None, "source_page_id": None})
            else:
                o = obs.get(q)
                usable = o is not None and o["observation_type"] != "MANAGEMENT_ESTIMATE"
                points.append({"quarter": q, "value": o["value"] if usable else None, "evidence_class": evidence_class(o, bool(o) and o["observation_id"] in corrected),
                               "observation_id": o["observation_id"] if o else None, "source_page_id": o["source_page_id"] if o else None})
        breaks = _breaks_for(c, contract_id)
    return sanitize_for_json({"contract": ct, "segment_id": segment_id or ct["segment_id"], "points": points,
                              "break_markers": [{"break_id": b["break_id"], "effective_period": b["effective_period"], "materiality": b["materiality"],
                                                 "restriction": b["comparison_restrictions"]} for b in breaks]})


def historical_variance(contract_id: str, from_q: str, to_q: str, segment_id: Optional[str] = None, db_path: Optional[str] = None) -> Dict[str, Any]:
    s = historical_series(contract_id, segment_id, db_path)
    if "error" in s:
        return s
    pts = {p["quarter"]: p for p in s["points"]}
    a, b = pts.get(from_q), pts.get(to_q)
    crossing = [m for m in s["break_markers"] if q_key(from_q) < q_key(m["effective_period"]) <= q_key(to_q)]
    blocked = any(m["materiality"] == "HIGH" for m in crossing)
    va, vb = (a or {}).get("value"), (b or {}).get("value")
    unit = s["contract"]["unit"]
    is_ratio = "%" in unit
    change = None
    if va is not None and vb is not None and not blocked:
        change = {"absolute": round(vb - va, 4), "unit": ("percentage points" if is_ratio else unit),
                  "percent": (round((vb - va) / abs(va) * 100, 2) if (va not in (0, None) and not is_ratio) else None),
                  "bps": (round((vb - va) * 100, 1) if is_ratio else None)}
    status = "BLOCKED_BY_STRUCTURAL_BREAK" if blocked else ("DIRECTIONAL_ONLY" if crossing else ("COMPUTED" if change else "NOT_COMPUTABLE"))
    return sanitize_for_json({"contract_id": contract_id, "from": from_q, "to": to_q, "from_value": va, "to_value": vb, "unit": unit,
                              "change": change, "status": status, "breaks_crossed": crossing,
                              "inputs": [a, b], "note": "Mathematical change only; it does not explain causes."})


def decompose_gov(company: str, segment_id: str, from_q: str, to_q: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Exact V = Q x P decomposition where V = GOV, Q = orders and P = GOV per order (derived from V and Q so the identity holds)."""
    if company.upper() != "SWIGGY" or segment_id != "SWIGGY_QUICK_COMMERCE":
        return {"status": "NOT_AVAILABLE", "reason": "Order counts are disclosed only for Instamart in the database; Eternal does not disclose orders."}
    with _conn(db_path) as c:
        g, o = _contract(c, "SWIGGY.QC.GOV"), _contract(c, "SWIGGY.QC.ORDERS")
        V0, V1 = observation_value(g, from_q, c), observation_value(g, to_q, c)
        Q0, Q1 = observation_value(o, from_q, c), observation_value(o, to_q, c)
    if not all([V0, V1, Q0, Q1]):
        return {"status": "NOT_COMPUTABLE", "reason": "Missing inputs"}
    v0, v1, q0, q1 = V0["value"] * 1e7, V1["value"] * 1e7, Q0["value"] * 1e6, Q1["value"] * 1e6
    p0, p1 = v0 / q0, v1 / q1
    vol, price, inter = p0 * (q1 - q0), q0 * (p1 - p0), (q1 - q0) * (p1 - p0)
    total = v1 - v0
    cr = lambda x: round(x / 1e7, 2)
    return sanitize_for_json({
        "status": "COMPUTED", "identity": "dV = P0 x dQ + Q0 x dP + dQ x dP", "V": "Instamart GOV (INR crore)", "Q": "Instamart orders",
        "P": "GOV per order (INR) = GOV / orders (derived, so the identity holds exactly; differs slightly from the rounded reported AOV)",
        "from": from_q, "to": to_q, "inputs": [V0, V1, Q0, Q1],
        "volume_effect_cr": cr(vol), "price_effect_cr": cr(price), "interaction_cr": cr(inter), "total_change_cr": cr(total),
        "reconciles": abs((vol + price + inter) - total) < 1, "gov_per_order_from": round(p0, 2), "gov_per_order_to": round(p1, 2),
        "interpretation": "Mathematical contribution only; not a causal explanation.",
    })


# =================================================================================================
# Phase 17 - Management commitments
# =================================================================================================
STATUSES = ["DELIVERED", "PARTIALLY_DELIVERED", "NOT_DELIVERED", "IN_PROGRESS", "PENDING_EVALUATION", "NOT_MEASURABLE", "INSUFFICIENT_EVIDENCE"]
EVALUABLE = ("DELIVERED", "PARTIALLY_DELIVERED", "NOT_DELIVERED")


def list_commitments(company: Optional[str] = None, segment: Optional[str] = None, status: Optional[str] = None,
                     ctype: Optional[str] = None, search: Optional[str] = None, include_legacy: bool = False,
                     db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    sql, args = "SELECT * FROM commitments WHERE 1=1", []
    if not include_legacy:
        sql += " AND commitment_id NOT LIKE 'LEGACY-%'"
    for col, val in (("company_id", company), ("business_segment", segment), ("evaluation_status", status), ("commitment_type", ctype)):
        if val:
            sql += f" AND upper({col})=upper(?)"
            args.append(val)
    if search:
        sql += " AND (lower(original_statement) LIKE ? OR lower(commitment_title) LIKE ?)"
        args += [f"%{search.lower()}%"] * 2
    with _conn(db_path) as c:
        rows = _rows(c, sql + " ORDER BY company_id, commitment_id", args)
    for r in rows:
        r["source_pdf_url"] = (f"/api/v1/evidence/documents/{r['source_document_id']}/pdf#page={r['physical_pdf_page']}"
                               if r["source_document_id"] and r["verification_status"] == "STATEMENT_LOCATED_ON_PAGE" else None)
    return sanitize_for_json(rows)


def commitments_summary(db_path: Optional[str] = None) -> Dict[str, Any]:
    out = {}
    for comp in ("ETERNAL", "SWIGGY"):
        rows = list_commitments(company=comp, db_path=db_path)
        counts = {s: sum(1 for r in rows if r["evaluation_status"] == s) for s in STATUSES}
        evaluable = sum(counts[s] for s in EVALUABLE)
        out[comp] = {"identified": len(rows), "counts": counts, "evaluable": evaluable, "delivered": counts["DELIVERED"],
                     "statement": f"{counts['DELIVERED']} of {evaluable} evaluable commitments delivered "
                                  f"({counts['PARTIALLY_DELIVERED']} partially, {counts['NOT_DELIVERED']} not delivered); "
                                  f"{len(rows) - evaluable} of {len(rows)} identified are not yet evaluable.",
                     "delivery_rate_pct": round(counts["DELIVERED"] / evaluable * 100, 1) if evaluable else None}
    with _conn(db_path) as c:
        out["legacy_unverified_records"] = c.execute("SELECT COUNT(*) FROM commitments WHERE commitment_id LIKE 'LEGACY-%'").fetchone()[0]
    out["scope_note"] = ("Commitments identified from the 14 archived disclosures with the exact statement located on the cited page. "
                         "This is not every commitment either company has made.")
    return out


# =================================================================================================
# Shared status
# =================================================================================================
def research_status(db_path: Optional[str] = None) -> Dict[str, Any]:
    v = validate_registry(db_path)
    cov = evidence_coverage(db_path)
    with _conn(db_path) as c:
        q = lambda sql: c.execute(sql).fetchone()[0]
        status = {
            "metric_contracts": q("SELECT COUNT(*) FROM metric_contracts"),
            "contracts_with_definition_source": q("SELECT COUNT(*) FROM metric_contracts WHERE source_page_id IS NOT NULL"),
            "contracts_partial_or_unverified": q("SELECT COUNT(*) FROM metric_contracts WHERE status IN ('DEFINITION_PARTIAL','UNVERIFIED','NO_OBSERVATIONS')"),
            "registry_validation_errors": v["errors"],
            "comparability_rules": q("SELECT COUNT(*) FROM comparability_rules"),
            "comparability_evaluations_recorded": q("SELECT COUNT(*) FROM comparability_evaluations"),
            "verified_structural_breaks": q("SELECT COUNT(*) FROM structural_breaks WHERE verification_status='SOURCE_VERIFIED'"),
            "unreviewed_break_candidates": q("SELECT COUNT(*) FROM structural_breaks WHERE verification_status='CANDIDATE'"),
            "break_candidates_linked_to_verified_break": q("SELECT COUNT(*) FROM structural_breaks WHERE verification_status='LINKED_TO_VERIFIED_BREAK'"),
            "break_candidates_rejected": q("SELECT COUNT(*) FROM structural_breaks WHERE verification_status='REJECTED_CANDIDATE'"),
            "break_candidates_need_evidence": q("SELECT COUNT(*) FROM structural_breaks WHERE verification_status IN ('REQUIRES_FURTHER_EVIDENCE','UNRESOLVED')"),
            "commitments_identified": q("SELECT COUNT(*) FROM commitments WHERE commitment_id NOT LIKE 'LEGACY-%'"),
            "commitments_evaluable": q("SELECT COUNT(*) FROM commitments WHERE evaluation_status IN ('DELIVERED','PARTIALLY_DELIVERED','NOT_DELIVERED')"),
        }
    status.update({f"evidence_{k}": val for k, val in cov.items()})
    return status
