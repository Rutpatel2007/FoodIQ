"""Phase 11: apply the comparability-rule audit to the comparability_rules table

Revision ID: p11c_comparability_rules
Revises: p11b_drop_saved_scenarios
Create Date: 2026-12-01

Updates three reviewed rules to the tiers in backend/app/services/governance_service.py (CORE_RULES) and adds
RULE-QCOMM-DARKSTORE-COUNT. The previous rows are stored below so downgrade() restores them exactly.
"""
from alembic import op
import sqlalchemy as sa

revision = "p11c_comparability_rules"
down_revision = "p11b_drop_saved_scenarios"
branch_labels = None
depends_on = None

COLS = ["rule_id", "metric_a_id", "metric_b_id", "comparability_tier", "adjustment_formula", "prohibited_operations", "methodology_caveats"]
CHANGED = ["RULE-FOOD-ADJ-REV", "RULE-PROFITABILITY-MARGINS", "RULE-DARK-STORE-PRODUCTIVITY"]
ADDED = ["RULE-QCOMM-DARKSTORE-COUNT"]

ORIGINAL_ROWS = {
    "RULE-FOOD-ADJ-REV": ("RULE-FOOD-ADJ-REV", "swiggy_adjusted_revenue_cr", "eternal_food_adj_rev", "DIRECT",
                          "swiggy_adj_rev vs eternal_adj_rev", None,
                          "Both companies define Food Adjusted Revenue as statutory revenue from operations plus net customer delivery charges."),
    "RULE-PROFITABILITY-MARGINS": ("RULE-PROFITABILITY-MARGINS", "swiggy_contribution_margin_pct", "eternal_food_adj_ebitda", "ADJUSTED",
                                   "Align denominators to % GOV or compare absolute INR per order.",
                                   "Comparing margins with different denominators (% GOV vs % NOV) without explicit conversion.",
                                   "Swiggy margins are reported as % of GOV. Eternal reports absolute INR Cr or % of NOV. Converting without identical order volume or AOV introduces distortion."),
    "RULE-DARK-STORE-PRODUCTIVITY": ("RULE-DARK-STORE-PRODUCTIVITY", "swiggy_orders_per_dark_store_per_day", "eternal_qcomm_darkstores", "ADJUSTED",
                                     "Throughput = Total Orders / (Average Active Dark Stores * Days)",
                                     "Dividing quarterly orders by period-end closing darkstore count.",
                                     "Swiggy reports throughput based on active store-days; period-end store count distorts rapid expansion quarters."),
}


def _new_rules():
    from backend.app.services.governance_service import ComparabilityGovernanceEngine
    return {r["rule_id"]: r for r in ComparabilityGovernanceEngine.CORE_RULES}


def upgrade() -> None:
    conn = op.get_bind()
    new = _new_rules()
    for rid in CHANGED:
        r = new[rid]
        conn.execute(sa.text("UPDATE comparability_rules SET comparability_tier=:t, adjustment_formula=:a, prohibited_operations=:p, "
                             "methodology_caveats=:m WHERE rule_id=:r"),
                     {"t": r["comparability_tier"], "a": r["adjustment_formula"], "p": r["prohibited_operations"], "m": r["methodology_caveats"], "r": rid})
    for rid in ADDED:
        if conn.execute(sa.text("SELECT COUNT(*) FROM comparability_rules WHERE rule_id=:r"), {"r": rid}).scalar():
            continue
        r = new[rid]
        conn.execute(sa.text(f"INSERT INTO comparability_rules ({', '.join(COLS)}) VALUES ({', '.join(':' + c for c in COLS)})"),
                     {c: r.get(c) for c in COLS})


def downgrade() -> None:
    conn = op.get_bind()
    for rid, row in ORIGINAL_ROWS.items():
        conn.execute(sa.text("UPDATE comparability_rules SET comparability_tier=:t, adjustment_formula=:a, prohibited_operations=:p, "
                             "methodology_caveats=:m WHERE rule_id=:r"),
                     {"t": row[3], "a": row[4], "p": row[5], "m": row[6], "r": rid})
    for rid in ADDED:
        conn.execute(sa.text("DELETE FROM comparability_rules WHERE rule_id=:r"), {"r": rid})
