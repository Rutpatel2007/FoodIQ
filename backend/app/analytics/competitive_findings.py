"""
FoodIQ Competitive Intelligence Findings Engine.

Rewritten 2026-12-01 (Phase 11). Every number in a finding is computed at request time from the canonical
database (`metrics` table materialised from metric_observations) and every input carries its source document
and physical PDF page. Statements that are not calculations are labelled [ANALYST INTERPRETATION] or
[HYPOTHESIS]. The previous static version (hard-coded values, several of which contradicted the filings) is
preserved in archive/phase11_pre_correction_20261201/competitive_findings.py.

Evidence tiers: REPORTED FACT, DERIVED FACT, MANAGEMENT EXPLANATION, ANALYST INTERPRETATION, HYPOTHESIS,
UNVERIFIED / INSUFFICIENT EVIDENCE.
"""

import sqlite3
from typing import Dict, List, Optional, Any

import numpy as np
import pandas as pd
from scipy import stats

from backend.app.analytics.repository import get_analytical_df, sanitize_for_json, _get_sqlite_path

DAYS_PER_QUARTER = 91.25  # stated convention (365 / 4) for per-store-day averages


def _q_key(q: str):
    return (int(q[4:]), int(q[1]))


class _Data:
    def __init__(self, db_path: Optional[str] = None):
        self.df = get_analytical_df(db_path)
        self.quarters = sorted(self.df["quarter"].unique().tolist(), key=_q_key)
        self.first, self.latest = self.quarters[0], self.quarters[-1]
        with sqlite3.connect(_get_sqlite_path(db_path)) as conn:
            self.lineage = {}
            for m, fy, fq, seg, doc, page in conn.execute(
                    "SELECT metric_id, fiscal_year, fiscal_quarter, segment_id, source_document_id, source_page_id FROM metric_observations"):
                self.lineage[(m, fq + fy, seg)] = (doc, page)

    def v(self, company: str, segment: str, quarter: str, col: str) -> Optional[float]:
        sub = self.df[(self.df.company == company) & (self.df.segment == segment) & (self.df.quarter == quarter)]
        if sub.empty or pd.isna(sub.iloc[0][col]):
            return None
        return float(sub.iloc[0][col])

    def cite(self, metric_id: str, quarter: str, segment: Optional[str] = None) -> Optional[Dict[str, str]]:
        if segment:
            hit = self.lineage.get((metric_id, quarter, segment))
        else:
            hits = [v for (m, q, _), v in self.lineage.items() if m == metric_id and q == quarter]
            hit = hits[0] if len(hits) == 1 else None  # ambiguous across segments -> no citation rather than a wrong one
        if not hit:
            return None
        doc, page = hit
        return {"document_id": doc, "page": page.rsplit("-", 1)[1] if page else None, "page_id": page, "metric_id": metric_id, "quarter": quarter}


def _pct(a: Optional[float], b: Optional[float]) -> Optional[float]:
    return None if a is None or b in (None, 0) else (a - b) / b * 100.0


def _fmt(x: Optional[float], nd: int = 0, prefix: str = "", suffix: str = "") -> str:
    return "n/a" if x is None else f"{prefix}{x:,.{nd}f}{suffix}"


def _pages_text(cites: List[Optional[Dict[str, str]]]) -> str:
    seen = []
    for c in cites:
        if c and c["page_id"] not in seen:
            seen.append(c["page_id"])
    return "; ".join(seen) if seen else "n/a"


