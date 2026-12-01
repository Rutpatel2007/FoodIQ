"""
FoodIQ Financial Governance & Comparability Engine

Enforces financial integrity rules:
1. GOV and NOV are distinct economic quantities and not interchangeable.
2. Swiggy Food Delivery NOV does not exist and must never be fabricated.
3. Margins must always carry and display their denominator (% GOV, % NOV, % Revenue).
4. Blinkit Q2 FY26 1P transition is an accounting structural break; direct revenue comparison across Q1FY26-Q2FY26 is prohibited without LFL adjustments.
5. District ticketing acquisition (Q2FY25) and Swiggy Lynks divestment (Q2FY27) must be flagged on affected series.
6. Restatements and conflicts must preserve both historical versions with lineage.
"""
from typing import Dict, List, Optional, Tuple, Any
from sqlalchemy.orm import Session
from backend.app.models.governance import ComparabilityRule

class ComparabilityGovernanceEngine:
    """
    Evaluates whether two financial metrics from Eternal and Swiggy can be validly compared.
    """

    CORE_RULES = [
        {
            "rule_id": "RULE-FOOD-GOV-NOV",
            "metric_a_id": "swiggy_gov_cr",
            "metric_b_id": "eternal_food_nov",
            "comparability_tier": "INCOMPARABLE",
            "adjustment_formula": None,
            "prohibited_operations": "Direct absolute difference, cross-subtraction, or single-axis overlay prohibited.",
            "methodology_caveats": "Swiggy reports Gross Order Value (GOV) gross of discounts/taxes. Eternal reports Net Order Value (NOV) net of customer discounts. They represent different economic boundaries."
        },
        {
            "rule_id": "RULE-FOOD-ADJ-REV",
            "metric_a_id": "swiggy_adjusted_revenue_cr",
            "metric_b_id": "eternal_food_adj_rev",
            "comparability_tier": "DIRECTIONAL",
            "adjustment_formula": None,
            "prohibited_operations": "Ranking on absolute level without stating the definitions; computing a precise gap.",
            "methodology_caveats": "[Reviewed 2026-12-01; was DIRECT] Both are revenue from operations plus delivery charges net of discounts, but the delivery-charge component is scoped differently (Eternal: customer delivery charges in food delivery, ETERNAL-Q2FY27-P03; Swiggy: user delivery charges passed on to delivery partners, SWIGGY-Q2FY27-P25). No reconciliation is disclosed, so trends only."
        },
        {
            "rule_id": "RULE-QCOMM-NOV",
            "metric_a_id": "swiggy_nov_cr",
            "metric_b_id": "eternal_qcomm_nov",
            "comparability_tier": "DIRECTIONAL",
            "adjustment_formula": None,
            "prohibited_operations": "Treating the gap as exact; using Swiggy quarters before Q1FY27 (not disclosed in INR; seed approximations are excluded).",
            "methodology_caveats": "[Reviewed 2026-12-01; was ADJUSTED with no real adjustment] Both net discounts from GOV: Swiggy 'GOV less all discounts (platform or partner funded)' (SWIGGY-Q2FY26-P21), Eternal 'NOV = GOV less discounts' (ETERNAL-Q2FY26-P10, management Q&A). Neither itemises discount components and the GOV definitions differ in detail, so the comparison is directional. Swiggy INR NOV is printed only for Q1FY27 and Q2FY27."
        },
        {
            "rule_id": "RULE-QCOMM-REVENUE-1P-BREAK",
            "metric_a_id": "swiggy_adjusted_revenue_cr",
            "metric_b_id": "eternal_qcomm_adj_rev",
            "comparability_tier": "INCOMPARABLE",
            "adjustment_formula": "Must use Like-for-Like (LFL) Adjusted Revenue growth excluding 1P merchandise COGS.",
            "prohibited_operations": "Cross-company revenue growth comparison post-Q1FY26 on reported numbers is strictly prohibited.",
            "methodology_caveats": "In Q2FY26, Blinkit shifted to 1P inventory ownership, recognizing gross merchandise value in revenue (+312% QoQ), while Swiggy operates predominantly as a marketplace intermediary."
        },
        {
            "rule_id": "RULE-PROFITABILITY-MARGINS",
            "metric_a_id": "swiggy_contribution_margin_pct",
            "metric_b_id": "eternal_food_adj_ebitda",
            "comparability_tier": "INCOMPARABLE",
            "adjustment_formula": None,
            "prohibited_operations": "Any subtraction, ratio or ranking between these two metrics.",
            "methodology_caveats": "[Reviewed 2026-12-01; was ADJUSTED] Invalid pairing: Swiggy contribution margin is a percentage of GOV, Eternal food Adjusted EBITDA is an absolute amount in INR crore. Different metric (contribution vs EBITDA), different unit (% vs INR crore) and no common denominator. Blocked."
        },
        {
            "rule_id": "RULE-DARK-STORE-PRODUCTIVITY",
            "metric_a_id": "swiggy_orders_per_dark_store_per_day",
            "metric_b_id": "eternal_qcomm_darkstores",
            "comparability_tier": "INCOMPARABLE",
            "adjustment_formula": None,
            "prohibited_operations": "Comparing orders per store per day with a store count.",
            "methodology_caveats": "[Reviewed 2026-12-01; was ADJUSTED] Invalid pairing: a productivity rate (orders per store per day) against a store count. Blinkit orders are undisclosed, so no Blinkit productivity figure exists. See RULE-QCOMM-DARKSTORE-COUNT for the valid count comparison."
        },
        {
            "rule_id": "RULE-QCOMM-DARKSTORE-COUNT",
            "metric_a_id": "swiggy_active_dark_stores_exit",
            "metric_b_id": "eternal_qcomm_darkstores",
            "comparability_tier": "DIRECT",
            "adjustment_formula": None,
            "prohibited_operations": "Inferring productivity or scale-adjusted performance from counts alone (store sizes differ).",
            "methodology_caveats": "[Added 2026-12-01] Both are period-end dark-store counts (count unit, same quarter end), stated in the shareholder letters (e.g. SWIGGY-Q2FY27-P07, ETERNAL-Q2FY27-P07). Directly comparable as counts."
        }
    ]

    @classmethod
    def seed_rules(cls, db: Session):
        """Seeds canonical governance rules into the database."""
        for r_dict in cls.CORE_RULES:
            existing = db.query(ComparabilityRule).filter_by(rule_id=r_dict["rule_id"]).first()
            if not existing:
                rule = ComparabilityRule(
                    rule_id=r_dict["rule_id"],
                    metric_a_id=r_dict["metric_a_id"],
                    metric_b_id=r_dict["metric_b_id"],
                    comparability_tier=r_dict["comparability_tier"],
                    adjustment_formula=r_dict.get("adjustment_formula"),
                    prohibited_operations=r_dict.get("prohibited_operations"),
                    methodology_caveats=r_dict["methodology_caveats"]
                )
                db.add(rule)
        db.commit()

    @classmethod
    def evaluate_comparison(
        cls,
        metric_a: str,
        metric_b: str,
        quarter: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        Validates if metric_a and metric_b can be compared, returning tier, restrictions, and warnings.
        """
        a, b = metric_a.lower(), metric_b.lower()
        # Food GOV vs Food NOV
        if ("gov" in a and "nov" in b) or ("nov" in a and "gov" in b):
            return {
                "can_compare_directly": False,
                "tier": "INCOMPARABLE",
                "verdict": "BLOCKED",
                "warning": "GOV and NOV are distinct financial metrics. GOV is gross order value before customer discounts; NOV is net order value. Direct numerical comparison or difference calculation is prohibited.",
                "reconciliation_required": True
            }

        # Quick commerce revenue post Q1FY26
        if ("qcomm" in a or "qcomm" in b or "quick" in a) and "rev" in a and "rev" in b:
            if quarter in ("Q2FY26", "Q3FY26", "Q4FY26", "Q1FY27", "Q2FY27"):
                return {
                    "can_compare_directly": False,
                    "tier": "INCOMPARABLE",
                    "verdict": "BLOCKED",
                    "warning": "Blinkit 1P inventory ownership transition in Q2FY26 created an accounting structural break. Reported revenues cannot be directly compared. Must use Like-for-Like (LFL) growth.",
                    "structural_break_event": "CE-ETERNAL-BLINKIT-1P-Q2FY26"
                }

        # Reviewed rule for this exact pair (either order)
        verdicts = {"DIRECT": "COMPARABLE", "ADJUSTED": "COMPARABLE_AFTER_ADJUSTMENT", "DIRECTIONAL": "DIRECTIONAL_ONLY", "INCOMPARABLE": "BLOCKED"}
        for r in cls.CORE_RULES:
            if {r["metric_a_id"].lower(), r["metric_b_id"].lower()} == {a, b}:
                return {
                    "can_compare_directly": r["comparability_tier"] == "DIRECT",
                    "tier": r["comparability_tier"],
                    "verdict": verdicts[r["comparability_tier"]],
                    "rule_id": r["rule_id"],
                    "warning": r["prohibited_operations"],
                    "explanation": r["methodology_caveats"],
                    "permitted_adjustment": r["adjustment_formula"],
                    "reconciliation_required": r["comparability_tier"] == "ADJUSTED"
                }

        # Unit check against the metric registry; otherwise not assessed (never comparable by default)
        units = cls._units(a, b)
        if units and units[0] and units[1] and units[0] != units[1]:
            return {
                "can_compare_directly": False, "tier": "INCOMPARABLE", "verdict": "BLOCKED",
                "warning": f"Different units ({units[0]} vs {units[1]}).", "reconciliation_required": False
            }
        return {
            "can_compare_directly": False,
            "tier": "NOT_ASSESSED",
            "verdict": "BLOCKED",
            "warning": "No reviewed comparability rule exists for this pair; it is treated as not comparable until reviewed with definition evidence.",
            "reconciliation_required": True
        }

    @staticmethod
    def _units(a: str, b: str):
        try:
            import sqlite3
            from backend.app.analytics.repository import _get_sqlite_path
            with sqlite3.connect(_get_sqlite_path()) as conn:
                ua = conn.execute("SELECT unit FROM metric_definitions WHERE lower(metric_id)=?", (a,)).fetchone()
                ub = conn.execute("SELECT unit FROM metric_definitions WHERE lower(metric_id)=?", (b,)).fetchone()
            return (ua[0] if ua else None, ub[0] if ub else None)
        except Exception:
            return None
