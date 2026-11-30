"""
FoodIQ Formal Comparability Engine (Phase 3).
Central, reusable governance engine classifying peer metric comparisons into 4 formal levels:
- LEVEL 1: DIRECTLY COMPARABLE
- LEVEL 2: COMPARABLE WITH ADJUSTMENT
- LEVEL 3: DIRECTIONALLY COMPARABLE
- LEVEL 4: INCOMPARABLE (Prohibited from direct ranking or subtraction)
"""

from typing import Dict, List, Optional, Any
import pandas as pd
from backend.app.analytics.repository import get_analytical_df, sanitize_for_json


COMPARABILITY_LEVELS = {
    'LEVEL_1': {
        'tier_code': 'L1',
        'name': 'DIRECTLY_COMPARABLE',
        'description': 'Economic definitions, units, reporting scope, and accounting bases are fully aligned. Direct subtraction and ratio calculation are permitted.',
        'allows_direct_subtraction': True,
        'requires_adjustment': False
    },
    'LEVEL_2': {
        'tier_code': 'L2',
        'name': 'COMPARABLE_WITH_ADJUSTMENT',
        'description': 'Direct comparison is valid only after applying a documented, reproducible mathematical adjustment or normalization.',
        'allows_direct_subtraction': True,
        'requires_adjustment': True
    },
    'LEVEL_3': {
        'tier_code': 'L3',
        'name': 'DIRECTIONALLY_COMPARABLE',
        'description': 'Trends, growth rates, and trajectories may be compared, but absolute magnitudes or accounting presentation boundaries differ. Peer rankings on levels are blocked.',
        'allows_direct_subtraction': False,
        'requires_adjustment': False
    },
    'LEVEL_4': {
        'tier_code': 'L4',
        'name': 'INCOMPARABLE',
        'description': 'Underlying economic definitions or accounting treatments are incompatible. Direct mathematical subtraction and peer ranking are strictly prohibited.',
        'allows_direct_subtraction': False,
        'requires_adjustment': False
    }
}