def _f1(d: _Data) -> Dict[str, Any]:
    q0, q1 = d.first, d.latest
    n0, n1 = d.v("Eternal", "QuickCommerce", q0, "nov_cr"), d.v("Eternal", "QuickCommerce", q1, "nov_cr")
    s0, s1 = d.v("Eternal", "QuickCommerce", q0, "dark_stores"), d.v("Eternal", "QuickCommerce", q1, "dark_stores")
    tp = lambda n, s: (n * 1e7) / (s * DAYS_PER_QUARTER) if n is not None and s else None
    t0, t1 = tp(n0, s0), tp(n1, s1)
    cites = [d.cite("eternal_qcomm_nov", q0), d.cite("eternal_qcomm_darkstores", q0), d.cite("eternal_qcomm_nov", q1), d.cite("eternal_qcomm_darkstores", q1)]
    return {
        "finding_id": "FINDING-001",
        "title": "Blinkit Store Expansion vs. Store-Level Throughput Maturation",
        "research_question": "Is Blinkit's store expansion accompanied by higher NOV per store-day?",
        "company_or_segment_affected": "Eternal / Quick Commerce (Blinkit)",
        "epistemic_evidence_label": "DERIVED FACT",
        "supporting_metrics": ["dark_stores", "nov_cr", "nov_per_store_day_inr"],
        "supporting_source_observations": [
            {"quarter": q0, "stores": s0, "nov_cr": n0, "derived_throughput_store_day": round(t0) if t0 else None},
            {"quarter": q1, "stores": s1, "nov_cr": n1, "derived_throughput_store_day": round(t1) if t1 else None},
        ],
        "source_citations": [c for c in cites if c],
        "exact_source_pages": _pages_text(cites),
        "derived_calculations": (
            f"NOV per store-day = NOV x 10^7 / (period-end stores x {DAYS_PER_QUARTER} days). "
            f"{q0}: NOV {_fmt(n0, 1, '₹', ' Cr')} over {_fmt(s0)} stores = {_fmt(t0, 0, '₹')} per store-day. "
            f"{q1}: NOV {_fmt(n1, 1, '₹', ' Cr')} over {_fmt(s1)} stores = {_fmt(t1, 0, '₹')} per store-day "
            f"({_fmt(_pct(t1, t0), 1, '', '%')} change; stores {_fmt(_pct(s1, s0), 1, '', '%')}, NOV {_fmt(_pct(n1, n0), 1, '', '%')}). "
            "Period-end store counts overstate the stores open for the whole quarter, so this is a lower-bound average."
        ),
        "comparability_status": "LEVEL_1 (single company, same metric over time)",
        "supporting_evidence": f"[REPORTED FACT] Store counts and NOV from the cited pages. [DERIVED FACT] Throughput change {_fmt(_pct(t1, t0), 1, '', '%')}.",
        "counter_evidence": "[UNVERIFIED / INSUFFICIENT EVIDENCE] Average stores open during each quarter and store-level NOV are not disclosed.",
        "management_explanation": "Not used in this calculation.",
        "analyst_interpretation": "[ANALYST INTERPRETATION] Aggregate NOV has grown faster than the period-end store count; store-level maturity cannot be observed directly.",
        "confidence_level": "HIGH (arithmetic on reported values)",
        "limitations": "Uses period-end stores and a fixed 91.25-day quarter; Q1FY25, Q2FY25 and Q4FY25 store counts are derived from reported counts minus reported net additions.",
        "follow_up_questions": "Does Eternal disclose average operating stores or store cohorts?",
    }


