"""
Repository and data preparation for FoodIQ Financial Analytics Layer.
Materializes the normalized metrics fact table and guidance log in foodiq.db,
enabling both relational ORM queries and SQL analytical queries.
"""

import sqlite3
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Any
from backend.app.config import settings

SEGMENT_MAP = {
    'SWIGGY_FOOD': 'Food',
    'SWIGGY_QUICK_COMMERCE': 'QuickCommerce',
    'SWIGGY_OUT_OF_HOME': 'OutOfHome',
    'SWIGGY_SUPPLY_CHAIN': 'SupplyChain',
    'SWIGGY_PLATFORM_INNOVATIONS': 'PlatformInnovations',
    'SWIGGY_PLATFORM': 'Platform',
    'SWIGGY_CONSOLIDATED': 'Consolidated',
    'ETERNAL_FOOD': 'Food',
    'ETERNAL_QUICK_COMMERCE': 'QuickCommerce',
    'ETERNAL_GOING_OUT': 'OutOfHome',
    'ETERNAL_HYPERPURE': 'SupplyChain',
    'ETERNAL_B2C': 'Platform',
    'ETERNAL_CONSOLIDATED': 'Consolidated'
}

COMPANY_MAP = {
    'SWIGGY': 'Swiggy',
    'ETERNAL': 'Eternal'
}


def sanitize_for_json(obj: Any) -> Any:
    """Recursively converts numpy numbers and NaN to standard Python types for JSON serialization."""
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    elif isinstance(obj, list):
        return [sanitize_for_json(v) for v in obj]
    elif isinstance(obj, (np.integer,)):
        return int(obj)
    elif isinstance(obj, (np.floating, float)):
        return None if np.isnan(obj) else float(obj)
    elif isinstance(obj, (np.bool_,)):
        return bool(obj)
    elif isinstance(obj, np.ndarray):
        return [sanitize_for_json(v) for v in obj.tolist()]
    return obj


def _get_sqlite_path(db_path: Optional[str] = None) -> str:
    if db_path:
        return db_path
    url = getattr(settings, 'DATABASE_URL', 'sqlite:///data/foodiq.db')
    if url.startswith('sqlite:///'):
        return url.replace('sqlite:///', '')
    return 'data/foodiq.db'


def _first_reported(val_map: Dict[str, Any], candidates: List[str]):
    """Returns (value, metric_id) for the first candidate with a reported, non-NaN value; (None, None) otherwise.
    Zero is a valid reported value."""
    for mid in candidates:
        v = val_map.get(mid)
        if v is None:
            continue
        try:
            if np.isnan(v):
                continue
        except TypeError:
            pass
        return float(v), mid
    return None, None


