"""
FoodIQ Competitive Gap Engine.
Computes peer comparison datasets between Eternal and Swiggy across all business segments,
strictly enforcing the 4-tier comparability governance framework and flagging structural breaks.

Phase 2.1 Comparability Governance Framework:
- LEVEL_1_DIRECTLY_COMPARABLE: Identical definition, unit, and accounting standard (e.g. dark store count).
- LEVEL_2_COMPARABLE_WITH_ADJUSTMENT: Reconcilable with explicit mathematical or policy adjustments.
- LEVEL_3_DIRECTIONALLY_COMPARABLE: Informative for directional trend analysis, but accounting boundaries differ.
- LEVEL_4_INCOMPARABLE_BLOCKED: Economically invalid comparison; direct subtraction is flagged/blocked.
"""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Any
from backend.app.analytics.repository import get_analytical_df


COMPARABILITY_TIERS = {
    'LEVEL_1_DIRECTLY_COMPARABLE': {
        'code': 'L1',
        'description': 'Identical metric definition, recognition standard, and timing. Direct subtraction valid.'
    },
    'LEVEL_2_COMPARABLE_WITH_ADJUSTMENT': {
        'code': 'L2',
        'description': 'Reconcilable with explicit disclosed adjustments or baseline normalizations.'
    },
    'LEVEL_3_DIRECTIONALLY_COMPARABLE': {
        'code': 'L3',
        'description': 'Directionally informative; underlying cost/revenue allocations differ across companies.'
    },
    'LEVEL_4_INCOMPARABLE_BLOCKED': {
        'code': 'L4',
        'description': 'Economically and mathematically invalid comparison. Direct difference calculation is blocked.'
    }
}


_FULL_LEVEL = {
    'LEVEL_1': 'LEVEL_1_DIRECTLY_COMPARABLE',
    'LEVEL_2': 'LEVEL_2_COMPARABLE_WITH_ADJUSTMENT',
    'LEVEL_3': 'LEVEL_3_DIRECTIONALLY_COMPARABLE',
    'LEVEL_4': 'LEVEL_4_INCOMPARABLE_BLOCKED',
}

# Which basis column describes the denominator of each ratio metric in the metrics table
RATIO_BASIS_COLUMN = {
    'take_rate_pct': 'take_rate_basis',
    'adj_ebitda_margin_pct': 'adj_ebitda_margin_basis',
    'contribution_margin_pct': 'contribution_margin_basis',
}


def classify_comparability(segment: str, metric: str, fiscal_year: str, quarter_num: int,
                           basis_eternal: Optional[str] = None, basis_swiggy: Optional[str] = None) -> Dict[str, Any]:
    """
    Classifies a peer comparison using the single rulebook in comparability_engine (2026-12-01).
    Ratios whose denominators differ are blocked; pairs without a reviewed rule are blocked.
    """
    from backend.app.analytics.comparability_engine import classify_metric_pair
    rule = classify_metric_pair(segment, metric, fiscal_year, quarter_num, basis_eternal, basis_swiggy)
    level = _FULL_LEVEL[rule['comparability_level']]
    is_break = rule.get('rule_id') == 'RULE-COMP-004'
    return {
        'level': level,
        'rule_id': rule.get('rule_id'),
        'is_flagged': level == 'LEVEL_4_INCOMPARABLE_BLOCKED' and is_break,
        'verdict': rule.get('verdict'),
        'note': (("STRUCTURAL BREAK: " if is_break else "") + (rule.get('explanation') or rule.get('adjustment_formula') or '')).strip(),
    }