def _f2(d: _Data) -> Dict[str, Any]:
    q = d.latest
    s_st, b_st = d.v("Swiggy", "QuickCommerce", q, "dark_stores"), d.v("Eternal", "QuickCommerce", q, "dark_stores")
    s_ord, s_opd = d.v("Swiggy", "QuickCommerce", q, "total_orders_mn"), d.v("Swiggy", "QuickCommerce", q, "orders_per_dark_store_per_day")
    implied = (s_ord * 1e6) / (s_st * DAYS_PER_QUARTER) if s_ord and s_st else None
    cites = [d.cite("swiggy_active_dark_stores_exit", q, "SWIGGY_QUICK_COMMERCE"), d.cite("swiggy_total_orders_mn", q, "SWIGGY_QUICK_COMMERCE"), d.cite("swiggy_orders_per_dark_store_per_day", q, "SWIGGY_QUICK_COMMERCE"), d.cite("eternal_qcomm_darkstores", q)]
    return {
        "finding_id": "FINDING-002",
        "title": "Instamart vs. Blinkit Network Productivity & Denominator Distortion",
        "research_question": "Can store productivity be compared between Instamart and Blinkit?",
        "company_or_segment_affected": "Quick Commerce (Instamart vs Blinkit)",
        "epistemic_evidence_label": "DERIVED FACT",
        "supporting_metrics": ["dark_stores", "orders_mn", "orders_per_dark_store_per_day"],
        "supporting_source_observations": [
            {"quarter": q, "company": "Swiggy", "reported_orders_per_store_day": s_opd, "period_end_stores": s_st, "orders_mn": s_ord},
            {"quarter": q, "company": "Eternal", "period_end_stores": b_st, "orders_mn": None},
        ],
        "source_citations": [c for c in cites if c],
        "exact_source_pages": _pages_text(cites),
        "derived_calculations": (
            f"{q}: Swiggy reports {_fmt(s_opd)} orders per store per day. Orders of {_fmt(s_ord, 1)} mn over "
            f"{_fmt(s_st)} period-end stores x {DAYS_PER_QUARTER} days = {_fmt(implied)} orders per store-day "
            "(difference reflects Swiggy's own store-day denominator). Blinkit's order count is undisclosed, so no "
            f"Blinkit orders-per-store figure exists. Store counts: Blinkit {_fmt(b_st)} vs Instamart {_fmt(s_st)} "
            f"({_fmt(b_st / s_st if b_st and s_st else None, 2, '', 'x')})."
        ),
        "comparability_status": "LEVEL_3_DIRECTIONALLY_COMPARABLE",
        "supporting_evidence": "[REPORTED FACT] Store counts and Swiggy's orders-per-store metric from the cited pages. [DERIVED FACT] Implied orders per period-end store-day.",
        "counter_evidence": "[UNVERIFIED / INSUFFICIENT EVIDENCE] Blinkit orders and both companies' average operating stores are not disclosed.",
        "management_explanation": "Swiggy reports orders per store per day on its own operating store-day basis.",
        "analyst_interpretation": "[ANALYST INTERPRETATION] Store counts can be compared directionally; productivity cannot be compared because Blinkit does not disclose orders.",
        "confidence_level": "MEDIUM (one side undisclosed)",
        "limitations": "Store sizes and store-day definitions differ between companies.",
        "follow_up_questions": "Will Eternal disclose Blinkit order volumes?",
    }


def _f3(d: _Data) -> Dict[str, Any]:
    q = d.latest
    e_tr, e_basis = d.v("Eternal", "Food", q, "take_rate_pct"), "Adjusted Revenue / NOV"
    s_tr = d.v("Swiggy", "Food", q, "take_rate_pct")
    cites = [d.cite("eternal_food_adj_rev", q), d.cite("eternal_food_nov", q), d.cite("swiggy_adjusted_revenue_cr", q, "SWIGGY_FOOD"), d.cite("swiggy_gov_cr", q, "SWIGGY_FOOD")]
    return {
        "finding_id": "FINDING-003",
        "title": "Food Delivery Monetisation Asymmetry and Comparable Scope",
        "research_question": "Can food-delivery take rates be compared between Eternal and Swiggy?",
        "company_or_segment_affected": "Food Delivery (Eternal vs Swiggy)",
        "epistemic_evidence_label": "DERIVED FACT",
        "supporting_metrics": ["adj_revenue_cr", "nov_cr", "gov_cr", "take_rate_pct"],
        "supporting_source_observations": [
            {"quarter": q, "company": "Eternal", "take_rate_pct": e_tr, "take_rate_basis": e_basis, "nov_cr": d.v("Eternal", "Food", q, "nov_cr"), "adj_revenue_cr": d.v("Eternal", "Food", q, "adj_revenue_cr")},
            {"quarter": q, "company": "Swiggy", "take_rate_pct": s_tr, "take_rate_basis": "Adjusted Revenue / GOV", "gov_cr": d.v("Swiggy", "Food", q, "gov_cr"), "adj_revenue_cr": d.v("Swiggy", "Food", q, "adj_revenue_cr")},
        ],
        "source_citations": [c for c in cites if c],
        "exact_source_pages": _pages_text(cites),
        "derived_calculations": (
            f"{q}: Eternal food Adjusted Revenue / NOV = {_fmt(e_tr, 2, '', '%')}; Swiggy food Adjusted Revenue / GOV = {_fmt(s_tr, 2, '', '%')}. "
            "Eternal does not report food GOV after Q1FY26 and Swiggy does not report food NOV, so no common denominator exists; "
            "the two ratios are shown side by side and no spread is computed."
        ),
        "comparability_status": "LEVEL_4_INCOMPARABLE (different denominators: NOV vs GOV)",
        "supporting_evidence": "[DERIVED FACT] Both ratios computed from reported Adjusted Revenue and each company's own order-value measure.",
        "counter_evidence": "[HYPOTHESIS] Differences in delivery-fee and discount presentation may also affect the ratios; not quantifiable from the filings.",
        "management_explanation": "Not used.",
        "analyst_interpretation": "[ANALYST INTERPRETATION] A ranking on take rate would mix NOV- and GOV-based ratios and is therefore not made.",
        "confidence_level": "HIGH for each ratio; comparison blocked",
        "limitations": "Adjusted Revenue definitions also differ (Eternal includes customer delivery charges).",
        "follow_up_questions": "Would either company disclose the other denominator (food NOV for Swiggy, food GOV for Eternal)?",
    }


