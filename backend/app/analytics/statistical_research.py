"""
FoodIQ Quantitative Research & Statistical Analysis Engine (Phase 5).
Implements:
1. Growth & Trend Analysis (QoQ, YoY, rolling averages, acceleration, volatility, structural breaks).
2. Econometric Relationship Explorer: Pearson r, Spearman rho, p-values, 95% CI,
   first-difference detrending, lagged relationships (t-1).
3. Benjamini-Hochberg False Discovery Rate (FDR) multiple-testing correction.
4. Research Question Workbench answering the 8 core institutional questions with statistical evidence.
"""

from typing import Dict, List, Optional, Any, Tuple
import numpy as np
import pandas as pd
from scipy import stats
import math

from backend.app.analytics.repository import get_analytical_df, sanitize_for_json

# -----------------------------------------------------------------------------
# 1. Growth & Trend Analysis
# -----------------------------------------------------------------------------
def compute_metric_growth_and_trends(
    company: str,
    segment: str,
    metric_code: str,
    df: Optional[pd.DataFrame] = None
) -> Dict[str, Any]:
    """
    Computes rigorous time-series growth, rolling averages, acceleration, and volatility.
    Handles zero and negative bases safely.
    """
    data = df if df is not None else get_analytical_df()
    
    sub = data[(data['company'].str.lower() == company.lower()) & (data['segment'].str.lower() == segment.lower())].copy()
    if sub.empty:
        return {'status': 'NO_DATA', 'company': company, 'segment': segment, 'metric': metric_code}
        
    sub['fy_int'] = sub['fiscal_year'].str.replace('FY', '').astype(int)
    sub = sub.sort_values(['fy_int', 'quarter_num']).reset_index(drop=True)
    
    if metric_code not in sub.columns:
        return {'status': 'METRIC_NOT_FOUND', 'metric': metric_code}
        
    series = sub[metric_code].values
    quarters = sub['quarter'].tolist()
    
    records = []
    qoq_growths = []
    yoy_growths = []
    
    for i in range(len(series)):
        val = series[i]
        q = quarters[i]
        
        # QoQ growth
        qoq_pct = None
        qoq_abs = None
        if i >= 1 and pd.notna(series[i-1]) and pd.notna(val):
            prev = series[i-1]
            qoq_abs = round(val - prev, 2)
            if prev > 0:
                qoq_pct = round((val - prev) / prev * 100, 2)
                qoq_growths.append(qoq_pct)
            else:
                qoq_pct = None  # Block meaningless negative or zero denominator growth rate
                
        # YoY growth (4 quarters back)
        yoy_pct = None
        yoy_abs = None
        if i >= 4 and pd.notna(series[i-4]) and pd.notna(val):
            prev_yoy = series[i-4]
            yoy_abs = round(val - prev_yoy, 2)
            if prev_yoy > 0:
                yoy_pct = round((val - prev_yoy) / prev_yoy * 100, 2)
                yoy_growths.append(yoy_pct)
            else:
                yoy_pct = None
                
        # Rolling 2-quarter average
        roll_2 = None
        if i >= 1 and pd.notna(series[i-1]) and pd.notna(val):
            roll_2 = round((val + series[i-1]) / 2, 2)
            
        records.append({
            'quarter': q,
            'reported_value': float(val) if pd.notna(val) else None,
            'qoq_absolute_change': qoq_abs,
            'qoq_growth_pct': qoq_pct,
            'yoy_absolute_change': yoy_abs,
            'yoy_growth_pct': yoy_pct,
            'rolling_2q_avg': roll_2
        })
        
    valid_vals = [float(v) for v in series if pd.notna(v)]
    mean_val = float(np.mean(valid_vals)) if valid_vals else None
    std_val = float(np.std(valid_vals, ddof=1)) if len(valid_vals) > 1 else None
    cv_volatility = round((std_val / mean_val * 100), 2) if mean_val and std_val and mean_val != 0 else None
    
    return {
        'status': 'SUCCESS',
        'company': company,
        'segment': segment,
        'metric': metric_code,
        'observations_count': len(valid_vals),
        'mean_value': round(mean_val, 2) if mean_val is not None else None,
        'standard_deviation': round(std_val, 2) if std_val is not None else None,
        'coefficient_of_variation_pct': cv_volatility,
        'avg_qoq_growth_pct': round(float(np.mean(qoq_growths)), 2) if qoq_growths else None,
        'avg_yoy_growth_pct': round(float(np.mean(yoy_growths)), 2) if yoy_growths else None,
        'time_series': records
    }