# Master Comparability Rulebook across all segments and metrics
MASTER_COMPARABILITY_REGISTRY = [
    {
        'rule_id': 'RULE-COMP-001',
        'segment': 'QuickCommerce',
        'metric_name': 'dark_stores',
        'company_a_metric_id': 'eternal_qcomm_darkstores',
        'company_b_metric_id': 'swiggy_qcomm_darkstores',
        'comparability_level': 'LEVEL_1',
        'units': 'count',
        'native_def_a': 'Active operational dark stores at period end (Blinkit)',
        'native_def_b': 'Active operational dark stores at period end (Instamart)',
        'numerators_a': 'Total operating physical stores',
        'denominators_a': 'None (Count)',
        'numerators_b': 'Total operating physical stores',
        'denominators_b': 'None (Count)',
        'reporting_basis_a': 'Period-end physical operating count',
        'reporting_basis_b': 'Period-end physical operating count',
        'adjustment_formula': None,
        'adjustment_inputs': None,
        'source_citations': 'Eternal Shareholder Letters; Swiggy Shareholder Letters & Prospectus',
        'known_limitations': 'Store footprints vary (Instamart average ~3,000-3,500 sq ft; Blinkit expanded to 4,000-5,000 sq ft in larger hubs).',
        'explanation': 'Both companies report physical active dark store locations at the end of each fiscal quarter.',
        'validation_status': 'VERIFIED'
    },
    {
        'rule_id': 'RULE-COMP-002',
        'segment': 'QuickCommerce',
        'metric_name': 'nov_cr',
        'company_a_metric_id': 'eternal_qcomm_nov',
        'company_b_metric_id': 'swiggy_qcomm_nov',
        'comparability_level': 'LEVEL_1',
        'units': 'INR Crores',
        'native_def_a': 'Net Order Value: Gross merchandise order value net of customer discounts',
        'native_def_b': 'Net Order Value: Gross order value net of platform and restaurant/merchant discounts',
        'numerators_a': 'Customer billings net of vouchers/discounts',
        'denominators_a': 'None (Currency Cr)',
        'numerators_b': 'Customer billings net of vouchers/discounts',
        'denominators_b': 'None (Currency Cr)',
        'reporting_basis_a': 'Net merchandise flow (Ind AS 115)',
        'reporting_basis_b': 'Net merchandise flow (Ind AS 115)',
        'adjustment_formula': None,
        'adjustment_inputs': None,
        'source_citations': 'Blinkit Financial Disclosures; Swiggy Condensed Financial Statements',
        'known_limitations': 'Minor variation in statutory local tax exclusions.',
        'explanation': 'Both companies disclose Net Order Value (NOV) representing customer transacted value net of promotional vouchers.',
        'validation_status': 'VERIFIED'
    },
    {
        'rule_id': 'RULE-COMP-003',
        'segment': 'QuickCommerce',
        'metric_name': 'adj_revenue_cr_pre_q2fy26',
        'company_a_metric_id': 'eternal_qcomm_adj_rev',
        'company_b_metric_id': 'swiggy_qcomm_adj_rev',
        'comparability_level': 'LEVEL_2',
        'units': 'INR Crores',
        'native_def_a': 'Adjusted Revenue under 3P agency model (commissions + delivery + ads)',
        'native_def_b': 'Adjusted Revenue under 3P marketplace model (commissions + fees + ads)',
        'numerators_a': 'Commissions + Handling fees + Advertising',
        'denominators_a': 'None (Currency Cr)',
        'numerators_b': 'Marketplace commission + Platform fees + Advertising',
        'denominators_b': 'None (Currency Cr)',
        'reporting_basis_a': '3P Agency Commission Model',
        'reporting_basis_b': '3P Marketplace Commission Model',
        'adjustment_formula': 'Direct comparison valid for quarters before Q2 FY26',
        'adjustment_inputs': 'Historical quarters Q1FY24 through Q1FY26',
        'source_citations': 'Eternal FY24-FY26 Shareholder Letters; Swiggy IPO Prospectus',
        'known_limitations': 'Slight differences in customer delivery fee presentation (net vs gross).',
        'explanation': 'Prior to Q2 FY26, Blinkit and Instamart both operated predominantly as 3P marketplace intermediaries.',
        'validation_status': 'VERIFIED'
    },
    {
        'rule_id': 'RULE-COMP-004',
        'segment': 'QuickCommerce',
        'metric_name': 'adj_revenue_cr_post_q1fy26',
        'company_a_metric_id': 'eternal_qcomm_adj_rev',
        'company_b_metric_id': 'swiggy_qcomm_adj_rev',
        'comparability_level': 'LEVEL_4',
        'units': 'INR Crores',
        'native_def_a': 'Adjusted Revenue under 1P inventory ownership model (gross merchandise value recorded as revenue)',
        'native_def_b': 'Adjusted Revenue under 3P marketplace model (net commission and fee revenue)',
        'numerators_a': 'Gross product selling price + fees (Principal accounting)',
        'denominators_a': 'None (Currency Cr)',
        'numerators_b': 'Net commission + delivery fees (Agent accounting)',
        'denominators_b': 'None (Currency Cr)',
        'reporting_basis_a': '1P Principal Inventory Model (Ind AS 115)',
        'reporting_basis_b': '3P Agent Marketplace Model (Ind AS 115)',
        'adjustment_formula': 'BLOCKED: Cannot mathematically convert 1P revenue to 3P without audited product-level COGS',
        'adjustment_inputs': 'Requires undisclosed vendor wholesale purchase invoices',
        'source_citations': 'Eternal Q2 FY26 Shareholder Letter p.12; Swiggy Q2 FY27 Shareholder Letter p.13',
        'known_limitations': 'Direct subtraction generates a spurious ~₹2,000+ Cr revenue gap reflecting accounting presentation, not commercial dominance.',
        'explanation': 'STRUCTURAL BREAK: Blinkit transitioned to 1P inventory ownership in Q2 FY26. Direct comparison is economically and mathematically invalid.',
        'validation_status': 'VERIFIED_BLOCKED'
    },
    {
        'rule_id': 'RULE-COMP-005',
        'segment': 'Food',
        'metric_name': 'gov_cr',
        'company_a_metric_id': 'eternal_food_gov',
        'company_b_metric_id': 'swiggy_food_gov',
        'comparability_level': 'LEVEL_1',
        'units': 'INR Crores',
        'native_def_a': 'Gross Order Value: Total order value including taxes, customer delivery charges, and packaging',
        'native_def_b': 'Gross Order Value: Total order value placed on platform including taxes and customer delivery fees',
        'numerators_a': 'Total checkout value',
        'denominators_a': 'None (Currency Cr)',
        'numerators_b': 'Total checkout value',
        'denominators_b': 'None (Currency Cr)',
        'reporting_basis_a': 'Gross platform order flow',
        'reporting_basis_b': 'Gross platform order flow',
        'adjustment_formula': None,
        'adjustment_inputs': None,
        'source_citations': 'Zomato Shareholder Letters; Swiggy Shareholder Letters',
        'known_limitations': 'Minor variations in restaurant packaging fee accounting.',
        'explanation': 'Both companies define Food Delivery GOV as total gross merchandise checkout value prior to vouchers.',
        'validation_status': 'VERIFIED'
    },
    {
        'rule_id': 'RULE-COMP-006',
        'segment': 'Food',
        'metric_name': 'cross_gov_nov_subtraction',
        'company_a_metric_id': 'swiggy_food_gov',
        'company_b_metric_id': 'eternal_food_nov',
        'comparability_level': 'LEVEL_4',
        'units': 'INR Crores',
        'native_def_a': 'Gross Order Value (Swiggy)',
        'native_def_b': 'Net Order Value (Eternal)',
        'numerators_a': 'Gross billings with taxes and vouchers',
        'denominators_a': 'None',
        'numerators_b': 'Net billings post customer vouchers',
        'denominators_b': 'None',
        'reporting_basis_a': 'Gross platform flow',
        'reporting_basis_b': 'Net transacted flow',
        'adjustment_formula': 'BLOCKED: Cross-subtraction mixing gross and net boundaries violates accounting identities',
        'adjustment_inputs': None,
        'source_citations': 'FoodIQ Financial Integrity Charter',
        'known_limitations': 'Subtracting NOV from GOV yields voucher and tax amounts, not a competitive market share spread.',
        'explanation': 'Comparing GOV directly against NOV is fundamentally invalid.',
        'validation_status': 'VERIFIED_BLOCKED'
    },
    {
        'rule_id': 'RULE-COMP-007',
        'segment': 'Food',
        'metric_name': 'adj_ebitda_margin_pct',
        'company_a_metric_id': 'eternal_food_adj_ebitda_margin',
        'company_b_metric_id': 'swiggy_food_adj_ebitda_margin',
        'comparability_level': 'LEVEL_3',
        'units': 'Percentage (%)',
        'native_def_a': 'Adjusted EBITDA as % of GOV (excluding ESOP and corporate unallocated overhead)',
        'native_def_b': 'Adjusted EBITDA as % of GOV (excluding ESOP and platform innovation allocations)',
        'numerators_a': 'Segment Adjusted EBITDA (₹ Cr)',
        'denominators_a': 'Food GOV (₹ Cr)',
        'numerators_b': 'Segment Adjusted EBITDA (₹ Cr)',
        'denominators_b': 'Food GOV (₹ Cr)',
        'reporting_basis_a': 'Company-specific overhead apportionment',
        'reporting_basis_b': 'Company-specific overhead apportionment',
        'adjustment_formula': 'Directional trend comparison; absolute margin spreads reflect corporate overhead allocation policies',
        'adjustment_inputs': 'Quarterly segment EBITDA reports',
        'source_citations': 'Zomato Segment Reporting (Note 4); Swiggy Segment Reporting Note 33',
        'known_limitations': 'Zomato leaves certain corporate shared service costs unallocated; Swiggy allocates shared tech/corporate costs differently.',
        'explanation': 'Both report on GOV, but internal overhead allocation conventions vary. Directionally robust; exact bps spreads are indicative.',
        'validation_status': 'VERIFIED'
    },
    {
        'rule_id': 'RULE-COMP-008',
        'segment': 'Food',
        'metric_name': 'mtu_mn',
        'company_a_metric_id': 'eternal_food_mtu',
        'company_b_metric_id': 'swiggy_food_mtu',
        'comparability_level': 'LEVEL_2',
        'units': 'Millions (mn)',
        'native_def_a': 'Monthly Transacting Customers: Average unique transacting customers per month during the quarter',
        'native_def_b': 'Monthly Transacting Users: Average unique transacting users per month during the quarter',
        'numerators_a': 'Unique transacting customer accounts',
        'denominators_a': 'None (Count mn)',
        'numerators_b': 'Unique transacting user accounts',
        'denominators_b': 'None (Count mn)',
        'reporting_basis_a': 'Quarterly average monthly count',
        'reporting_basis_b': 'Quarterly average monthly count',
        'adjustment_formula': 'Direct comparison valid within 5% tolerance for multi-app / web user deduplication',
        'adjustment_inputs': 'Quarterly reported MTU/MTC',
        'source_citations': 'Zomato Shareholder Letter Glossaries; Swiggy Prospectus Definitions',
        'known_limitations': 'Slight variations in guest checkout and phone-number deduplication logic.',
        'explanation': 'Comparable with minor adjustment notes. Both represent 3-month average unique transacting users.',
        'validation_status': 'VERIFIED'
    },
    {
        'rule_id': 'RULE-COMP-009',
        'segment': 'OutOfHome',
        'metric_name': 'adj_revenue_cr',
        'company_a_metric_id': 'eternal_ooh_adj_rev',
        'company_b_metric_id': 'swiggy_ooh_adj_rev',
        'comparability_level': 'LEVEL_2',
        'units': 'INR Crores',
        'native_def_a': 'Going-Out / District Revenue (dining vouchers, event ticketing, live entertainment)',
        'native_def_b': 'Out-of-Home / Dineout Revenue (restaurant table reservations, dining vouchers, event ticketing)',
        'numerators_a': 'Ticketing fees + dining commissions',
        'denominators_a': 'None (Currency Cr)',
        'numerators_b': 'Dineout commission + ticketing fees',
        'denominators_b': 'None (Currency Cr)',
        'reporting_basis_a': 'Scope expanded in Q2 FY25 via Paytm ticketing acquisition',
        'reporting_basis_b': 'Organic Dineout marketplace operations',
        'adjustment_formula': 'Pre-Q2FY25 directly comparable. Post-Q2FY25 requires isolating inorganic ticketing contribution.',
        'adjustment_inputs': 'Eternal disclosed like-for-like growth (53% organic YoY in Q2FY25 vs 171% headline)',
        'source_citations': 'Eternal Q2 FY25 Shareholder Letter; Swiggy Q1 & Q2 FY27 Shareholder Letters',
        'known_limitations': 'District incorporates Paytm ticketing assets from August 27, 2024 onwards.',
        'explanation': 'Comparable with adjustment for the District acquisition in Q2 FY25.',
        'validation_status': 'VERIFIED'
    },
    {
        'rule_id': 'RULE-COMP-010',
        'segment': 'SupplyChain',
        'metric_name': 'adj_revenue_cr',
        'company_a_metric_id': 'eternal_hyperpure_rev',
        'company_b_metric_id': 'swiggy_supply_chain_rev',
        'comparability_level': 'LEVEL_2',
        'units': 'INR Crores',
        'native_def_a': 'Hyperpure B2B revenue (farm-to-fork ingredients, dark store replenishment, merchant packaging)',
        'native_def_b': 'Supply Chain B2B revenue (merchant procurement, logistics services, Lynks)',
        'numerators_a': 'Wholesale product sales to restaurants & internal transfers',
        'denominators_a': 'None (Currency Cr)',
        'numerators_b': 'Wholesale food supplies & third-party logistics',
        'denominators_b': 'None (Currency Cr)',
        'reporting_basis_a': 'Intercompany eliminations changed in Q2 FY26 due to Blinkit 1P transition',
        'reporting_basis_b': 'Deconsolidated Lynks in Q2 FY27',
        'adjustment_formula': 'Adjust for intercompany elimination and Lynks deconsolidation scope changes',
        'adjustment_inputs': 'Disclosed Lynks quarterly revenue run-rate (~₹200 Cr) and Hyperpure intercompany elimination notes',
        'source_citations': 'Eternal Q2 FY26 Shareholder Letter p.14; Swiggy Q2 FY27 Shareholder Letter p.15',
        'known_limitations': 'In Q2 FY26, Hyperpure external revenue fell 55% because sales to Blinkit became internal eliminations.',
        'explanation': 'Comparable with structural break adjustments for consolidation scope changes.',
        'validation_status': 'VERIFIED'
    }
]


