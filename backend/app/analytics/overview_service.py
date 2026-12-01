"""
FoodIQ Overview Dashboard Analytical Service.

Every number returned here is read from the materialised `metrics` table (built from
metric_observations) or computed from it, with the calculation stated. Values that are not in
the database are returned as None and labelled "Not disclosed" / "Not in database"; no fallback
constants, no cross-company substitution and no GOV <-> NOV substitution.

Rewritten on 2026-12-01: the previous version returned hard-coded KPI values, chart series, segment
tables and scatter points whenever a lookup failed (which was always, because no 'Total' segment
exists), including an invented Blinkit contribution margin of 4.3% (the 4.3% in the Eternal Q2 FY27
letter is food-delivery Adjusted EBITDA as % of GOV). The old file is preserved in
archive/retired_forecasting_20261201/code/.
"""

from typing import Dict, List, Optional, Any
import pandas as pd

from backend.app.analytics.repository import get_analytical_df, sanitize_for_json
from backend.app.analytics.statistical_research import get_all_relationship_studies_with_fdr
from backend.app.analytics.credibility_engine import calculate_management_credibility_scorecard

NOT_DISCLOSED = "Not disclosed"
NOT_IN_DB = "Not in database"

# Company-specific order-value basis (never substituted for each other)
FLOW_BASIS = {"Eternal": ("nov_cr", "NOV"), "Swiggy": ("gov_cr", "GOV")}

SEGMENT_LABELS = {
    "Eternal": [("Food", "Food Delivery"), ("QuickCommerce", "Quick Commerce (Blinkit)"),
                ("OutOfHome", "Going-out (District)"), ("SupplyChain", "Hyperpure (B2B)")],
    "Swiggy": [("Food", "Food Delivery"), ("QuickCommerce", "Quick Commerce (Instamart)"),
               ("OutOfHome", "Out-of-Home"), ("SupplyChain", "Supply Chain & Distribution"),
               ("PlatformInnovations", "Platform Innovations")],
}

LATEST_DOC = {
    "Eternal": "Eternal_Limited_Shareholders_Letter_Q2FY27_Results.pdf",
    "Swiggy": "Q2-FY2027-Shareholder-letter.pdf",
}


def _q_key(q: str):
    return (int(q[4:]), int(q[1]))


def _val(df: pd.DataFrame, company: str, segment: str, quarter: Optional[str], col: str) -> Optional[float]:
    if quarter is None:
        return None
    sub = df[(df["company"] == company) & (df["segment"] == segment) & (df["quarter"] == quarter)]
    if sub.empty or col not in sub.columns:
        return None
    v = sub.iloc[0][col]
    return None if pd.isna(v) else float(v)


def _src(df: pd.DataFrame, company: str, segment: str, quarter: str) -> Optional[str]:
    sub = df[(df["company"] == company) & (df["segment"] == segment) & (df["quarter"] == quarter)]
    if sub.empty:
        return None
    doc, page = sub.iloc[0].get("source_doc"), sub.iloc[0].get("source_page")
    if doc is None or pd.isna(doc):
        return None
    return f"{doc}, p. {int(page)}" if page is not None and not pd.isna(page) else str(doc)


def _pct_change(cur: Optional[float], prev: Optional[float]) -> Optional[float]:
    if cur is None or prev is None or prev <= 0:
        return None
    return (cur - prev) / prev * 100.0


def _fmt_cr(v: Optional[float], missing: str = NOT_IN_DB) -> str:
    if v is None:
        return missing
    return f"(₹{abs(v):,.0f}) Cr" if v < 0 else f"₹{v:,.0f} Cr"


def _fmt_num(v: Optional[float]) -> str:
    if v is None:
        return "—"
    return f"({abs(v):,.0f})" if v < 0 else f"{v:,.0f}"


def _fmt_pct(v: Optional[float], signed: bool = False) -> str:
    if v is None:
        return "—"
    return f"{v:+.1f}%" if signed else f"{v:.1f}%"