def _f4(d: _Data) -> Dict[str, Any]:
    q0, q1 = d.first, d.latest
    rows = []
    for q in (q0, q1):
        aov, cm = d.v("Swiggy", "QuickCommerce", q, "aov_inr"), d.v("Swiggy", "QuickCommerce", q, "contribution_margin_pct")
        rows.append({"quarter": q, "cm_pct": cm, "cm_basis": "% of GOV", "aov": aov, "cm_per_order": round(aov * cm / 100.0, 2) if aov is not None and cm is not None else None})
    s = d.df[(d.df.company == "Swiggy") & (d.df.segment == "QuickCommerce")].dropna(subset=["aov_inr", "contribution_margin_pct"])
    s = s.assign(_k=s.quarter.map(_q_key)).sort_values("_k")
    dr = dp = None
    if len(s) >= 4:
        dr, dp = stats.pearsonr(np.diff(s.aov_inr.astype(float)), np.diff(s.contribution_margin_pct.astype(float)))
    cites = [d.cite("swiggy_aov_inr", q0, "SWIGGY_QUICK_COMMERCE"), d.cite("swiggy_contribution_margin_pct", q0, "SWIGGY_QUICK_COMMERCE"), d.cite("swiggy_aov_inr", q1, "SWIGGY_QUICK_COMMERCE"), d.cite("swiggy_contribution_margin_pct", q1, "SWIGGY_QUICK_COMMERCE")]
    a, b = rows
    return {
        "finding_id": "FINDING-004",
        "title": "Quick Commerce Contribution Margin Expansion vs. Per-Order Economics",
        "research_question": "How did Instamart's contribution margin and basket size change over the reported period?",
        "company_or_segment_affected": "Swiggy / Quick Commerce (Instamart)",
        "epistemic_evidence_label": "DERIVED FACT",
        "supporting_metrics": ["contribution_margin_pct", "aov_inr", "cm_per_order_inr"],
        "supporting_source_observations": rows,
        "source_citations": [c for c in cites if c],
        "exact_source_pages": _pages_text(cites),
        "derived_calculations": (
            f"Contribution margin (% of GOV) moved from {_fmt(a['cm_pct'], 1, '', '%')} ({q0}) to {_fmt(b['cm_pct'], 1, '', '%')} ({q1}); "
            f"AOV from {_fmt(a['aov'], 0, '₹')} to {_fmt(b['aov'], 0, '₹')}. Contribution per order = AOV x CM% "
            f"= {_fmt(a['cm_per_order'], 2, '₹')} -> {_fmt(b['cm_per_order'], 2, '₹')} (uses GOV-based CM; approximation)."
        ),
        "comparability_status": "LEVEL_1 (single company over time)",
        "supporting_evidence": "[REPORTED FACT] CM% and AOV from the cited pages. [DERIVED FACT] Per-order contribution.",
        "counter_evidence": (
            f"[UNVERIFIED / INSUFFICIENT EVIDENCE] Quarter-on-quarter changes in AOV and CM are weakly related: detrended r = {dr:.2f}, p = {dp:.2f} (N = {len(s) - 1})."
            if dr is not None else "[UNVERIFIED / INSUFFICIENT EVIDENCE] Too few quarters for a detrended test."
        ),
        "management_explanation": "Not used.",
        "analyst_interpretation": "[ANALYST INTERPRETATION] Margin and basket size both rose over the period; the data do not establish that one caused the other.",
        "confidence_level": "HIGH for the reported values; LOW for any causal reading",
        "limitations": "AOV x CM% is an approximation of per-order contribution because CM is reported on GOV.",
        "follow_up_questions": "Does Swiggy disclose contribution per order directly?",
    }