# -----------------------------------------------------------------------------
# Phase 11 comparability audit (2026-12-01). Each rule was re-checked for metric identity, denominator,
# segment, unit, reporting period and definition evidence. Corrections are applied here so the original
# rule text above stays visible; the full audit is in docs/PHASE11_INTEGRITY_AUDIT_2026-12-01.md.
# -----------------------------------------------------------------------------
_PHASE11_RULE_CORRECTIONS = {
    'RULE-COMP-002': {
        'comparability_level': 'LEVEL_2',
        'explanation': 'Both companies report quick-commerce NOV, but netting conventions are company-defined; compare only with the stated definitions alongside. Same unit (INR crore), same period.',
        'source_citations': 'ETERNAL-Q2FY27-P13 (Blinkit NOV); SWIGGY-Q2FY27-P07 (Instamart NOV)',
    },
    'RULE-COMP-003': {
        'comparability_level': 'LEVEL_3',
        'adjustment_formula': 'No reconciling adjustment is disclosed; trends only.',
        'explanation': 'Before Q2FY26 both are marketplace revenue, but Adjusted Revenue definitions differ in the delivery-charge component (ETERNAL-Q2FY27-P03 vs SWIGGY-Q2FY27-P25). Directional only.',
        'source_citations': 'ETERNAL-Q2FY27-P03; SWIGGY-Q2FY27-P25',
    },
    'RULE-COMP-005': {
        'comparability_level': 'LEVEL_2',
        'explanation': 'Both report food GOV in INR crore, but Eternal discloses food GOV only up to Q1FY26 (ETERNAL-Q1FY26-P12); compare only overlapping quarters with definitions shown.',
        'source_citations': 'ETERNAL-Q1FY26-P12; SWIGGY Q1FY26-Q2FY27 shareholder letters',
    },
    'RULE-COMP-007': {
        'comparability_level': 'LEVEL_4',
        'native_def_a': 'Adjusted EBITDA / NOV (derived by FoodIQ; Eternal reports margin as % of NOV from FY26)',
        'denominators_a': 'Food NOV (INR crore)',
        'adjustment_formula': 'BLOCKED: denominators differ (Eternal NOV vs Swiggy GOV). Within-company trends only.',
        'explanation': 'The available series use different denominators, and the original rule wrongly stated that both are on GOV. A cross-company margin spread is not computed.',
        'source_citations': 'ETERNAL-Q2FY27-P07 (margin as % of NOV); SWIGGY food margin as % of GOV',
    },
    'RULE-COMP-008': {
        'comparability_level': 'LEVEL_3',
        'validation_status': 'NO_ETERNAL_DATA_IN_DATABASE',
        'explanation': 'Eternal food MTU is not in the database, so this rule cannot be applied. Definitions also differ (transacting customers vs users).',
    },
    'RULE-COMP-009': {
        'comparability_level': 'LEVEL_3',
        'adjustment_formula': 'No disclosed split isolates the acquired ticketing business; trends only.',
        'explanation': 'Going-out includes the acquired ticketing business from 27-Aug-2024 (ETERNAL-Q3FY25-P10 note 1) and Eternal gives no Going-out-only like-for-like figure.',
        'source_citations': 'ETERNAL-Q3FY25-P10 (note 1)',
    },
    'RULE-COMP-010': {
        'comparability_level': 'LEVEL_4',
        'adjustment_formula': 'BLOCKED: Eternal Hyperpure Adjusted Revenue vs Swiggy Supply Chain reported revenue are different revenue measures; Lynks divestment changes Swiggy scope.',
        'explanation': 'Different revenue measures (adjusted vs reported) and a scope change; no disclosed reconciliation.',
    },
}
for _r in MASTER_COMPARABILITY_REGISTRY:
    _fix = _PHASE11_RULE_CORRECTIONS.get(_r['rule_id'])
    if _fix:
        _r['phase11_original_level'] = _r['comparability_level']
        _r.update(_fix)
        _r['validation_status'] = _fix.get('validation_status', 'REVIEWED_2026_12_01')