def build_and_materialize_analytical_tables(db_path: Optional[str] = None) -> pd.DataFrame:
    """
    Extracts all observations from metric_observations and materializes:
    1. 'metrics' table - wide normalized fact table matching project specification.
    2. 'guidance_log' table - forward guidance tracker with delivery status.
    3. 'competitive_gaps' table - quarterly competitive comparison table.
    """
    path = _get_sqlite_path(db_path)
    conn = sqlite3.connect(path)
    
    # Extract observations
    obs_query = """
    SELECT 
        mo.company_id,
        mo.segment_id,
        mo.fiscal_year,
        mo.fiscal_quarter,
        mo.period_end_date,
        mo.metric_id,
        mo.value,
        mo.denominator_basis,
        sd.original_file_name as source_doc,
        sp.pdf_page_number as source_page
    FROM metric_observations mo
    JOIN source_documents sd ON mo.source_document_id = sd.document_id
    LEFT JOIN source_pages sp ON mo.source_page_id = sp.page_id
    -- Phase 11 (2026-12-01): unverified seed values (MANAGEMENT_ESTIMATE, e.g. Swiggy quick-commerce NOV in INR crore,
    -- see source_conflicts SC-008) stay in metric_observations but are excluded from the analytical tables.
    WHERE mo.observation_type != 'MANAGEMENT_ESTIMATE'
    """
    df = pd.read_sql_query(obs_query, conn)
    
    df['segment'] = df['segment_id'].map(SEGMENT_MAP)
    df['company'] = df['company_id'].map(COMPANY_MAP)
    df['quarter'] = df['fiscal_quarter'] + df['fiscal_year']
    df['quarter_num'] = df['fiscal_quarter'].str.replace('Q', '').astype(int)
    
    grouped = df.groupby(['company', 'segment', 'quarter', 'fiscal_year', 'quarter_num', 'period_end_date'])
    
    rows = []
    for (comp, seg, q, fy, qn, ped), group in grouped:
        val_map = dict(zip(group['metric_id'], group['value']))
        basis_map = dict(zip(group['metric_id'], group['denominator_basis']))

        def _pct_basis(metric_id):
            b = basis_map.get(metric_id) if metric_id else None
            return f"REPORTED_PCT_OF_{str(b).upper().replace(' ', '_')}" if b else None
        doc = group['source_doc'].iloc[0]
        page = group['source_page'].iloc[0] if pd.notna(group['source_page'].iloc[0]) else None
        
        # Explicit, ordered metric lookup (2026-12-01). Each candidate list only contains metrics that measure
        # the same thing; the first metric actually reported for this (company, segment, quarter) is used.
        # A reported 0 is kept (no truthiness test) and NULL/NaN stays missing. The metric used is recorded.
        gov, gov_src = _first_reported(val_map, ['swiggy_gov_cr', 'swiggy_b2c_gov_cr', 'eternal_food_gov', 'eternal_qcomm_gov',
                                                 'eternal_going_out_gov', 'eternal_b2c_gov'])
        nov, nov_src = _first_reported(val_map, ['swiggy_nov_cr', 'eternal_food_nov', 'eternal_qcomm_nov',
                                                 'eternal_going_out_nov', 'eternal_b2c_nov'])
        # Adjusted revenue only; reported revenue (swiggy_revenue_cr) is a different measure and kept separately
        adj_rev, adj_rev_src = _first_reported(val_map, ['swiggy_adjusted_revenue_cr', 'eternal_food_adj_rev', 'eternal_qcomm_adj_rev',
                                                         'eternal_going_out_adj_rev', 'eternal_hyperpure_rev', 'eternal_consolidated_adj_rev',
                                                         'swiggy_consolidated_adj_revenue_cr'])
        reported_rev, reported_rev_src = _first_reported(val_map, ['swiggy_revenue_cr'])
        adj_ebitda, adj_ebitda_src = _first_reported(val_map, ['swiggy_adjusted_ebitda_cr', 'swiggy_consolidated_adj_ebitda_cr',
                                                               'eternal_food_adj_ebitda', 'eternal_qcomm_adj_ebitda', 'eternal_going_out_adj_ebitda',
                                                               'eternal_hyperpure_adj_ebitda', 'eternal_consolidated_adj_ebitda'])
        orders, _ = _first_reported(val_map, ['swiggy_total_orders_mn', 'swiggy_b2c_total_orders_mn'])
        aov, _ = _first_reported(val_map, ['swiggy_aov_inr'])
        mtu, _ = _first_reported(val_map, ['swiggy_mtu_mn', 'swiggy_platform_mtu_mn'])
        cm_pct, cm_src = _first_reported(val_map, ['swiggy_contribution_margin_pct'])
        ebitda_margin_pct, ebitda_margin_src = _first_reported(val_map, ['swiggy_adjusted_ebitda_margin_pct', 'swiggy_b2c_adj_ebitda_margin_pct'])

        # Denominator bases are recorded explicitly (2026-12-01): a derived ratio uses NOV when the
        # company reports NOV for that segment, otherwise GOV, and the basis used is stored alongside
        # the value so NOV- and GOV-based ratios are never presented as the same measure.
        has_nov = nov is not None and not np.isnan(nov)
        has_gov = gov is not None and not np.isnan(gov)
        ebitda_margin_basis = _pct_basis(ebitda_margin_src) if ebitda_margin_pct is not None else None

        # Derived ratios follow the registry's derived contracts exactly (2026-12-02, Milestone 5): one basis per
        # company, never a fallback to another measure. Eternal: % of NOV (DERIVED.ETERNAL.*_NOV); Swiggy: % of GOV
        # (DERIVED.SWIGGY.TAKE_RATE_GOV). Blinkit revenue / NOV is not a take rate after the 1P switch (Q2FY26).
        post_1p = comp == 'Eternal' and seg == 'QuickCommerce' and (int(fy[2:]), int(qn)) >= (26, 2)
        if comp == 'Eternal':
            ebitda_margin_pct, ebitda_margin_basis = None, None
            if adj_ebitda is not None and has_nov and nov > 0:
                ebitda_margin_pct = round((adj_ebitda / nov) * 100.0, 2)
                ebitda_margin_basis = 'DERIVED_ADJ_EBITDA_OVER_NOV'
        take_rate, take_rate_basis = None, None
        base_val, basis_name = (nov, 'NOV') if comp == 'Eternal' else (gov, 'GOV')
        base_ok = has_nov if comp == 'Eternal' else has_gov
        if adj_rev is not None and base_ok and base_val > 0 and not post_1p:
            take_rate = round((adj_rev / base_val) * 100.0, 2)
            take_rate_basis = f'DERIVED_ADJ_REVENUE_OVER_{basis_name}'

        nov_pct_gov, _ = _first_reported(val_map, ['swiggy_nov_pct_of_gov'])
        if nov_pct_gov is None and has_gov and has_nov and gov > 0:
            nov_pct_gov = round((nov / gov) * 100.0, 1)
            
        dark_stores, _ = _first_reported(val_map, ['swiggy_active_dark_stores_exit', 'eternal_qcomm_darkstores'])
        dark_store_area, _ = _first_reported(val_map, ['swiggy_active_dark_store_area_mn_sqft'])
        orders_per_store_day, _ = _first_reported(val_map, ['swiggy_orders_per_dark_store_per_day'])
        gov_per_sqft, _ = _first_reported(val_map, ['swiggy_gov_per_unit_area_inr_per_sqft'])
        active_rest, _ = _first_reported(val_map, ['swiggy_active_restaurant_partners_k', 'swiggy_active_restaurants_k'])

        rows.append({
            'company': comp,
            'quarter': q,
            'fiscal_year': fy,
            'quarter_num': qn,
            'period_end_date': ped,
            'segment': seg,
            'gov_cr': gov,
            'gov_source_metric': gov_src,
            'nov_cr': nov,
            'nov_source_metric': nov_src,
            'adj_revenue_cr': adj_rev,
            'adj_revenue_source_metric': adj_rev_src,
            'reported_revenue_cr': reported_rev,
            'total_orders_mn': orders,
            'mtu_mn': mtu,
            'aov_inr': aov,
            'nov_pct_of_gov': nov_pct_gov,
            'take_rate_pct': take_rate,
            'take_rate_basis': take_rate_basis,
            'contribution_margin_pct': cm_pct,
            'contribution_margin_basis': _pct_basis(cm_src) if cm_pct is not None else None,
            'adj_ebitda_cr': adj_ebitda,
            'adj_ebitda_source_metric': adj_ebitda_src,
            'adj_ebitda_margin_pct': ebitda_margin_pct,
            'adj_ebitda_margin_basis': ebitda_margin_basis,
            'active_restaurants_k': active_rest,
            'dark_stores': dark_stores,
            'dark_store_area_mn_sqft': dark_store_area,
            'orders_per_dark_store_per_day': orders_per_store_day,
            'gov_per_unit_area_inr_per_sqft': gov_per_sqft,
            'source_doc': doc,
            'source_page': int(page) if page is not None and not np.isnan(page) else None,
            'data_quality_flag': None
        })

    wide_df = pd.DataFrame(rows)
    wide_df['fy_int'] = wide_df['fiscal_year'].str.replace('FY', '').astype(int)
    wide_df = wide_df.sort_values(['company', 'segment', 'fy_int', 'quarter_num']).drop(columns=['fy_int']).reset_index(drop=True)
    wide_df['id'] = wide_df.index + 1
    
    # Materialize 'metrics' table
    wide_df.to_sql('metrics', conn, if_exists='replace', index=False)
    
    # Build guidance_log table
    guidance_query = """
    SELECT 
        g.guidance_id as id,
        CASE WHEN g.company_id = 'SWIGGY' THEN 'Swiggy' ELSE 'Eternal' END as company,
        g.issued_in_quarter as issued_quarter,
        g.metric_targeted as metric,
        g.verbatim_quote as guidance_text,
        g.target_deadline_quarter as target_quarter,
        g.target_value_numeric as target_value,
        o.actual_value_numeric as actual_value,
        CASE 
            WHEN o.status LIKE '%MET%' OR o.status LIKE '%DELIVERED%' THEN 1
            WHEN o.status LIKE '%MISSED%' THEN 0
            ELSE NULL
        END as met,
        o.status as outcome_status,
        sd.original_file_name as source_doc,
        sp.pdf_page_number as source_page
    FROM management_guidance g
    JOIN source_pages sp ON g.source_page_id = sp.page_id
    JOIN source_documents sd ON sp.document_id = sd.document_id
    LEFT JOIN guidance_outcomes o ON g.guidance_id = o.guidance_id
    """
    guidance_df = pd.read_sql_query(guidance_query, conn)
    guidance_df.to_sql('guidance_log', conn, if_exists='replace', index=False)
    
    # Build competitive_gaps table from the governed gap engine (2026-12-01): every row carries its
    # comparability level and verdict, and gap values are NULL where the comparison is blocked.
    from backend.app.analytics.competitive_gaps import compute_competitive_gaps
    gaps = []
    for g in compute_competitive_gaps(df=wide_df):
        gaps.append({
            'id': g['id'],
            'quarter': g['quarter'],
            'segment': g['segment'],
            'metric': g['metric'],
            'eternal_value': round(float(g['eternal_value']), 2),
            'swiggy_value': round(float(g['swiggy_value']), 2),
            'gap_absolute': g['gap_absolute'],
            'gap_pct': g['gap_percentage'],
            'gap_direction': g['gap_direction'],
            'comparability_level': g['comparability_level'],
            'comparability_verdict': g.get('comparability_verdict'),
            'comparability_rule_id': g['comparability_rule_id'],
            'eternal_basis': g.get('eternal_basis'),
            'swiggy_basis': g.get('swiggy_basis'),
        })

    gap_df = pd.DataFrame(gaps)
    gap_df.to_sql('competitive_gaps', conn, if_exists='replace', index=False)
    
    conn.close()
    return wide_df


def get_analytical_df(db_path: Optional[str] = None) -> pd.DataFrame:
    """Retrieves the wide analytical metrics dataframe from SQLite."""
    path = _get_sqlite_path(db_path)
    conn = sqlite3.connect(path)
    df = pd.read_sql_query("SELECT * FROM metrics", conn)
    conn.close()
    return df
