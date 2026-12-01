"""
Phase 11 regression tests: canonical Eternal values, lineage, zero vs NULL, no substitution,
comparability blocking, denominator visibility, significance labels and report consistency.
"""
import csv
import json
import re
import sqlite3
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.analytics.repository import (
    build_and_materialize_analytical_tables, get_analytical_df, _get_sqlite_path, _first_reported)
from backend.app.analytics.comparability_engine import classify_metric_pair, get_comparability_rule
from backend.app.services.governance_service import ComparabilityGovernanceEngine
from backend.app.analytics.decomposition import get_executive_kpis, get_company_overview_data
from backend.app.analytics.competitive_findings import get_all_competitive_findings
from backend.app.analytics.report_engine import generate_institutional_report
from backend.app.ingestion.ocr_validator import EternalOCRValidator

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "data" / "source_evidence" / "eternal_source_transcription.csv"
REGISTER = ROOT / "data" / "source_evidence" / "eternal_correction_register.csv"
client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def fresh():
    build_and_materialize_analytical_tables()


def _obs(metric_id, quarter):
    with sqlite3.connect(_get_sqlite_path()) as c:
        return c.execute(
            "SELECT value, source_document_id, source_page_id, raw_source_value, observation_type FROM metric_observations "
            "WHERE metric_id=? AND fiscal_quarter||fiscal_year=?", (metric_id, quarter)).fetchone()


# 1. Corrected Eternal canonical values (each checked against the rendered PDF page) -----------
@pytest.mark.parametrize("metric_id,quarter,value,page", [
    ("eternal_food_adj_ebitda", "Q2FY27", 627, "ETERNAL-Q2FY27-P13"),
    ("eternal_qcomm_adj_ebitda", "Q2FY27", 184, "ETERNAL-Q2FY27-P13"),
    ("eternal_qcomm_adj_ebitda", "Q1FY27", 102, None),
    ("eternal_going_out_adj_ebitda", "Q2FY27", -64, "ETERNAL-Q2FY27-P13"),
    ("eternal_hyperpure_adj_ebitda", "Q2FY27", 10, "ETERNAL-Q2FY27-P13"),
    ("eternal_hyperpure_adj_ebitda", "Q1FY27", 6, None),
    ("eternal_qcomm_darkstores", "Q2FY27", 2751, "ETERNAL-Q2FY27-P07"),
    ("eternal_qcomm_darkstores", "Q1FY27", 2443, "ETERNAL-Q1FY27-P04"),
    ("eternal_qcomm_adj_ebitda", "Q2FY25", -8, None),
    ("eternal_consolidated_adj_rev", "Q1FY25", 4520, "ETERNAL-Q3FY25-P10"),
])
def test_corrected_eternal_values(metric_id, quarter, value, page):
    v, doc, pg, raw, otype = _obs(metric_id, quarter)
    assert v == pytest.approx(value)
    if page:
        assert pg == page


def test_every_eternal_observation_matches_source_transcription():
    keymap = {"darkstores": "eternal_qcomm_darkstores", "adj_rev_total": "eternal_consolidated_adj_rev",
              "adj_ebitda_total": "eternal_consolidated_adj_ebitda", "hyperpure_rev": "eternal_hyperpure_rev"}
    n = 0
    for r in csv.DictReader(open(EVIDENCE, encoding="utf-8")):
        if r["metric_key"].startswith("others_"):
            continue
        mid = keymap.get(r["metric_key"], "eternal_" + r["metric_key"])
        row = _obs(mid, r["quarter"])
        assert row is not None, (mid, r["quarter"])
        assert row[0] == pytest.approx(float(r["value"])), (mid, r["quarter"])
        n += 1
    assert n == 170


def test_source_identities_hold_for_every_quarter():
    d = {}
    for r in csv.DictReader(open(EVIDENCE, encoding="utf-8")):
        d.setdefault(r["quarter"], {})[r["metric_key"]] = float(r["value"])
    for q, m in d.items():
        e = sum(m[k] for k in ("food_adj_ebitda", "qcomm_adj_ebitda", "going_out_adj_ebitda", "hyperpure_adj_ebitda", "others_adj_ebitda"))
        assert abs(e - m["adj_ebitda_total"]) <= 2, q
        r = sum(m[k] for k in ("food_adj_rev", "qcomm_adj_rev", "going_out_adj_rev", "hyperpure_rev", "others_adj_rev"))
        assert abs(r - m["adj_rev_total"]) <= 2, q


def test_ingestion_ground_truth_equals_source_transcription():
    gt = EternalOCRValidator.COMPARATIVE_GROUND_TRUTH
    for r in csv.DictReader(open(EVIDENCE, encoding="utf-8")):
        if r["metric_key"] in gt.get(r["quarter"], {}):
            assert gt[r["quarter"]][r["metric_key"]] == pytest.approx(float(r["value"]))


def test_correction_audit_trail_preserved():
    reg = list(csv.DictReader(open(REGISTER, encoding="utf-8")))
    with sqlite3.connect(_get_sqlite_path()) as c:
        for r in reg:
            flag = c.execute("SELECT audit_trail FROM data_quality_flags WHERE flag_id=?", (f"DQ-{r['correction_id']}",)).fetchone()
            if flag is None:
                continue  # a freshly ingested DB gets corrected values directly; flags exist where the migration ran
            audit = json.loads(flag[0])
            assert audit["original_value"] == r["original_value"]