def _trend(*vals: Optional[float]) -> str:
    known = [v for v in vals if v is not None]
    if not known:
        return "neutral"
    return "positive" if all(v >= 0 for v in known) else ("negative" if all(v < 0 for v in known) else "neutral")


def get_overview_dashboard_data(quarter: str = "Q2FY27", currency: str = "INR") -> Dict[str, Any]:
    df = get_analytical_df()
    all_quarters = sorted(df["quarter"].unique().tolist(), key=_q_key)
    sel_q = quarter if quarter in all_quarters else all_quarters[-1]
    q_idx = all_quarters.index(sel_q)
    yoy_q = all_quarters[q_idx - 4] if q_idx >= 4 else None

    v = lambda c, s, col, q=sel_q: _val(df, c, s, q, col)

    # ---- 1. Executive KPI cards -------------------------------------------------------------
    e_flow, e_flow_prev = v("Eternal", "Platform", "nov_cr"), v("Eternal", "Platform", "nov_cr", yoy_q)
    s_flow, s_flow_prev = v("Swiggy", "Platform", "gov_cr"), v("Swiggy", "Platform", "gov_cr", yoy_q)
    e_flow_g, s_flow_g = _pct_change(e_flow, e_flow_prev), _pct_change(s_flow, s_flow_prev)

    e_rev, e_rev_prev = v("Eternal", "Consolidated", "adj_revenue_cr"), v("Eternal", "Consolidated", "adj_revenue_cr", yoy_q)
    s_rev, s_rev_prev = v("Swiggy", "Consolidated", "adj_revenue_cr"), v("Swiggy", "Consolidated", "adj_revenue_cr", yoy_q)  # printed from Q1FY26
    e_rev_g, s_rev_g = _pct_change(e_rev, e_rev_prev), _pct_change(s_rev, s_rev_prev)

    e_ebitda, e_ebitda_prev = v("Eternal", "Consolidated", "adj_ebitda_cr"), v("Eternal", "Consolidated", "adj_ebitda_cr", yoy_q)
    s_ebitda, s_ebitda_prev = v("Swiggy", "Platform", "adj_ebitda_cr"), v("Swiggy", "Platform", "adj_ebitda_cr", yoy_q)
    e_ebitda_d = (e_ebitda - e_ebitda_prev) if (e_ebitda is not None and e_ebitda_prev is not None) else None
    s_ebitda_d = (s_ebitda - s_ebitda_prev) if (s_ebitda is not None and s_ebitda_prev is not None) else None

    blinkit_cm = v("Eternal", "QuickCommerce", "contribution_margin_pct")  # not disclosed -> None
    im_cm, im_cm_prev = v("Swiggy", "QuickCommerce", "contribution_margin_pct"), v("Swiggy", "QuickCommerce", "contribution_margin_pct", yoy_q)
    im_cm_d = int(round((im_cm - im_cm_prev) * 100)) if (im_cm is not None and im_cm_prev is not None) else None

    def g(label, x):
        return f"{label} {_fmt_pct(x, signed=True)}" if x is not None else f"{label} n/a"

    executive_kpis = [
        {
            "id": "kpi_gov_nov",
            "title": "B2C Order Value",
            "tooltip": "Eternal B2C NOV vs Swiggy B2C GOV. Different measures: not added together or subtracted.",
            "yoy_delta": f"YoY: {g('E', e_flow_g)} · {g('S', s_flow_g)}",
            "yoy_trend": _trend(e_flow_g, s_flow_g),
            "calculation": "YoY % = (value in selected quarter / value four quarters earlier) - 1, per company",
            "metrics": [
                {"source": _src(df, "Eternal", "Platform", sel_q), "label": "Eternal (NOV)", "value": _fmt_cr(e_flow), "raw_value": e_flow, "company": "Eternal", "basis": "NOV", "value_type": "REPORTED" if e_flow is not None else "UNAVAILABLE"},
                {"source": _src(df, "Swiggy", "Platform", sel_q), "label": "Swiggy (GOV)", "value": _fmt_cr(s_flow), "raw_value": s_flow, "company": "Swiggy", "basis": "GOV", "value_type": "REPORTED" if s_flow is not None else "UNAVAILABLE"},
            ],
        },
        {
            "id": "kpi_revenue",
            "title": "Adjusted Revenue (consolidated)",
            "tooltip": "Consolidated adjusted revenue as each company defines it. Eternal includes Blinkit 1P revenue from Q2 FY26, so the companies are not compared directly. Swiggy publishes it from Q1 FY26.",
            "yoy_delta": f"YoY: {g('E', e_rev_g)} · {g('S', s_rev_g)}",
            "yoy_trend": _trend(e_rev_g, s_rev_g),
            "metrics": [
                {"source": _src(df, "Eternal", "Consolidated", sel_q), "label": "Eternal", "value": _fmt_cr(e_rev), "raw_value": e_rev, "company": "Eternal", "value_type": "REPORTED" if e_rev is not None else "UNAVAILABLE"},
                {"source": _src(df, "Swiggy", "Consolidated", sel_q), "label": "Swiggy", "value": _fmt_cr(s_rev), "raw_value": s_rev, "company": "Swiggy", "value_type": "REPORTED" if s_rev is not None else "UNAVAILABLE"},
            ],
        },
        {
            "id": "kpi_adj_ebitda",
            "title": "Adj. EBITDA (consolidated)",
            "tooltip": "Company-reported consolidated Adjusted EBITDA. Definitions differ between companies.",
            "yoy_delta": "YoY: " + " · ".join(
                f"{lbl} {'+' if d >= 0 else '-'}₹{abs(d):,.0f} Cr" if d is not None else f"{lbl} n/a"
                for lbl, d in (("E", e_ebitda_d), ("S", s_ebitda_d))
            ),
            "yoy_trend": _trend(e_ebitda_d, s_ebitda_d),
            "metrics": [
                {"source": _src(df, "Eternal", "Consolidated", sel_q), "label": "Eternal", "value": _fmt_cr(e_ebitda), "raw_value": e_ebitda, "company": "Eternal", "is_negative": (e_ebitda or 0) < 0, "value_type": "REPORTED" if e_ebitda is not None else "UNAVAILABLE"},
                {"source": _src(df, "Swiggy", "Platform", sel_q), "label": "Swiggy", "value": _fmt_cr(s_ebitda), "raw_value": s_ebitda, "company": "Swiggy", "is_negative": (s_ebitda or 0) < 0, "value_type": "REPORTED" if s_ebitda is not None else "UNAVAILABLE"},
            ],
        },
        {
            "id": "kpi_contribution_margin",
            "title": "Contribution Margin (QC)",
            "tooltip": "Swiggy Instamart contribution margin is reported as % of GOV. Blinkit does not disclose a comparable quick-commerce contribution margin, so none is shown.",
            "yoy_delta": f"Instamart {im_cm_d:+d} bps YoY" if im_cm_d is not None else "YoY n/a",
            "yoy_trend": _trend(im_cm_d),
            "metrics": [
                {"source": None, "label": "Blinkit", "value": _fmt_pct(blinkit_cm) if blinkit_cm is not None else NOT_DISCLOSED, "raw_value": blinkit_cm, "company": "Eternal", "value_type": "REPORTED" if blinkit_cm is not None else "UNAVAILABLE"},
                {"source": _src(df, "Swiggy", "QuickCommerce", sel_q), "basis": "GOV (reported)", "label": "Instamart (% of GOV)", "value": _fmt_pct(im_cm), "raw_value": im_cm, "company": "Swiggy", "is_negative": (im_cm or 0) < 0, "value_type": "REPORTED" if im_cm is not None else "UNAVAILABLE"},
            ],
        },
    ]

    # ---- 2. Trend chart series (all quarters in the database) --------------------------------
    series = lambda c, s, col: [_val(df, c, s, q, col) for q in all_quarters]
    revenue_trend = {
        "quarters": [f"{q[:2]} {q[2:]}" for q in all_quarters],
        "eternal_revenue": series("Eternal", "Consolidated", "adj_revenue_cr"),
        "swiggy_revenue": series("Swiggy", "Consolidated", "adj_revenue_cr"),
        "blinkit_cm": series("Eternal", "QuickCommerce", "contribution_margin_pct"),
        "instamart_cm": series("Swiggy", "QuickCommerce", "contribution_margin_pct"),
        "eternal_gov_nov": series("Eternal", "Platform", "nov_cr"),
        "swiggy_gov_nov": series("Swiggy", "Platform", "gov_cr"),
        "notes": [
            "Consolidated adjusted revenue as each company defines it; Swiggy's is printed only from Q1 FY26 (earlier quarters empty).",
            "Eternal flow = B2C NOV; Swiggy flow = B2C GOV (different measures).",
            "Blinkit contribution margin is not disclosed (empty); Instamart CM is % of GOV.",
        ],
    }

    # ---- 3. Key takeaways: generated only from stored values --------------------------------
    key_takeaways = []
    if e_rev_g is not None:
        key_takeaways.append({
            "id": "TAKEAWAY-1",
            "text": f"Eternal consolidated adjusted revenue {_fmt_pct(e_rev_g, signed=True)} YoY in {sel_q} (includes Blinkit 1P revenue from Q2 FY26)."
                    + (f" Swiggy consolidated adjusted revenue {_fmt_pct(s_rev_g, signed=True)} YoY." if s_rev_g is not None else " Swiggy's year-earlier consolidated adjusted revenue is not published."),
            "type": "derived_fact", "source_doc": _src(df, "Eternal", "Consolidated", sel_q), "evidence_tier": "DERIVED_FROM_REPORTED",
        })
    if im_cm is not None:
        key_takeaways.append({
            "id": "TAKEAWAY-2",
            "text": f"Instamart contribution margin was {_fmt_pct(im_cm)} of GOV in {sel_q}. Blinkit does not disclose a comparable contribution margin.",
            "type": "reported_fact", "source_doc": _src(df, "Swiggy", "QuickCommerce", sel_q), "evidence_tier": "REPORTED_FACT",
        })
    if e_ebitda is not None and s_ebitda is not None:
        key_takeaways.append({
            "id": "TAKEAWAY-3",
            "text": f"Reported consolidated Adjusted EBITDA: Eternal {_fmt_cr(e_ebitda)}, Swiggy {_fmt_cr(s_ebitda)} in {sel_q} (company definitions differ).",
            "type": "reported_fact", "source_doc": _src(df, "Eternal", "Consolidated", sel_q), "evidence_tier": "REPORTED_FACT",
        })
    b_g = _pct_change(v("Eternal", "QuickCommerce", "nov_cr"), v("Eternal", "QuickCommerce", "nov_cr", yoy_q))
    i_g = _pct_change(v("Swiggy", "QuickCommerce", "gov_cr"), v("Swiggy", "QuickCommerce", "gov_cr", yoy_q))
    if b_g is not None and i_g is not None:
        key_takeaways.append({
            "id": "TAKEAWAY-4",
            "text": f"Quick commerce order value YoY in {sel_q}: Blinkit NOV {_fmt_pct(b_g, signed=True)}, Instamart GOV {_fmt_pct(i_g, signed=True)} (different bases; growth rates only).",
            "type": "derived_fact", "source_doc": _src(df, "Eternal", "QuickCommerce", sel_q), "evidence_tier": "DERIVED_FROM_REPORTED",
        })

    # ---- 4. Management commitments widget (computed, no defaults) ----------------------------
    # Phase 17: evidence-backed commitment register (statements located on the cited PDF page)
    from backend.app.registry.services import commitments_summary
    _cs = commitments_summary()

    def _commit(code: str, name: str) -> Dict[str, Any]:
        x = _cs.get(code, {})
        return {
            "company": name,
            "delivery_rate_pct": int(round(x["delivery_rate_pct"])) if x.get("delivery_rate_pct") is not None else None,
            "delivered_count": x.get("delivered"),
            "evaluable_count": x.get("evaluable"),
            "pending_count": (x.get("identified", 0) - x.get("evaluable", 0)) if x else None,
            "total_commitments": x.get("identified"),
            "statement": x.get("statement"),
        }
    management_commitments = {"eternal": _commit("ETERNAL", "Eternal"), "swiggy": _commit("SWIGGY", "Swiggy")}

    # ---- 5. Quantitative studies widget: actual statistics with significance labels ----------
    studies = {s["study_id"]: s for s in get_all_relationship_studies_with_fdr(df=df)}
    quantitative_studies = []
    for sid in ("REL-001", "REL-005", "REL-003"):
        s = studies.get(sid)
        if not s:
            continue
        p = s.get("p_value_level")
        sig = s.get("is_significant_after_fdr")
        label = (f"FDR-significant (p={p:.3f})" if sig else f"Not significant (p={p:.2f})") if p is not None else "n/a"
        quantitative_studies.append({
            "study_id": sid,
            "title": s.get("title"),
            "display_title": s.get("title"),
            "significance_label": label,
            "r_value": s.get("pearson_r_level"),
            "r_squared": s.get("r_squared"),
            "sample_size_n": s.get("sample_size_n"),
            "is_significant_after_fdr": sig,
        })

    # ---- 6. Segment table for the selected quarter --------------------------------------------
    segment_tables: Dict[str, List[Dict[str, Any]]] = {}
    for comp, segs in SEGMENT_LABELS.items():
        flow_col, basis = FLOW_BASIS[comp]
        rows = []
        for seg_id, seg_label in segs:
            flow, flow_prev = v(comp, seg_id, flow_col), v(comp, seg_id, flow_col, yoy_q)
            rev, cm, ebitda = v(comp, seg_id, "adj_revenue_cr"), v(comp, seg_id, "contribution_margin_pct"), v(comp, seg_id, "adj_ebitda_cr")
            stat_rev = v(comp, seg_id, "reported_revenue_cr") if "reported_revenue_cr" in df.columns else None
            yg = _pct_change(flow, flow_prev)
            rows.append({
                "segment": seg_label, "flow_basis": basis,
                "flow_val": flow, "flow_formatted": _fmt_num(flow),
                "revenue": rev, "revenue_formatted": _fmt_num(rev) if rev is not None else (_fmt_num(stat_rev) + " (reported)" if stat_rev is not None else "—"),
                "revenue_measure": "Adjusted Revenue" if rev is not None else ("Reported revenue" if stat_rev is not None else None),
                "cm_pct": cm, "cm_formatted": (_fmt_pct(cm) + " of GOV") if cm is not None else ("n/d" if comp == "Eternal" else "—"),
                "adj_ebitda": ebitda, "adj_ebitda_formatted": _fmt_num(ebitda),
                "yoy_growth": _fmt_pct(yg, signed=True),
                "is_cm_negative": (cm or 0) < 0, "is_ebitda_negative": (ebitda or 0) < 0,
            })
        tot_flow = v(comp, "Platform", flow_col)
        tot_flow_prev = v(comp, "Platform", flow_col, yoy_q)
        tot_rev = v(comp, "Consolidated", "adj_revenue_cr")
        tot_ebitda = v(comp, "Consolidated", "adj_ebitda_cr") if comp == "Eternal" else v(comp, "Platform", "adj_ebitda_cr")
        rows.append({
            "segment": f"Total (B2C {basis} / consolidated)", "flow_basis": basis, "is_total": True,
            "flow_val": tot_flow, "flow_formatted": _fmt_num(tot_flow),
            "revenue": tot_rev, "revenue_formatted": _fmt_num(tot_rev),
            "cm_pct": None, "cm_formatted": "—",
            "adj_ebitda": tot_ebitda, "adj_ebitda_formatted": _fmt_num(tot_ebitda),
            "yoy_growth": _fmt_pct(_pct_change(tot_flow, tot_flow_prev), signed=True),
            "is_ebitda_negative": (tot_ebitda or 0) < 0,
        })
        segment_tables[comp] = rows

    # ---- 7. AOV vs CM scatter: reported points only --------------------------------------------
    def _scatter(comp: str) -> Dict[str, Any]:
        sub = df[(df["company"] == comp) & (df["segment"] == "QuickCommerce")].dropna(subset=["aov_inr", "contribution_margin_pct"])
        pts = [{"aov": float(r["aov_inr"]), "cm": float(r["contribution_margin_pct"]), "quarter": r["quarter"]} for _, r in sub.iterrows()]
        out = {"points": pts, "n": len(pts), "r_squared": None, "r_squared_formatted": "Not disclosed" if not pts else None, "slope": None, "intercept": None}
        if len(pts) >= 3:
            from scipy import stats
            lr = stats.linregress([p["aov"] for p in pts], [p["cm"] for p in pts])
            out.update({"r_squared": round(lr.rvalue ** 2, 3), "slope": float(lr.slope), "intercept": float(lr.intercept), "p_value": round(float(lr.pvalue), 3),
                        "r_squared_formatted": f"R² = {lr.rvalue ** 2:.3f}, p = {lr.pvalue:.2f}, N = {len(pts)}" + (" (not significant)" if lr.pvalue >= 0.05 else "")})
        return out

    aov_scatter_data = {
        "blinkit": {"name": "Blinkit (Eternal) — AOV and CM not disclosed", **_scatter("Eternal")},
        "instamart": {"name": "Instamart (Swiggy)", **_scatter("Swiggy")},
    }

    import sqlite3
    from backend.app.analytics.repository import _get_sqlite_path
    with sqlite3.connect(_get_sqlite_path()) as conn:
        data_status = {
            "status": "Live",
            "source_documents": conn.execute("SELECT COUNT(*) FROM source_documents").fetchone()[0],
            "total_pdf_pages": conn.execute("SELECT COALESCE(SUM(total_pages), 0) FROM source_documents").fetchone()[0],
            "source_pages_indexed": conn.execute("SELECT COUNT(*) FROM source_pages").fetchone()[0],
            "metric_observations": conn.execute("SELECT COUNT(*) FROM metric_observations").fetchone()[0],
            "unverified_observations": conn.execute("SELECT COUNT(*) FROM metric_observations WHERE observation_type='MANAGEMENT_ESTIMATE'").fetchone()[0],
            "total_source_conflicts": conn.execute("SELECT COUNT(*) FROM source_conflicts").fetchone()[0],
            "open_source_conflicts": conn.execute("SELECT COUNT(*) FROM source_conflicts WHERE resolution_status IS NULL OR resolution_status IN ('OPEN','PARTLY_RESOLVED')").fetchone()[0],
            "last_ingestion_run": (conn.execute("SELECT MAX(completed_at) FROM ingestion_runs").fetchone()[0] or "")[:10] or None,
            "last_data_correction": (conn.execute("SELECT MAX(created_at) FROM data_quality_flags WHERE flag_id LIKE 'DQ-CORR-%'").fetchone()[0] or "")[:10] or None,
            "latest_source_publication": conn.execute("SELECT MAX(publication_date) FROM source_documents").fetchone()[0],
            "schema_revision": conn.execute("SELECT version_num FROM alembic_version").fetchone()[0],
        }

    return sanitize_for_json({
        "status": "success",
        "selected_quarter": sel_q,
        "currency": currency,
        "available_quarters": all_quarters,
        "executive_kpis": executive_kpis,
        "revenue_trend": revenue_trend,
        "key_takeaways": key_takeaways,
        "management_commitments": management_commitments,
        "quantitative_studies": quantitative_studies,
        "segment_tables": segment_tables,
        "aov_scatter_data": aov_scatter_data,
        "data_status": data_status,
    })