def _f5(d: _Data) -> Dict[str, Any]:
    qa, qb = "Q1FY26", "Q2FY26"
    r_a, r_b = d.v("Eternal", "QuickCommerce", qa, "adj_revenue_cr"), d.v("Eternal", "QuickCommerce", qb, "adj_revenue_cr")
    n_a, n_b = d.v("Eternal", "QuickCommerce", qa, "nov_cr"), d.v("Eternal", "QuickCommerce", qb, "nov_cr")
    cites = [d.cite("eternal_qcomm_adj_rev", qa), d.cite("eternal_qcomm_adj_rev", qb), d.cite("eternal_qcomm_nov", qa), d.cite("eternal_qcomm_nov", qb)]
    return {
        "finding_id": "FINDING-005",
        "title": "Inorganic Scope Distortion: District Acquisition & 1P Inventory Shifts",
        "research_question": "How much of Blinkit's reported revenue jump in Q2FY26 reflects the move to owning inventory?",
        "company_or_segment_affected": "Eternal / Quick Commerce and Going-out",
        "epistemic_evidence_label": "REPORTED FACT",
        "supporting_metrics": ["adj_revenue_cr", "nov_cr"],
        "supporting_source_observations": [
            {"event": "Blinkit 1P inventory model", "quarter": qb, "adj_revenue_qoq_pct": round(_pct(r_b, r_a), 1) if _pct(r_b, r_a) is not None else None,
             "nov_qoq_pct": round(_pct(n_b, n_a), 1) if _pct(n_b, n_a) is not None else None, "reported_lfl_revenue_qoq_pct": 44.0},
            {"event": "Entertainment ticketing acquisition (Going-out)", "quarter": "Q2FY25", "closing_date": "2024-08-27"},
        ],
        "source_citations": [c for c in cites if c] + [{"document_id": "ETERNAL-Q2FY26", "page": "P12", "page_id": "ETERNAL-Q2FY26-P12", "metric_id": "annexure_note_1", "quarter": qb},
                                                    {"document_id": "ETERNAL-Q3FY25", "page": "P10", "page_id": "ETERNAL-Q3FY25-P10", "metric_id": "annexure_note_1", "quarter": "Q2FY25"}],
        "exact_source_pages": _pages_text(cites) + "; ETERNAL-Q2FY26-P12 (note 1); ETERNAL-Q3FY25-P10 (note 1)",
        "derived_calculations": (
            f"Blinkit Adjusted Revenue {_fmt(r_a, 0, '₹', ' Cr')} ({qa}) -> {_fmt(r_b, 0, '₹', ' Cr')} ({qb}) = {_fmt(_pct(r_b, r_a), 1, '+', '%')} QoQ, "
            f"while NOV grew {_fmt(_pct(n_b, n_a), 1, '+', '%')} QoQ. Eternal reports like-for-like quick-commerce revenue growth of 44% QoQ "
            "in Q2FY26 (Annexure note 1). Going-out includes the acquired ticketing business from 27-Aug-2024, so Q2FY25 and Q3FY25 "
            "are not directly comparable with earlier quarters (Q3FY25 Annexure note 1); Eternal does not give a Going-out-only like-for-like figure."
        ),
        "comparability_status": "LEVEL_4_INCOMPARABLE across the 1P break (reported revenue)",
        "supporting_evidence": "[REPORTED FACT] Adjusted Revenue, NOV and the like-for-like footnote from the cited pages.",
        "counter_evidence": "[UNVERIFIED / INSUFFICIENT EVIDENCE] The split of Q2FY26 revenue between 1P and 3P is not disclosed.",
        "management_explanation": "[MANAGEMENT EXPLANATION] Eternal attributes the revenue step-up to the shift to inventory ownership (1P).",
        "analyst_interpretation": "[ANALYST INTERPRETATION] Reported revenue growth across the 1P break should not be compared with Instamart or with earlier Blinkit quarters.",
        "confidence_level": "HIGH",
        "limitations": "Like-for-like figures are company-defined.",
        "follow_up_questions": "Will Eternal publish 1P and 3P revenue separately?",
    }


