"""
Regression tests for the 2026-12-01 retirement of forecasting / scenario functionality and for the
data-integrity rules that came with it (see docs/FORECAST_RETIREMENT_2026-12-01.md).

Defects these tests guard against (all observed in the retired code or the old dashboard):
* missing Eternal quick-commerce AOV / CM replaced by ₹400 / 0% / Swiggy's ₹708 / -1.0%;
* a "Blinkit CM 4.3%" that was really Eternal food-delivery Adj. EBITDA as % of GOV;
* "100% probability of profitability", ₹813 / ₹826 break-even AOV, hard-coded FY28 CM interval;
* REL-001 (p = 0.097) shown on the dashboard as "p < 0.01".
"""
import importlib.util
import json
import re
import sqlite3
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from scipy import stats

from backend.app.main import app
from backend.app.analytics.repository import build_and_materialize_analytical_tables, get_analytical_df, _get_sqlite_path
from backend.app.analytics.overview_service import get_overview_dashboard_data
from backend.app.analytics.statistical_research import get_all_relationship_studies_with_fdr
from backend.app.analytics.leading_indicator import test_aov_leading_indicator as run_lead_lag
from backend.app.analytics.report_engine import REPORT_TYPES, generate_institutional_report

ROOT = Path(__file__).resolve().parents[2]
client = TestClient(app)

RETIRED_PATHS = [
    ("post", "/api/v1/scenarios/run"),
    ("get", "/api/v1/scenarios/sensitivity"),
    ("get", "/api/v1/scenarios/breakeven"),
    ("get", "/api/v1/scenarios/monte-carlo"),
    ("post", "/api/v1/scenarios/save"),
    ("get", "/api/v1/scenarios/saved"),
    ("get", "/api/v1/scenarios/saved/SCEN-ANY"),
    ("get", "/api/v1/analytics/scenario-model"),
]

FORBIDDEN_REPORT_PATTERNS = [
    r"813\.2", r"₹813", r"₹826", r"825\.65", r"FY28 Instamart", r"Monte Carlo", r"probability of profitability",
    r"quarters to parity", r"[Bb]reak-[Ee]ven [Ss]olver", r"scenario_analysis",
]


@pytest.fixture(scope="module", autouse=True)
def fresh_tables():
    build_and_materialize_analytical_tables()


@pytest.fixture(scope="module")
def obs():
    with sqlite3.connect(_get_sqlite_path()) as conn:
        return pd.read_sql_query(
            "SELECT company_id, segment_id, metric_id, fiscal_year, fiscal_quarter, value, denominator_basis "
            "FROM metric_observations", conn)


# --------------------------------------------------------------------------------------------
# 1. Retired functionality is not exposed
# --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("method,path", RETIRED_PATHS)
def test_retired_endpoints_return_410(method, path):
    res = getattr(client, method)(path, **({"json": {}} if method == "post" else {}))
    assert res.status_code == 410
    assert res.json()["status"] == "retired"


def test_retired_endpoints_absent_from_openapi():
    paths = client.get("/openapi.json").json()["paths"]
    assert not any("scenario" in p for p in paths)


def test_retired_modules_removed_and_not_imported():
    assert importlib.util.find_spec("backend.app.analytics.scenario_lab") is None
    assert importlib.util.find_spec("backend.app.analytics.scenario_model") is None
    assert importlib.util.find_spec("backend.app.api.v1.scenarios") is None
    for py in (ROOT / "backend" / "app").rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        assert "scenario_lab" not in text and "scenario_model" not in text, py
        assert "retired_forecasting" not in text.replace("archive/retired_forecasting", ""), py


def test_frontend_has_no_forecasting_ui():
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    for token in ("tab-scenarios", "Scenario Lab", "modal-save-scenario", "Monte Carlo", "scen-aov-slider"):
        assert token not in html, token
    for token in ("runScenarioSimulation", "renderScenarios", "confirmSaveScenario", "/scenarios/", "scenario-model",
                  "Quarters to Parity", "baseCM", "4.3%"):
        assert token not in js, token


def test_scenario_report_type_removed_and_reports_clean():
    assert "SCENARIOS_AND_SENSITIVITY" not in REPORT_TYPES
    for cfg in REPORT_TYPES.values():
        assert "scenario_analysis" not in cfg["default_sections"]
    for rtype in ("COMPREHENSIVE", "COMPANY_SPECIFIC", "EXECUTIVE_BRIEF"):
        text = json.dumps(generate_institutional_report(report_type=rtype, company="Swiggy"), ensure_ascii=False)
        for pat in FORBIDDEN_REPORT_PATTERNS:
            assert not re.search(pat, text), (rtype, pat)


def test_report_generation_api_still_works():
    res = client.post("/api/v1/reports/generate", json={"report_type": "COMPREHENSIVE"})
    assert res.status_code == 200
    assert res.json().get("report_id", res.json().get("report", {}).get("report_id"))