MASTER_COMPARABILITY_REGISTRY.extend([
    {
        'rule_id': 'RULE-COMP-011', 'segment': 'Food', 'metric_name': 'take_rate_pct',
        'company_a_metric_id': 'derived: eternal_food_adj_rev / eternal_food_nov', 'company_b_metric_id': 'derived: swiggy_adjusted_revenue_cr / swiggy_gov_cr',
        'comparability_level': 'LEVEL_4', 'units': 'Percentage (%)',
        'native_def_a': 'Adjusted Revenue / NOV', 'native_def_b': 'Adjusted Revenue / GOV',
        'numerators_a': 'Food Adjusted Revenue', 'denominators_a': 'Food NOV', 'numerators_b': 'Food Adjusted Revenue', 'denominators_b': 'Food GOV',
        'reporting_basis_a': 'Derived', 'reporting_basis_b': 'Derived',
        'adjustment_formula': 'BLOCKED: different denominators (NOV vs GOV); no common denominator disclosed after Q1FY26.',
        'adjustment_inputs': None, 'source_citations': 'metrics.take_rate_basis', 'known_limitations': 'Both are percentages but of different bases.',
        'explanation': 'Percent units alone do not make two ratios comparable.', 'validation_status': 'ADDED_2026_12_01',
    },
    {
        'rule_id': 'RULE-COMP-012', 'segment': 'ALL', 'metric_name': 'adj_ebitda_cr',
        'company_a_metric_id': 'eternal_*_adj_ebitda', 'company_b_metric_id': 'swiggy_adjusted_ebitda_cr',
        'comparability_level': 'LEVEL_3', 'units': 'INR crore',
        'native_def_a': 'Segment Adjusted EBITDA (Eternal definition)', 'native_def_b': 'Segment Adjusted EBITDA (Swiggy definition)',
        'numerators_a': 'Adjusted EBITDA', 'denominators_a': None, 'numerators_b': 'Adjusted EBITDA', 'denominators_b': None,
        'reporting_basis_a': 'Company-specific allocation', 'reporting_basis_b': 'Company-specific allocation',
        'adjustment_formula': 'None disclosed; trends and signs only.', 'adjustment_inputs': None,
        'source_citations': 'Annexure A tables (Eternal); segment tables (Swiggy)',
        'known_limitations': 'Corporate cost allocation and ESOP treatment differ.',
        'explanation': 'Same unit and period, but segment cost allocation differs; directional only.', 'validation_status': 'ADDED_2026_12_01',
    },
    {
        'rule_id': 'RULE-COMP-013', 'segment': 'Food', 'metric_name': 'adj_revenue_cr',
        'company_a_metric_id': 'eternal_food_adj_rev', 'company_b_metric_id': 'swiggy_adjusted_revenue_cr',
        'comparability_level': 'LEVEL_3', 'units': 'INR crore',
        'native_def_a': 'Revenue from operations + customer delivery charges in food delivery, net of discounts (ETERNAL-Q2FY27-P03)',
        'native_def_b': 'Revenue from operations + user delivery charges passed on to delivery partners, net of discounts (SWIGGY-Q2FY27-P25)',
        'numerators_a': 'Adjusted Revenue', 'denominators_a': None, 'numerators_b': 'Adjusted Revenue', 'denominators_b': None,
        'reporting_basis_a': 'Non-GAAP, company-defined', 'reporting_basis_b': 'Non-GAAP, company-defined',
        'adjustment_formula': 'None disclosed; trends only.', 'adjustment_inputs': None,
        'source_citations': 'ETERNAL-Q2FY27-P03; SWIGGY-Q2FY27-P25',
        'known_limitations': 'Delivery-charge component is scoped differently.',
        'explanation': 'Definitions are similar in construction but not identical; matches DB rule RULE-FOOD-ADJ-REV (DIRECTIONAL).',
        'validation_status': 'ADDED_2026_12_01',
    },
])