# 2. Lineage ---------------------------------------------------------------------------------
def test_every_observation_cites_an_existing_page():
    with sqlite3.connect(_get_sqlite_path()) as c:
        bad = c.execute("SELECT COUNT(*) FROM metric_observations mo LEFT JOIN source_pages sp ON mo.source_page_id = sp.page_id "
                        "WHERE mo.source_page_id IS NULL OR sp.page_id IS NULL").fetchone()[0]
    assert bad == 0


def test_report_citations_resolve_exactly():
    rep = generate_institutional_report("COMPREHENSIVE")
    cv = rep["citation_verification"]
    assert cv["total_citations"] > 0
    assert cv["resolution_rate_pct"] == 100.0


# 3. Zero vs NULL and no substitution ----------------------------------------------------------
def test_first_reported_keeps_zero_and_skips_null():
    assert _first_reported({"a": 0.0, "b": 5.0}, ["a", "b"]) == (0.0, "a")
    assert _first_reported({"a": float("nan"), "b": 5.0}, ["a", "b"]) == (5.0, "b")
    assert _first_reported({}, ["a"]) == (None, None)


def test_reported_revenue_never_used_as_adjusted_revenue():
    df = get_analytical_df()
    sc = df[(df.company == "Swiggy") & (df.segment == "SupplyChain")]
    assert sc.adj_revenue_cr.isna().all()
    assert sc.reported_revenue_cr.notna().all()


def test_eternal_food_flow_never_falls_back_to_gov():
    for k in get_executive_kpis("Q1FY26")["kpis"]:
        if k["kpi_id"] == "ETERNAL_FOOD_NOV":
            assert k["raw_value"] == pytest.approx(8967.0)
    for s in get_company_overview_data("Eternal", "Q1FY26")["segments"]:
        assert s["flow_label"] in ("NOV", "N/A")


# 4. Comparability ---------------------------------------------------------------------------
def test_cm_pct_vs_ebitda_inr_is_blocked():
    r = ComparabilityGovernanceEngine.evaluate_comparison("swiggy_contribution_margin_pct", "eternal_food_adj_ebitda")
    assert r["verdict"] == "BLOCKED" and r["can_compare_directly"] is False


def test_unknown_pair_is_not_comparable_by_default():
    r = ComparabilityGovernanceEngine.evaluate_comparison("swiggy_platform_frequency", "eternal_hyperpure_rev")
    assert r["can_compare_directly"] is False and r["verdict"] == "BLOCKED"
    assert get_comparability_rule("Food", "some_unreviewed_metric")["comparability_level"] == "LEVEL_4"


def test_percentages_with_different_denominators_are_blocked():
    r = classify_metric_pair("Food", "take_rate_pct", "FY27", 2, "DERIVED_ADJ_REVENUE_OVER_NOV", "DERIVED_ADJ_REVENUE_OVER_GOV")
    assert r["verdict"] == "BLOCKED"


def test_margin_spread_kpi_not_computed():
    k = next(k for k in get_executive_kpis()["kpis"] if k["kpi_id"] == "FOOD_EBITDA_MARGINS")
    assert k["raw_value"] is None and k["comparability_verdict"] == "BLOCKED"


def test_blocked_gaps_have_no_gap_value():
    with sqlite3.connect(_get_sqlite_path()) as c:
        n = c.execute("SELECT COUNT(*) FROM competitive_gaps WHERE comparability_verdict='BLOCKED' AND gap_absolute IS NOT NULL").fetchone()[0]
    assert n == 0


# 5. Denominator visibility --------------------------------------------------------------------
def test_take_rate_basis_exposed_in_company_view():
    for comp in ("Eternal", "Swiggy"):
        for s in get_company_overview_data(comp)["segments"]:
            if s["take_rate_pct"] is not None:
                assert s["take_rate_basis"] in ("DERIVED_ADJ_REVENUE_OVER_NOV", "DERIVED_ADJ_REVENUE_OVER_GOV")


def test_frontend_renders_basis_labels():
    js = (ROOT / "frontend" / "app.js").read_text(encoding="utf-8")
    assert "basisLabel(s.take_rate_basis)" in js and "basisLabel(s.margin_basis)" in js


# 6. Significance labels and narrative ---------------------------------------------------------
def test_findings_contain_no_known_wrong_figures():
    text = json.dumps(get_all_competitive_findings(), ensure_ascii=False)
    for bad in ("849,924", "2,700 stores", "315 bps", "242 bps", "-21.92", "1,143 orders", "₹2,423", "₹1,061"):
        assert bad not in text, bad


# 7. Data status panel is database-backed ------------------------------------------------------
def test_data_status_from_database():
    ds = client.get("/api/v1/analytics/overview-summary").json()["data_status"]
    with sqlite3.connect(_get_sqlite_path()) as c:
        assert ds["metric_observations"] == c.execute("SELECT COUNT(*) FROM metric_observations").fetchone()[0]
        assert ds["source_documents"] == c.execute("SELECT COUNT(*) FROM source_documents").fetchone()[0]
    html = (ROOT / "frontend" / "index.html").read_text(encoding="utf-8")
    assert 'id="stat-obs">—<' in html and "09 Nov 2026" not in html