def _f6(d: _Data) -> Dict[str, Any]:
    q0, q1 = d.first, d.latest
    rows = []
    for q in (q0, q1):
        rows.append({"segment": "Food", "quarter": q,
                     "eternal_ebitda_margin": d.v("Eternal", "Food", q, "adj_ebitda_margin_pct"), "eternal_margin_basis": "% of NOV (derived)",
                     "swiggy_ebitda_margin": d.v("Swiggy", "Food", q, "adj_ebitda_margin_pct"), "swiggy_margin_basis": "% of GOV (reported)",
                     "spread_bps": None})
    a, b = rows
    cites = [d.cite("eternal_food_adj_ebitda", q0), d.cite("eternal_food_nov", q0), d.cite("eternal_food_adj_ebitda", q1), d.cite("eternal_food_nov", q1),
             d.cite("swiggy_adjusted_ebitda_margin_pct", q0, "SWIGGY_FOOD"), d.cite("swiggy_adjusted_ebitda_margin_pct", q1, "SWIGGY_FOOD")]
    return {
        "finding_id": "FINDING-006",
        "title": "Profitability Gap Trajectory Across Food Delivery & Quick Commerce",
        "research_question": "How did food-delivery Adjusted EBITDA margins evolve at each company?",
        "company_or_segment_affected": "Food Delivery (Eternal vs Swiggy)",
        "epistemic_evidence_label": "DERIVED FACT",
        "supporting_metrics": ["adj_ebitda_cr", "nov_cr", "adj_ebitda_margin_pct"],
        "supporting_source_observations": rows,
        "source_citations": [c for c in cites if c],
        "exact_source_pages": _pages_text(cites),
        "derived_calculations": (
            f"Eternal food Adjusted EBITDA / NOV: {_fmt(a['eternal_ebitda_margin'], 2, '', '%')} ({q0}) -> {_fmt(b['eternal_ebitda_margin'], 2, '', '%')} ({q1}). "
            f"Swiggy food Adjusted EBITDA margin (reported, % of GOV): {_fmt(a['swiggy_ebitda_margin'], 1, '', '%')} -> {_fmt(b['swiggy_ebitda_margin'], 1, '', '%')}. "
            "The denominators differ (NOV vs GOV), so no basis-point spread between the companies is computed; each company's own change over time is valid."
        ),
        "comparability_status": "LEVEL_4_INCOMPARABLE for cross-company spread (NOV vs GOV); within-company trends valid",
        "supporting_evidence": "[REPORTED FACT] Adjusted EBITDA, NOV and Swiggy margin from the cited pages. [DERIVED FACT] Eternal margin on NOV.",
        "counter_evidence": "[UNVERIFIED / INSUFFICIENT EVIDENCE] Segment cost-allocation policies are not disclosed in comparable detail.",
        "management_explanation": "Not used.",
        "analyst_interpretation": "[ANALYST INTERPRETATION] Both companies' food margins rose over the period on their own bases.",
        "confidence_level": "HIGH for each series; cross-company gap not measurable",
        "limitations": "Eternal margin is derived (EBITDA / NOV); Swiggy margin is company-reported on GOV.",
        "follow_up_questions": "Can a common denominator be obtained (e.g., Eternal food GOV, which was last reported for Q1FY26)?",
    }