_LEVEL_TO_VERDICT = {'LEVEL_1': 'COMPARABLE', 'LEVEL_2': 'COMPARABLE_AFTER_ADJUSTMENT', 'LEVEL_3': 'DIRECTIONAL_ONLY', 'LEVEL_4': 'BLOCKED'}


def _norm_basis(b: Optional[str]) -> Optional[str]:
    if not b:
        return None
    b = str(b).upper()
    for key in ('B2C_GOV', 'ADJUSTED_REVENUE', 'GOV', 'NOV', 'REVENUE'):
        if b == key or b.endswith('_' + key):
            return key
    return b


def classify_metric_pair(segment: str, metric: str, fiscal_year: Optional[str] = None, quarter_num: Optional[int] = None,
                         basis_a: Optional[str] = None, basis_b: Optional[str] = None) -> Dict[str, Any]:
    """Single comparability decision used by gaps, attribution and reports.
    A ratio pair whose recorded denominators differ is always BLOCKED; a pair without a reviewed rule is
    NOT_ASSESSED and treated as BLOCKED (never comparable by default)."""
    if basis_a and basis_b and _norm_basis(basis_a) != _norm_basis(basis_b):
        return {'rule_id': 'RULE-DENOMINATOR-MISMATCH', 'segment': segment, 'metric_name': metric, 'comparability_level': 'LEVEL_4',
                'verdict': 'BLOCKED', 'is_blocked': True,
                'explanation': f'Denominators differ ({basis_a} vs {basis_b}); ratio comparison blocked.', 'validation_status': 'AUTOMATIC'}
    rule = get_comparability_rule(segment, metric, fiscal_year, quarter_num)
    rule['verdict'] = _LEVEL_TO_VERDICT.get(rule['comparability_level'], 'BLOCKED')
    rule['is_blocked'] = rule['comparability_level'] == 'LEVEL_4'
    return rule