# --------------------------------------------------------------------------------------------
# 2. Missing data stays missing; no cross-company substitution
# --------------------------------------------------------------------------------------------
def test_blinkit_cm_and_aov_remain_unavailable():
    df = get_analytical_df()
    blinkit = df[(df["company"] == "Eternal") & (df["segment"] == "QuickCommerce")]
    assert blinkit["contribution_margin_pct"].isna().all()
    assert blinkit["aov_inr"].isna().all()

    data = get_overview_dashboard_data()
    cm_card = next(k for k in data["executive_kpis"] if k["id"] == "kpi_contribution_margin")
    blinkit_metric = next(m for m in cm_card["metrics"] if m["company"] == "Eternal")
    assert blinkit_metric["raw_value"] is None
    assert blinkit_metric["value_type"] == "UNAVAILABLE"
    assert all(v is None for v in data["revenue_trend"]["blinkit_cm"])
    assert data["aov_scatter_data"]["blinkit"]["points"] == []
    assert data["aov_scatter_data"]["blinkit"]["slope"] is None


def test_overview_values_come_from_the_same_company(obs):
    data = get_overview_dashboard_data(quarter="Q2FY27")
    q = obs[(obs["fiscal_year"] == "FY27") & (obs["fiscal_quarter"] == "Q2")]
    expected = {
        ("kpi_gov_nov", "Eternal"): q[q.metric_id == "eternal_b2c_nov"].value.iloc[0],
        ("kpi_gov_nov", "Swiggy"): q[q.metric_id == "swiggy_b2c_gov_cr"].value.iloc[0],
        ("kpi_adj_ebitda", "Eternal"): q[q.metric_id == "eternal_consolidated_adj_ebitda"].value.iloc[0],
        ("kpi_adj_ebitda", "Swiggy"): q[q.metric_id == "swiggy_consolidated_adj_ebitda_cr"].value.iloc[0],
        ("kpi_revenue", "Eternal"): q[q.metric_id == "eternal_consolidated_adj_rev"].value.iloc[0],
    }
    for card in data["executive_kpis"]:
        for m in card["metrics"]:
            key = (card["id"], m["company"])
            if key in expected:
                assert m["raw_value"] == pytest.approx(float(expected[key])), key
    # Swiggy consolidated adjusted revenue is printed from Q1FY26 (ingested 2026-12-01): shown where printed ...
    rev = next(k for k in data["executive_kpis"] if k["id"] == "kpi_revenue")
    swig = next(m for m in rev["metrics"] if m["company"] == "Swiggy")
    assert swig["raw_value"] == pytest.approx(float(q[q.metric_id == "swiggy_consolidated_adj_revenue_cr"].value.iloc[0]))
    # ... and unavailable (never filled in) for quarters before it was published
    early = next(k for k in get_overview_dashboard_data(quarter="Q2FY25")["executive_kpis"] if k["id"] == "kpi_revenue")
    assert next(m for m in early["metrics"] if m["company"] == "Swiggy")["raw_value"] is None


def test_metrics_table_values_trace_to_same_company_observations(obs):
    df = get_analytical_df()
    comp_map = {"Eternal": "ETERNAL", "Swiggy": "SWIGGY"}
    for _, row in df.iterrows():
        o = obs[(obs.company_id == comp_map[row["company"]]) &
                (obs.fiscal_year == row["fiscal_year"]) & (obs.fiscal_quarter == f"Q{int(row['quarter_num'])}")]
        own_values = set(o.value.dropna().round(4))
        for col in ("gov_cr", "nov_cr", "adj_revenue_cr", "adj_ebitda_cr", "aov_inr", "contribution_margin_pct", "dark_stores"):
            v = row[col]
            if pd.notna(v):
                assert round(float(v), 4) in own_values, (row["company"], row["quarter"], row["segment"], col, v)


# --------------------------------------------------------------------------------------------
# 3. GOV and NOV stay distinct; CM denominators preserved
# --------------------------------------------------------------------------------------------
def test_gov_and_nov_never_substituted(obs):
    df = get_analytical_df()
    gov_vals = set(obs[obs.metric_id.str.lower().str.contains("gov") & ~obs.metric_id.str.contains("pct")].value.dropna().round(4))
    nov_vals = set(obs[obs.metric_id.str.lower().str.contains("nov") & ~obs.metric_id.str.contains("pct")].value.dropna().round(4))
    for _, row in df.iterrows():
        if pd.notna(row["gov_cr"]):
            assert round(float(row["gov_cr"]), 4) in gov_vals, (row["company"], row["quarter"], row["segment"])
        if pd.notna(row["nov_cr"]):
            assert round(float(row["nov_cr"]), 4) in nov_vals, (row["company"], row["quarter"], row["segment"])
    # Swiggy does not disclose Food Delivery NOV: it must stay NULL, never filled from GOV
    swiggy_food = df[(df.company == "Swiggy") & (df.segment == "Food")]
    assert swiggy_food["nov_cr"].isna().all()
    assert swiggy_food["gov_cr"].notna().all()