def _f7(d: _Data) -> Dict[str, Any]:
    q0, q1 = d.first, d.latest
    be = None
    for q in d.quarters:
        e = d.v("Eternal", "QuickCommerce", q, "adj_ebitda_cr")
        if e is not None and e >= 0 and be is None:
            be = (q, e, d.v("Eternal", "QuickCommerce", q, "dark_stores"))
    s0, s1 = d.v("Swiggy", "QuickCommerce", q0, "dark_stores"), d.v("Swiggy", "QuickCommerce", q1, "dark_stores")
    c0, c1 = d.v("Swiggy", "QuickCommerce", q0, "contribution_margin_pct"), d.v("Swiggy", "QuickCommerce", q1, "contribution_margin_pct")
    cites = [d.cite("eternal_qcomm_adj_ebitda", be[0]) if be else None, d.cite("eternal_qcomm_darkstores", be[0]) if be else None,
             d.cite("swiggy_active_dark_stores_exit", q0, "SWIGGY_QUICK_COMMERCE"), d.cite("swiggy_active_dark_stores_exit", q1, "SWIGGY_QUICK_COMMERCE"),
             d.cite("swiggy_contribution_margin_pct", q0, "SWIGGY_QUICK_COMMERCE"), d.cite("swiggy_contribution_margin_pct", q1, "SWIGGY_QUICK_COMMERCE")]
    return {
        "finding_id": "FINDING-007",
        "title": "Network Scale Expansion Precedence Over Quick Commerce Profitability",
        "research_question": "At what store scale did each quick-commerce business report improving profitability?",
        "company_or_segment_affected": "Quick Commerce (Blinkit and Instamart)",
        "epistemic_evidence_label": "DERIVED FACT",
        "supporting_metrics": ["dark_stores", "adj_ebitda_cr", "contribution_margin_pct"],
        "supporting_source_observations": [
            {"company": "Eternal", "first_non_negative_adj_ebitda_quarter": be[0] if be else None, "adj_ebitda_cr": be[1] if be else None, "stores_at_that_quarter": be[2] if be else None},
            {"company": "Swiggy", "period": f"{q0}-{q1}", "stores_start": s0, "stores_end": s1, "cm_start_pct_of_gov": c0, "cm_end_pct_of_gov": c1},
        ],
        "source_citations": [c for c in cites if c],
        "exact_source_pages": _pages_text(cites),
        "derived_calculations": (
            (f"Blinkit Adjusted EBITDA was first non-negative in {be[0]} ({_fmt(be[1], 0, '₹', ' Cr')}) at {_fmt(be[2])} period-end stores. " if be else "Blinkit Adjusted EBITDA has not been non-negative in the reported period. ")
            + f"Instamart stores {_fmt(s0)} -> {_fmt(s1)} while contribution margin (% of GOV) moved {_fmt(c0, 1, '', '%')} -> {_fmt(c1, 1, '', '%')} ({q0} to {q1}). "
            "Blinkit's contribution margin is not disclosed, so the two companies are compared on different profit measures and only directionally."
        ),
        "comparability_status": "LEVEL_3_DIRECTIONALLY_COMPARABLE (different profit measures)",
        "supporting_evidence": "[REPORTED FACT] Store counts, Blinkit Adjusted EBITDA and Instamart CM from the cited pages.",
        "counter_evidence": "[HYPOTHESIS] Store density as a driver of profitability is not tested by these figures.",
        "management_explanation": "Not used.",
        "analyst_interpretation": "[ANALYST INTERPRETATION] Both networks expanded while reported profitability improved; the sequence does not show causation.",
        "confidence_level": "MEDIUM",
        "limitations": "Different profit measures (Adjusted EBITDA vs contribution margin).",
        "follow_up_questions": "Does Eternal disclose a Blinkit contribution margin?",
    }