def get_comparability_rule(segment: str, metric: str, fiscal_year: Optional[str] = None, quarter_num: Optional[int] = None) -> Dict[str, Any]:
    """
    Evaluates comparability level for any segment and metric pair, incorporating temporal structural breaks.
    """
    fy_int = int(fiscal_year.replace('FY', '')) if fiscal_year else None
    
    # 1. Quick Commerce Revenue Structural Break
    if segment == 'QuickCommerce' and metric in ['adj_revenue_cr', 'revenue_cr']:
        if fy_int and ((fy_int == 26 and quarter_num and quarter_num >= 2) or fy_int > 26):
            rule = next(r for r in MASTER_COMPARABILITY_REGISTRY if r['rule_id'] == 'RULE-COMP-004')
            return dict(rule)
        else:
            rule = next(r for r in MASTER_COMPARABILITY_REGISTRY if r['rule_id'] == 'RULE-COMP-003')
            return dict(rule)
            
    # 2. Cross GOV vs NOV
    if metric in ['cross_gov_nov', 'gov_vs_nov']:
        rule = next(r for r in MASTER_COMPARABILITY_REGISTRY if r['rule_id'] == 'RULE-COMP-006')
        return dict(rule)
        
    # Match by segment and metric (segment 'ALL' rules apply to every segment)
    for r in MASTER_COMPARABILITY_REGISTRY:
        if r['segment'] == segment and r['metric_name'] == metric:
            return dict(r)
    for r in MASTER_COMPARABILITY_REGISTRY:
        if r['segment'] == 'ALL' and r['metric_name'] == metric:
            return dict(r)

    # No reviewed rule: never comparable by default (2026-12-01; previously defaulted to LEVEL_2 'VERIFIED')
    return {
        'rule_id': 'RULE-COMP-NOT-ASSESSED',
        'segment': segment,
        'metric_name': metric,
        'company_a_metric_id': None,
        'company_b_metric_id': None,
        'comparability_level': 'LEVEL_4',
        'units': None,
        'adjustment_formula': 'BLOCKED until a rule is reviewed with definition evidence.',
        'source_citations': None,
        'known_limitations': 'No comparability rule has been reviewed for this metric pair.',
        'explanation': 'Not assessed; treated as blocked.',
        'validation_status': 'NOT_ASSESSED'
    }


def get_all_comparability_rules() -> List[Dict[str, Any]]:
    """Returns the master list of all 4-tier comparability rules."""
    return [dict(r) for r in MASTER_COMPARABILITY_REGISTRY]