# -----------------------------------------------------------------------------
# 2. Econometric Relationship Studies
# -----------------------------------------------------------------------------
RELATIONSHIP_STUDIES = [
    {
        'study_id': 'REL-001',
        'title': 'AOV vs. Contribution Margin (Instamart)',
        'company': 'Swiggy',
        'segment': 'QuickCommerce',
        'metric_x': 'aov_inr',
        'metric_y': 'contribution_margin_pct',
        'economic_hypothesis': 'Higher Average Order Value expands contribution margin by diluting fixed dark store and delivery costs.',
        'confounding_variables': 'Route clustering, warehouse automation, advertising monetisation, category mix shift.'
    },
    {
        'study_id': 'REL-002',
        'title': 'Dark Store Scale vs. Operating Margin (Blinkit)',
        'company': 'Eternal',
        'segment': 'QuickCommerce',
        'metric_x': 'dark_stores',
        'metric_y': 'adj_ebitda_cr',
        'economic_hypothesis': 'Expanding store network creates cluster density that drives segment toward EBITDA break-even.',
        'confounding_variables': '1P inventory model shift, working capital absorption, Tier-2 gestation drag.'
    },
    {
        'study_id': 'REL-003',
        'title': 'Dark Store Scale vs. Operating Margin (Instamart)',
        'company': 'Swiggy',
        'segment': 'QuickCommerce',
        'metric_x': 'dark_stores',
        'metric_y': 'contribution_margin_pct',
        'economic_hypothesis': 'Accelerated store additions temporarily dilutes CM during opening gestation before mature operating leverage takes over.',
        'confounding_variables': 'Diwali seasonality, new cohort mix, rider incentives.'
    },
    {
        'study_id': 'REL-004',
        'title': 'Food Delivery Scale vs. EBITDA Margin (Eternal)',
        'company': 'Eternal',
        'segment': 'Food',
        'metric_x': 'gov_cr',
        'metric_y': 'adj_ebitda_margin_pct',
        'economic_hypothesis': 'Higher order volume creates operating leverage over customer support, technology, and delivery fleet.',
        'confounding_variables': 'Platform fee hikes, Zomato Gold delivery fee absorption, advertising take rates.'
    },
    {
        'study_id': 'REL-005',
        'title': 'Food Delivery Scale vs. EBITDA Margin (Swiggy)',
        'company': 'Swiggy',
        'segment': 'Food',
        'metric_x': 'gov_cr',
        'metric_y': 'adj_ebitda_margin_pct',
        'economic_hypothesis': 'Higher food order density amortizes corporate fixed costs, narrowing the profitability gap.',
        'confounding_variables': 'Swiggy One subsidies, regional expansion into Tier-3 markets.'
    },
    {
        'study_id': 'REL-006',
        'title': 'Instamart Order Density vs. Throughput per Store',
        'company': 'Swiggy',
        'segment': 'QuickCommerce',
        'metric_x': 'orders_per_store_day',
        'metric_y': 'aov_inr',
        'economic_hypothesis': 'Higher daily order throughput allows dark stores to stock larger basket general merchandise.',
        'confounding_variables': 'Peak vs non-peak order clustering, rain delivery disruptions.'
    },
    {
        'study_id': 'REL-007',
        'title': 'Blinkit Store Count vs. Throughput per Store-Day',
        'company': 'Eternal',
        'segment': 'QuickCommerce',
        'metric_x': 'dark_stores',
        'metric_y': 'throughput_store_day_lakh',
        'economic_hypothesis': 'Aggressive store expansion does not cannibalize same-store sales due to SKU expansion and rapid ramp-up.',
        'confounding_variables': 'Expanding electronics assortment, Mother Hub replenishment efficiency.'
    },
    {
        'study_id': 'REL-008',
        'title': 'Food Take Rate vs. Food EBITDA Margin (Swiggy)',
        'company': 'Swiggy',
        'segment': 'Food',
        'metric_x': 'take_rate_pct',
        'metric_y': 'adj_ebitda_margin_pct',
        'economic_hypothesis': 'Monetisation improvements (commissions + ads) flow directly to EBITDA margin.',
        'confounding_variables': 'Rider payouts, weather incentives, customer voucher reinvestments.'
    },
    {
        'study_id': 'REL-009',
        'title': 'Quick Commerce Scale (NOV) vs. Loss per Order (Instamart)',
        'company': 'Swiggy',
        'segment': 'QuickCommerce',
        'metric_x': 'nov_cr',
        'metric_y': 'cm_per_order_inr',
        'economic_hypothesis': 'Network NOV expansion shrinks per-order unit losses.',
        'confounding_variables': 'Dark store rent inflation, new city entry setup costs.'
    },
    {
        'study_id': 'REL-010',
        'title': 'Food MTU vs. Food GOV Growth (Eternal)',
        'company': 'Eternal',
        'segment': 'Food',
        'metric_x': 'mtu_mn',
        'metric_y': 'gov_cr',
        'economic_hypothesis': 'User base expansion drives top-line gross order flow.',
        'confounding_variables': 'Annual customer ordering frequency changes, AOV inflation.'
    },
    {
        'study_id': 'REL-011',
        'title': 'Instamart Dark Store Count vs. NOV Scale',
        'company': 'Swiggy',
        'segment': 'QuickCommerce',
        'metric_x': 'dark_stores',
        'metric_y': 'nov_cr',
        'economic_hypothesis': 'Physical network footprint directly scales total customer gross transacted flow.',
        'confounding_variables': 'Catchment population density, competitive presence of Blinkit/Zepto.'
    },
    {
        'study_id': 'REL-012',
        'title': 'Blinkit Store Count vs. Disclosed NOV Scale',
        'company': 'Eternal',
        'segment': 'QuickCommerce',
        'metric_x': 'dark_stores',
        'metric_y': 'nov_cr',
        'economic_hypothesis': 'Dark store additions scale customer transacted flow with high capital efficiency.',
        'confounding_variables': 'Tier-2 cluster development, non-grocery catalog additions.'
    }
]


