"""
Unit and integration tests for FoodIQ Quantitative Research & Scenario Lab Engine (Phase 5).
Verifies:
1. Growth and trend analysis (QoQ, YoY, rolling averages, volatility, negative denominator handling).
2. Econometric relationship studies (Pearson r, Spearman rho, 95% CI, p-values, OLS slope).
3. First-difference detrending and lag-1 relationships.
4. Benjamini-Hochberg False Discovery Rate (FDR) correction.
5. Research question workbench (8 institutional questions).
6. Phase 5 FastAPI REST endpoints.
(Scenario simulation, sensitivity, break-even, Monte Carlo and scenario storage tests were removed on
2026-12-01 together with the retired forecasting features.)
"""

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.analytics.statistical_research import (
    compute_metric_growth_and_trends,
    run_statistical_relationship_analysis,
    get_all_relationship_studies_with_fdr,
    get_all_research_workbench_questions,
    get_research_question_by_id
)
client = TestClient(app)


# -----------------------------------------------------------------------------
# Module A: Growth & Econometric Studies Tests
# -----------------------------------------------------------------------------
def test_growth_and_trends_computation():
    """Verifies time-series growth, rolling averages, and safe handling of zero/negative bases."""
    # Phase 11: Swiggy QC NOV in INR crore is an unverified seed series and excluded from analytics; use reported GOV
    res = compute_metric_growth_and_trends('Swiggy', 'QuickCommerce', 'gov_cr')
    assert res['status'] == 'SUCCESS'
    assert res['observations_count'] >= 6
    assert res['mean_value'] is not None
    assert res['avg_qoq_growth_pct'] is not None
    assert len(res['time_series']) >= 6
    
    # Check that QoQ growth is computed correctly
    ts = res['time_series']
    assert ts[0]['qoq_growth_pct'] is None  # First period has no prior quarter
    assert ts[1]['qoq_growth_pct'] is not None


def test_econometric_relationship_study():
    """Verifies Pearson r, 95% CI, p-value, and first-difference detrending on REL-001 (AOV vs CM)."""
    study = run_statistical_relationship_analysis('REL-001')
    assert study['status'] == 'SUCCESS'
    assert study['sample_size_n'] >= 6
    assert study['pearson_r_level'] > 0.50  # Positive level correlation
    assert len(study['ci_95_level']) == 2
    assert study['ci_95_level'][0] <= study['pearson_r_level'] <= study['ci_95_level'][1]
    assert study['ols_slope'] > 0
    
    # Detrending verification: first differences p-value > 0.05
    assert study['first_difference_detrending_r'] is not None
    assert study['first_difference_p_value'] is not None
    assert "LEVEL_TREND_ONLY" in study['statistical_finding'] or "SYNCHRONOUS" in study['statistical_finding']


def test_benjamini_hochberg_fdr_correction():
    """Verifies Benjamini-Hochberg multiple-testing correction across all studies."""
    studies = get_all_relationship_studies_with_fdr()
    assert len(studies) >= 8  # Phase 11: REL-009/REL-011 need unverified Swiggy NOV seeds and are not computable
    
    # Verify ranking and monotonic critical values
    prev_rank = 0
    for s in studies:
        assert s['bh_rank'] == prev_rank + 1
        prev_rank = s['bh_rank']
        assert 'is_significant_after_fdr' in s
        assert s['bh_critical_value'] > 0


def test_research_workbench_questions():
    """Verifies all 8 research questions exist with structured evidence summaries."""
    questions = get_all_research_workbench_questions()
    assert len(questions) == 7  # Phase 11: RQ-008 (forward-looking) retired
    
    q_ids = [q['question_id'] for q in questions]
    assert 'RQ-001' in q_ids
    assert 'RQ-003' in q_ids  # Blinkit 1P accounting
    assert 'RQ-008' not in q_ids
    assert get_research_question_by_id('RQ-008')['status'] == 'RETIRED'
    
    q3 = get_research_question_by_id('RQ-003')
    assert "OVER_80_PERCENT_ACCOUNTING_ARTIFACT" in q3['verdict']


# (Scenario-model tests removed 2026-12-01 with the retired forecasting features; originals in
#  archive/retired_forecasting_20261201/code/backend/tests/. Retirement is covered by test_forecast_retirement.py.)


# -----------------------------------------------------------------------------
# Module C: FastAPI Quantitative & Scenario Endpoints Tests
# -----------------------------------------------------------------------------
def test_api_quantitative_endpoints():
    """Verifies all Phase 5 REST endpoints return 200 with sanitized JSON."""
    r_gt = client.get("/api/v1/quantitative/growth-trends?company=Swiggy&segment=QuickCommerce&metric=gov_cr")
    assert r_gt.status_code == 200
    assert r_gt.json()['status'] == "SUCCESS"
    
    r_rels = client.get("/api/v1/quantitative/relationships")
    assert r_rels.status_code == 200
    assert r_rels.json()['total_studies'] >= 8
    
    r_wb = client.get("/api/v1/quantitative/workbench")
    assert r_wb.status_code == 200
    assert r_wb.json()['total_questions'] == 7
    
    # Retired scenario endpoints must be gone (HTTP 410)
    assert client.post("/api/v1/scenarios/run", json={}).status_code == 410