def _f8(d: _Data) -> Dict[str, Any]:
    q = "Q2FY26"
    br, ir = d.v("Eternal", "QuickCommerce", q, "adj_revenue_cr"), d.v("Swiggy", "QuickCommerce", q, "adj_revenue_cr")
    bn, inov = d.v("Eternal", "QuickCommerce", q, "nov_cr"), d.v("Swiggy", "QuickCommerce", q, "nov_cr")
    cites = [d.cite("eternal_qcomm_adj_rev", q), d.cite("swiggy_adjusted_revenue_cr", q, "SWIGGY_QUICK_COMMERCE"), d.cite("eternal_qcomm_nov", q), d.cite("swiggy_nov_cr", q, "SWIGGY_QUICK_COMMERCE")]
    ratio = lambda a, b: round(a / b, 2) if a is not None and b else None
    return {
        "finding_id": "FINDING-008",
        "title": "Competitive Advantages That Disappear After Comparability Adjustments",
        "research_question": "How large is Blinkit relative to Instamart on revenue versus order value in the first 1P quarter?",
        "company_or_segment_affected": "Quick Commerce (Blinkit vs Instamart)",
        "epistemic_evidence_label": "DERIVED FACT",
        "supporting_metrics": ["adj_revenue_cr", "nov_cr"],
        "supporting_source_observations": [
            {"comparison": "Quick commerce Adjusted Revenue ratio (Blinkit / Instamart)", "quarter": q, "value": ratio(br, ir), "verdict": "LEVEL_4_INCOMPARABLE (1P gross vs 3P net revenue)"},
            {"comparison": "Quick commerce NOV ratio (Blinkit / Instamart)", "quarter": q, "value": ratio(bn, inov), "verdict": "LEVEL_2_COMPARABLE_WITH_ADJUSTMENT (NOV definitions differ in detail)"},
        ],
        "source_citations": [c for c in cites if c],
        "exact_source_pages": _pages_text(cites),
        "derived_calculations": (
            f"{q}: Adjusted Revenue Blinkit {_fmt(br, 0, '₹', ' Cr')} vs Instamart {_fmt(ir, 0, '₹', ' Cr')} = {_fmt(ratio(br, ir), 2, '', 'x')} "
            f"(blocked: Blinkit books 1P sales gross). NOV Blinkit {_fmt(bn, 0, '₹', ' Cr')} vs Instamart {_fmt(inov, 0, '₹', ' Cr')} = {_fmt(ratio(bn, inov), 2, '', 'x')}."
        ),
        "comparability_status": "LEVEL_4 (revenue) & LEVEL_2 (NOV)",
        "supporting_evidence": "[REPORTED FACT] Adjusted Revenue and NOV from the cited pages. [DERIVED FACT] Ratios.",
        "counter_evidence": "[UNVERIFIED / INSUFFICIENT EVIDENCE] NOV definitions are company-specific; exact alignment is not documented.",
        "management_explanation": "[MANAGEMENT EXPLANATION] Eternal states that revenue now includes the full value of goods sold under inventory ownership.",
        "analyst_interpretation": "[ANALYST INTERPRETATION] The revenue ratio overstates Blinkit's lead relative to order value; order value is the better scale measure here.",
        "confidence_level": "HIGH for ratios; NOV comparison requires definitional caution",
        "limitations": "Single quarter shown; NOV definitions are not identical.",
        "follow_up_questions": "Can NOV definitions be reconciled line by line?",
    }


_BUILDERS = [_f1, _f2, _f3, _f4, _f5, _f6, _f7, _f8]


def get_all_competitive_findings(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Returns the 8 findings, computed from the canonical database."""
    d = _Data(db_path)
    return [sanitize_for_json(b(d)) for b in _BUILDERS]


def get_finding_by_id(finding_id: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    for f in get_all_competitive_findings(db_path):
        if f["finding_id"].upper() == finding_id.upper():
            return f
    return None