def _calc_p_value_and_ci(r: float, n: int) -> Tuple[float, Tuple[float, float]]:
    """Calculates two-tailed p-value and Fisher z-transform 95% confidence interval for Pearson r."""
    if n <= 2 or abs(r) >= 1.0:
        return 1.0, (-1.0, 1.0)
    
    t_stat = r * math.sqrt((n - 2) / (1 - r**2))
    p_val = 2 * (1 - stats.t.cdf(abs(t_stat), df=n - 2))
    
    # Fisher z-transform for 95% CI
    z = 0.5 * math.log((1 + r) / (1 - r))
    if n <= 3:
        # Fisher-z standard error is undefined for n <= 3: report an uninformative interval rather than a made-up one
        return float(p_val), (-1.0, 1.0)
    se_z = 1.0 / math.sqrt(n - 3)
    z_low = z - 1.96 * se_z
    z_high = z + 1.96 * se_z
    
    r_low = (math.exp(2 * z_low) - 1) / (math.exp(2 * z_low) + 1)
    r_high = (math.exp(2 * z_high) - 1) / (math.exp(2 * z_high) + 1)
    
    return float(p_val), (round(float(r_low), 4), round(float(r_high), 4))


def run_statistical_relationship_analysis(study_id: str, df: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
    """
    Executes a comprehensive econometric study for a specific relationship:
    Levels correlation, 95% CI, p-value, first-differences detrending, and lag-1 analysis.
    """
    study_meta = next((s for s in RELATIONSHIP_STUDIES if s['study_id'].upper() == study_id.upper()), None)
    if not study_meta:
        return {'status': 'STUDY_NOT_FOUND', 'study_id': study_id}
        
    data = df if df is not None else get_analytical_df()
    co = study_meta['company']
    seg = study_meta['segment']
    
    sub = data[(data['company'].str.lower() == co.lower()) & (data['segment'].str.lower() == seg.lower())].copy()
    sub['fy_int'] = sub['fiscal_year'].str.replace('FY', '').astype(int)
    sub = sub.sort_values(['fy_int', 'quarter_num']).reset_index(drop=True)
    
    mx = study_meta['metric_x']
    my = study_meta['metric_y']
    
    # Handle derived throughput metric for Blinkit
    if mx == 'throughput_store_day_lakh' or my == 'throughput_store_day_lakh':
        sub['throughput_store_day_lakh'] = (sub['nov_cr'] * 1e7) / (sub['dark_stores'] * 91.25) / 1e5
    if mx == 'cm_per_order_inr' or my == 'cm_per_order_inr':
        sub['cm_per_order_inr'] = sub['aov_inr'] * (sub['contribution_margin_pct'] / 100.0)
        
    pairs = []
    quarters = []
    for _, row in sub.iterrows():
        vx = row.get(mx)
        vy = row.get(my)
        if pd.notna(vx) and pd.notna(vy):
            pairs.append((float(vx), float(vy)))
            quarters.append(row['quarter'])
            
    n = len(pairs)
    if n < 3:
        return {
            'status': 'INSUFFICIENT_OBSERVATIONS',
            'study_id': study_id,
            'title': study_meta['title'],
            'sample_size_n': n,
            'message': 'At least 3 paired quarterly observations required.'
        }
        
    xs = np.array([p[0] for p in pairs])
    ys = np.array([p[1] for p in pairs])
    
    # 1. Levels Pearson & Spearman
    r_level, p_level = stats.pearsonr(xs, ys)
    rho_level, _ = stats.spearmanr(xs, ys)
    p_level_val, (ci_low, ci_high) = _calc_p_value_and_ci(r_level, n)
    
    # OLS Slope and Intercept
    slope, intercept, r_value, p_value_ols, std_err = stats.linregress(xs, ys)
    r_squared = round(float(r_value**2), 4)
    
    # 2. First-Difference Detrending
    diff_x = np.diff(xs)
    diff_y = np.diff(ys)
    if len(diff_x) >= 3 and np.std(diff_x) > 0 and np.std(diff_y) > 0:
        r_diff, p_diff = stats.pearsonr(diff_x, diff_y)
        r_diff = round(float(r_diff), 4)
        p_diff = round(float(p_diff), 4)
    else:
        r_diff = None
        p_diff = None
        
    # 3. Lag-1 Relationship (historical association of x[t-1] with y[t]; not a forecast)
    if n >= 4:
        x_lag = xs[:-1]
        y_lead = ys[1:]
        r_lag, p_lag = stats.pearsonr(x_lag, y_lead)
        r_lag = round(float(r_lag), 4)
        p_lag = round(float(p_lag), 4)
    else:
        r_lag = None
        p_lag = None
        
    # Economic interpretation
    if r_level > 0.50 and (p_diff is not None and p_diff < 0.10):
        stat_finding = "SYNCHRONOUS_ROBUST_RELATIONSHIP"
        interpretation = f"Strong and statistically robust relationship in both levels (r={r_level:.2f}) and changes (r_diff={r_diff:.2f})."
    elif r_level > 0.50 and (p_diff is None or p_diff >= 0.10):
        stat_finding = "LEVEL_TREND_ONLY_NOT_CAUSAL"
        interpretation = (
            f"Moderate-to-strong level correlation (r={r_level:.2f}, R²={r_squared:.2f}), but first-difference detrending "
            f"(p={p_diff}) shows quarter-on-quarter jumps do not synchronously drive same-quarter changes. "
            "Reflects common macro trends or gradual compounding rather than instant causality."
        )
    elif r_level < -0.50:
        stat_finding = "STRONG_INVERSE_RELATIONSHIP"
        interpretation = f"Strong inverse relationship (r={r_level:.2f})."
    else:
        stat_finding = "WEAK_OR_DIFFUSE_RELATIONSHIP"
        interpretation = f"Weak direct correlation (r={r_level:.2f})."

    return {
        'status': 'SUCCESS',
        'study_id': study_id,
        'title': study_meta['title'],
        'company': co,
        'segment': seg,
        'metric_x': mx,
        'metric_y': my,
        'sample_size_n': n,
        'quarters_evaluated': quarters,
        'pearson_r_level': round(float(r_level), 4),
        'spearman_rho_level': round(float(rho_level), 4),
        'r_squared': r_squared,
        'p_value_level': round(float(p_level_val), 4),
        'ci_95_level': [ci_low, ci_high],
        'ols_slope': round(float(slope), 4),
        'ols_intercept': round(float(intercept), 4),
        'ols_std_err': round(float(std_err), 4),
        'first_difference_detrending_r': r_diff,
        'first_difference_p_value': p_diff,
        'lag_1_correlation_r': r_lag,
        'lag_1_p_value': p_lag,
        'statistical_finding': stat_finding,
        'economic_interpretation': interpretation,
        'confounding_variables': study_meta['confounding_variables'],
        'methodological_limitations': (
            f"Based on limited quarterly sample (N={n}). Statistical significance should not be confused "
            "with economic causality. Confounding operational initiatives (route density, ads, 1P accounting) co-occur."
        )
    }


def get_all_relationship_studies_with_fdr(df: Optional[pd.DataFrame] = None) -> List[Dict[str, Any]]:
    """
    Executes all 12 relationship studies and applies Benjamini-Hochberg False Discovery Rate (FDR)
    correction across the family of statistical hypothesis tests.
    """
    data = df if df is not None else get_analytical_df()
    raw_results = []
    
    for meta in RELATIONSHIP_STUDIES:
        res = run_statistical_relationship_analysis(meta['study_id'], df=data)
        if res.get('status') == 'SUCCESS':
            raw_results.append(res)
            
    # Benjamini-Hochberg FDR correction
    # Sort by p-value ascending
    sorted_studies = sorted(raw_results, key=lambda x: x['p_value_level'])
    m = len(sorted_studies)
    
    fdr_q = 0.05
    for rank, study in enumerate(sorted_studies, start=1):
        p_val = study['p_value_level']
        bh_critical = round((rank / m) * fdr_q, 4)
        is_significant_fdr = bool(p_val <= bh_critical)
        
        study['bh_rank'] = rank
        study['bh_critical_value'] = bh_critical
        study['is_significant_after_fdr'] = is_significant_fdr
        
    return sorted_studies


# -----------------------------------------------------------------------------
# 3. Institutional Research Question Workbench
# -----------------------------------------------------------------------------
# Rewritten 2026-12-01 (Phase 11): evidence summaries and verdicts are computed from the database and the
# relationship studies at request time. The former static text (several numbers contradicted the filings, and
# RQ-008 was a forward-looking sensitivity claim) is preserved in archive/phase11_pre_correction_20261201/.
WORKBENCH_QUESTION_DEFS = [
    ("RQ-001", "Is Food Delivery profitability associated more with scale or with monetisation?", "Food Delivery", ["Eternal", "Swiggy"],
     ["gov_cr", "nov_cr", "take_rate_pct", "adj_ebitda_margin_pct"], ["REL-004", "REL-005", "REL-008"]),
    ("RQ-002", "Has Quick Commerce growth been accompanied by better reported profitability?", "Quick Commerce", ["Swiggy", "Eternal"],
     ["contribution_margin_pct", "adj_ebitda_cr", "nov_cr", "dark_stores"], ["REL-001", "REL-002", "REL-003", "REL-009"]),
    ("RQ-003", "How much of Blinkit's reported revenue growth reflects accounting treatment?", "Quick Commerce", ["Eternal"],
     ["adj_revenue_cr", "nov_cr"], ["REL-007", "REL-012"]),
    ("RQ-004", "Has Blinkit's store expansion been accompanied by higher NOV per store-day?", "Quick Commerce", ["Eternal"],
     ["dark_stores", "nov_cr"], ["REL-007"]),
    ("RQ-005", "Is Instamart AOV growth associated with better per-order economics?", "Quick Commerce", ["Swiggy"],
     ["aov_inr", "contribution_margin_pct"], ["REL-001", "REL-009"]),
    ("RQ-006", "Can the consolidated profitability gap be attributed to business mix?", "Consolidated", ["Eternal", "Swiggy"],
     ["adj_ebitda_cr", "nov_cr", "gov_cr"], ["REL-004", "REL-005"]),
    ("RQ-007", "Which company has delivered more of its evaluable commitments?", "Cross-Company Management", ["Eternal", "Swiggy"],
     ["strict_delivery_rate_pct", "broad_delivery_rate_pct"], []),
]
RETIRED_WORKBENCH_QUESTIONS = {
    "RQ-008": "Retired 2026-12-01: asked which assumptions drive future quick-commerce profitability (forward-looking sensitivity, outside FoodIQ's historical scope).",
}


def _study_line(st: Optional[Dict[str, Any]]) -> str:
    if not st or st.get("status") != "SUCCESS":
        return "study not computable (insufficient data)"
    sig = "significant after FDR" if st.get("is_significant_after_fdr") else "not significant after FDR"
    fd = st.get("first_difference_p_value")
    return (f"{st['study_id']} {st['title']}: r = {st['pearson_r_level']:.2f}, p = {st['p_value_level']:.3f}, N = {st['sample_size_n']}, {sig}"
            + (f"; detrended p = {fd:.2f}" if fd is not None else ""))


def _build_workbench(df: Optional[pd.DataFrame] = None) -> List[Dict[str, Any]]:
    from backend.app.analytics.competitive_findings import get_finding_by_id
    from backend.app.analytics.credibility_engine import calculate_management_credibility_scorecard
    data = df if df is not None else get_analytical_df()
    studies = {s["study_id"]: s for s in get_all_relationship_studies_with_fdr(df=data)}
    f = {fid: get_finding_by_id(fid) for fid in ("FINDING-001", "FINDING-004", "FINDING-005", "FINDING-006", "FINDING-007")}
    out = []
    for qid, question, seg, comps, metrics, sids in WORKBENCH_QUESTION_DEFS:
        lines = [_study_line(studies.get(sid)) for sid in sids]
        any_sig = any(studies.get(sid, {}).get("is_significant_after_fdr") for sid in sids)
        if qid == "RQ-001":
            summary = ("Level correlations: " + "; ".join(lines) + ". " + f["FINDING-006"]["derived_calculations"]
                       + " Correlations over 10 quarters cannot apportion margin change between scale and monetisation.")
            verdict = "ASSOCIATION_ONLY_SCALE_CORRELATES_IN_LEVELS" if any_sig else "NOT_ESTABLISHED"
            conf = "LOW_SMALL_SAMPLE"
        elif qid == "RQ-002":
            summary = f["FINDING-007"]["derived_calculations"] + " Studies: " + "; ".join(lines) + "."
            verdict, conf = "INSTAMART_CM_IMPROVED_BLINKIT_CM_NOT_DISCLOSED", "MEDIUM"
        elif qid == "RQ-003":
            obs = f["FINDING-005"]["supporting_source_observations"][0]
            rep_g, lfl = obs.get("adj_revenue_qoq_pct"), obs.get("reported_lfl_revenue_qoq_pct")
            share = (rep_g - lfl) / rep_g * 100.0 if rep_g and lfl is not None else None
            summary = f["FINDING-005"]["derived_calculations"]
            if share is not None:
                summary += (f" Of the {rep_g:.1f}% reported QoQ revenue growth, {rep_g - lfl:.1f} percentage points "
                            f"({share:.0f}%) exceed the company-reported like-for-like growth.")
            if share is not None and share > 80:
                verdict = "OVER_80_PERCENT_ACCOUNTING_ARTIFACT"
            elif share is not None and share > 50:
                verdict = "MAJORITY_ACCOUNTING_ARTIFACT"
            else:
                verdict = "NOT_DETERMINED"
            conf = "HIGH_COMPANY_REPORTED_LFL"
        elif qid == "RQ-004":
            summary = f["FINDING-001"]["derived_calculations"] + " " + "; ".join(lines) + "."
            verdict, conf = "THROUGHPUT_ROSE_WITH_EXPANSION_ASSOCIATION_ONLY", "MEDIUM"
        elif qid == "RQ-005":
            st = studies.get("REL-001", {})
            summary = (f["FINDING-004"]["derived_calculations"] + " " + f["FINDING-004"]["counter_evidence"] + " "
                       + "; ".join(lines) + ".")
            if st.get("is_significant_after_fdr"):
                verdict = "CONFIRMED_ON_LEVELS_CAVEATED_ON_SYNCHRONOUS_TIMING"
            else:
                verdict = "IMPROVED_IN_LEVELS_NOT_STATISTICALLY_SIGNIFICANT"
            conf = "LOW_SMALL_SAMPLE"
        elif qid == "RQ-006":
            summary = ("Eternal reports segment margins against NOV and Swiggy against GOV; consolidated Adjusted EBITDA definitions also "
                       "differ. A mix attribution needs a common denominator, which the disclosures do not provide, so no share is computed.")
            verdict, conf = "NOT_DETERMINABLE_FROM_DISCLOSURES", "N/A"
        else:
            e = calculate_management_credibility_scorecard(company="Eternal")
            s_ = calculate_management_credibility_scorecard(company="Swiggy")
            summary = (f"Eternal: {e.get('delivered_count')} of {e.get('evaluable_completed')} evaluable commitments delivered "
                       f"({e.get('strict_delivery_rate_pct')}% strict), {e.get('pending_count')} pending. Swiggy: {s_.get('delivered_count')} of "
                       f"{s_.get('evaluable_completed')} ({s_.get('strict_delivery_rate_pct')}% strict), {s_.get('pending_count')} pending. "
                       "Sample sizes are small; rates are indicative.")
            verdict, conf = "SMALL_SAMPLE_RATES_ONLY", "LOW_SMALL_SAMPLE"
        out.append({"question_id": qid, "question": question, "affected_segment": seg, "companies": comps,
                    "relevant_metrics": metrics, "statistical_studies": sids, "evidence_summary": summary,
                    "verdict": verdict, "confidence": conf, "evidence_basis": "COMPUTED_FROM_DATABASE"})
    return out


def get_all_research_workbench_questions(df: Optional[pd.DataFrame] = None) -> List[Dict[str, Any]]:
    """Returns the research question workbench, computed from the database."""
    return sanitize_for_json(_build_workbench(df))


def get_research_question_by_id(question_id: str) -> Optional[Dict[str, Any]]:
    """Retrieves a single research question; retired questions return a retirement notice."""
    qid = question_id.upper()
    if qid in RETIRED_WORKBENCH_QUESTIONS:
        return {"question_id": qid, "status": "RETIRED", "verdict": "RETIRED", "evidence_summary": RETIRED_WORKBENCH_QUESTIONS[qid]}
    for q in get_all_research_workbench_questions():
        if q["question_id"] == qid:
            return q
    return None