def compute_competitive_gaps(
    segment: Optional[str] = None,
    df: Optional[pd.DataFrame] = None
) -> List[Dict[str, Any]]:
    """
    Computes side-by-side quarterly competitive comparisons between Eternal and Swiggy.
    
    Rules enforced:
    1. GOV and NOV are never subtracted directly (cross-comparison blocked).
    2. Blinkit Q2FY26+ Adjusted Revenue is classified as LEVEL_4_INCOMPARABLE_BLOCKED.
    3. Missing metrics are preserved as None, never assumed or fabricated.
    4. Every gap record is tagged with an audited comparability level (L1 to L4).
    """
    data = df if df is not None else get_analytical_df()
    
    segments_to_compare = [segment] if segment else ['Food', 'QuickCommerce', 'OutOfHome', 'SupplyChain', 'Platform', 'Consolidated']
    
    results = []
    gap_id = 1
    for seg in segments_to_compare:
        e_df = data[(data['company'] == 'Eternal') & (data['segment'] == seg)].copy()
        s_df = data[(data['company'] == 'Swiggy') & (data['segment'] == seg)].copy()
        
        if e_df.empty or s_df.empty:
            continue
            
        e_df['fy_int'] = e_df['fiscal_year'].str.replace('FY', '').astype(int)
        e_df = e_df.sort_values(['fy_int', 'quarter_num']).set_index('quarter')
        
        s_df['fy_int'] = s_df['fiscal_year'].str.replace('FY', '').astype(int)
        s_df = s_df.sort_values(['fy_int', 'quarter_num']).set_index('quarter')
        
        # Determine metrics to compare by segment
        if seg == 'Food':
            metrics = ['adj_revenue_cr', 'adj_ebitda_cr', 'adj_ebitda_margin_pct', 'take_rate_pct', 'mtu_mn']
        elif seg == 'QuickCommerce':
            metrics = ['nov_cr', 'adj_revenue_cr', 'adj_ebitda_cr', 'dark_stores']
        elif seg == 'OutOfHome':
            metrics = ['adj_revenue_cr', 'adj_ebitda_cr']
        elif seg == 'SupplyChain':
            metrics = ['adj_revenue_cr', 'adj_ebitda_cr']
        elif seg in ['Platform', 'Consolidated']:
            metrics = ['adj_revenue_cr', 'adj_ebitda_cr']
        else:
            metrics = ['adj_revenue_cr', 'adj_ebitda_cr']
            
        for q in e_df.index:
            if q in s_df.index:
                e_row = e_df.loc[q]
                s_row = s_df.loc[q]
                
                for m in metrics:
                    e_val = e_row.get(m)
                    s_val = s_row.get(m)
                    
                    if pd.notna(e_val) and pd.notna(s_val):
                        # Governance classification
                        bcol = RATIO_BASIS_COLUMN.get(m)
                        governance = classify_comparability(
                            seg, m, e_row['fiscal_year'], int(e_row['quarter_num']),
                            e_row.get(bcol) if bcol else None, s_row.get(bcol) if bcol else None
                        )
                        
                        comp_level = governance['level']
                        is_blocked = (comp_level == 'LEVEL_4_INCOMPARABLE_BLOCKED')
                        
                        # If blocked, calculate raw numerical gap for audit purposes but mark comparison blocked
                        gap_abs = round(float(e_val - s_val), 2)
                        gap_pct = round((gap_abs / abs(float(s_val)) * 100.0), 2) if float(s_val) != 0 else None
                        
                        if e_val > s_val:
                            direction = 'Eternal_ahead'
                        elif s_val > e_val:
                            direction = 'Swiggy_ahead'
                        else:
                            direction = 'Equal'

                        results.append({
                            'id': gap_id,
                            'quarter': q,
                            'fiscal_year': e_row['fiscal_year'],
                            'quarter_num': int(e_row['quarter_num']),
                            'segment': seg,
                            'metric': m,
                            'comparability_level': comp_level,
                            'comparability_tier_code': COMPARABILITY_TIERS[comp_level]['code'],
                            'is_comparison_blocked': is_blocked,
                            'eternal_value': float(e_val),
                            'swiggy_value': float(s_val),
                            'gap_absolute': gap_abs if not is_blocked else None,
                            'gap_percentage': gap_pct if not is_blocked else None,
                            'gap_absolute_unadjusted_raw': gap_abs,
                            'gap_percentage_unadjusted_raw': gap_pct,
                            'gap_direction': direction if not is_blocked else ('INCOMPARABLE_ACCOUNTING_BREAK' if governance['is_flagged'] else 'BLOCKED_NOT_COMPARABLE'),
                            'is_flagged': governance['is_flagged'],
                            'comparability_rule_id': governance['rule_id'],
                            'comparability_note': governance['note'],
                            'comparability_verdict': governance.get('verdict'),
                            'eternal_basis': e_row.get(bcol) if bcol else None,
                            'swiggy_basis': s_row.get(bcol) if bcol else None
                        })
                        gap_id += 1
                        
    return results