def test_contribution_margin_denominators_preserved(obs):
    cm_obs = obs[obs.metric_id == "swiggy_contribution_margin_pct"]
    assert set(cm_obs.denominator_basis) == {"GOV"}
    df = get_analytical_df()
    with_cm = df[df.contribution_margin_pct.notna()]
    assert (with_cm.company == "Swiggy").all()
    assert (with_cm.contribution_margin_basis == "REPORTED_PCT_OF_GOV").all()


def test_derived_ratios_expose_their_basis_and_reproduce():
    df = get_analytical_df()
    tr = df[df.take_rate_pct.notna()]
    assert tr.take_rate_basis.notna().all()
    for _, r in tr.iterrows():
        denom = r["nov_cr"] if r["take_rate_basis"].endswith("_NOV") else r["gov_cr"]
        # one basis per company, matching the registry's derived contracts (2026-12-02): Eternal NOV, Swiggy GOV
        assert r["take_rate_basis"].endswith("_NOV" if r["company"] == "Eternal" else "_GOV")
        assert r["take_rate_pct"] == pytest.approx(round(r["adj_revenue_cr"] / denom * 100, 2), abs=0.01)


# --------------------------------------------------------------------------------------------
# 4. Historical statistics reproduce from stored observations and are labelled honestly
# --------------------------------------------------------------------------------------------
def test_rel001_regression_reproduces_from_database():
    df = get_analytical_df()
    s = df[(df.company == "Swiggy") & (df.segment == "QuickCommerce")].dropna(subset=["aov_inr", "contribution_margin_pct"])
    lr = stats.linregress(s.aov_inr.astype(float), s.contribution_margin_pct.astype(float))
    study = next(x for x in get_all_relationship_studies_with_fdr(df=df) if x["study_id"] == "REL-001")
    assert study["sample_size_n"] == len(s) == 10
    assert study["pearson_r_level"] == pytest.approx(lr.rvalue, abs=1e-3)
    assert study["r_squared"] == pytest.approx(lr.rvalue ** 2, abs=1e-3)
    assert study["p_value_level"] == pytest.approx(lr.pvalue, abs=1e-3)


def test_insignificant_results_are_labelled():
    studies = get_all_relationship_studies_with_fdr()
    for s in studies:
        if s["p_value_level"] is not None and s["p_value_level"] >= 0.05:
            assert s["is_significant_after_fdr"] is False, s["study_id"]
    widget = {q["study_id"]: q for q in get_overview_dashboard_data()["quantitative_studies"]}
    assert widget["REL-001"]["significance_label"].startswith("Not significant")
    assert widget["REL-001"]["is_significant_after_fdr"] is False

    lead = run_lead_lag()
    fd = lead["robustness_first_differences"]
    if fd["pearson_p_value"] >= 0.05:
        assert "Not significant" in fd["finding"]
    assert "predict" not in lead["hypothesis"].lower() or "not a forecast" in lead["hypothesis"].lower()


# --------------------------------------------------------------------------------------------
# 5. Approved historical workflows still respond
# --------------------------------------------------------------------------------------------
@pytest.mark.parametrize("path", [
    "/api/v1/analytics/overview-summary", "/api/v1/analytics/decomposition", "/api/v1/analytics/margin-bridge",
    "/api/v1/analytics/unit-economics", "/api/v1/analytics/network-comparison", "/api/v1/analytics/leading-indicator",
    "/api/v1/competitive/gaps", "/api/v1/competitive/structural-breaks", "/api/v1/quantitative/relationships",
    "/api/v1/credibility/commitments", "/api/v1/credibility/scorecard", "/api/v1/documents", "/api/v1/reports/list",
])
def test_historical_endpoints_still_work(path):
    assert client.get(path).status_code == 200


def test_observation_lineage_still_resolves(obs):
    with sqlite3.connect(_get_sqlite_path()) as conn:
        oid = conn.execute("SELECT observation_id FROM metric_observations LIMIT 1").fetchone()[0]
    res = client.get(f"/api/v1/observations/{oid}/lineage")
    assert res.status_code == 200


def test_blinkit_take_rate_is_not_shown_after_the_1p_switch():
    df = get_analytical_df()
    qc = df[(df.company == "Eternal") & (df.segment == "QuickCommerce")]
    post = qc[qc.apply(lambda r: (int(r.fiscal_year[2:]), int(r.quarter_num)) >= (26, 2), axis=1)]
    assert len(post) and post.take_rate_pct.isna().all()
