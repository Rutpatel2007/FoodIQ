"""
Phases 12-17: metric registry, evidence lineage, comparability engine, definition drift, historical analysis and
management commitments. Unit tests plus the six end-to-end API workflows (A-F) from the directive.
"""
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.analytics.repository import _get_sqlite_path
from backend.app.registry import services as svc
from backend.app.registry.seed import seed_all
from backend.app.registry.sources import excerpt_on_page

ROOT = Path(__file__).resolve().parents[2]
client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def seeded():
    with sqlite3.connect(_get_sqlite_path()) as c:
        seed_all(c)


def data(resp):
    assert resp.status_code == 200, resp.text
    return resp.json()["data"]


# ------------------------------------------------------------------ Phase 12
def test_registry_has_no_validation_errors_and_covers_all_observations():
    v = svc.validate_registry()
    assert v["errors"] == 0, [i for i in v["issues"] if i["severity"] == "ERROR"]
    assert svc.evidence_coverage()["observations_without_contract"] == 0


def test_company_specific_contracts_are_distinct():
    e, s = svc.contract_detail("ETERNAL.FOOD.NOV"), svc.contract_detail("SWIGGY.FOOD.GOV")
    assert e["metric_category"] == s["metric_category"] == "ORDER_VALUE"
    assert e["definition"] != s["definition"]
    assert e["canonical_key"] != s["canonical_key"]


def test_percentage_contracts_have_denominators():
    for c in svc.list_contracts():
        if "%" in c["unit"]:
            assert c["denominator"], c["contract_id"]


def test_definition_versions_for_1p_break():
    d = svc.contract_detail("ETERNAL.QC.ADJ_REVENUE")
    vs = d["versions"]
    assert [v["version"] for v in vs] == [1, 2]
    assert vs[0]["valid_to"] == "Q1FY26" and vs[1]["valid_from"] == "Q2FY26"
    assert vs[1]["break_id"] == "SB-ETERNAL-BLINKIT-1P"


def test_unverified_and_partial_definitions_are_visible():
    st = {c["contract_id"]: c["status"] for c in svc.list_contracts()}
    # Milestone 1 (2026-12-01): Swiggy QC NOV has two reported quarters; Eternal food NOV definition located;
    # going-out NOV stays partial because the corpus never states how its discounts are netted
    assert st["SWIGGY.QC.NOV"] == "ACTIVE"
    assert st["ETERNAL.FOOD.NOV"] == "ACTIVE"
    assert st["ETERNAL.GOING_OUT.NOV"] == "DEFINITION_PARTIAL"
    assert st["SWIGGY.CONSOLIDATED.ADJ_REVENUE"] == "ACTIVE"  # printed values ingested 2026-12-01 (p18b)


def test_derived_formula_reproduces_and_null_when_input_missing():
    d = svc.derived_value("DERIVED.ETERNAL.TAKE_RATE_NOV", "Q2FY27", "ETERNAL_FOOD")
    rev, nov = (i["value"] for i in d["inputs"])
    assert d["result"] == pytest.approx(round(rev / nov * 100, 2))
    missing = svc.derived_value("DERIVED.ETERNAL.NOV_PER_STORE_DAY", "Q2FY27")
    assert missing["result"] == pytest.approx(round(20940 * 1e7 / (2751 * 91.25)))
    # Swiggy QC NOV in crore is unverified -> no NOV-based Instamart ratio can be computed
    none = svc.derived_value("DERIVED.ETERNAL.TAKE_RATE_NOV", "Q2FY27", "SWIGGY_QUICK_COMMERCE")
    assert none["result"] is None and none["status"] == "NOT_COMPUTABLE"


# ------------------------------------------------------------------ Phase 15
def test_observation_lineage_chain_and_correction_history():
    oid = "OBS-ETERNAL-Q2FY27-ETERNAL_QUICK_COMMERCE-qcomm_adj_ebitda-v1"
    d = svc.observation_lineage(oid)
    assert d["observation"]["value"] == 184
    assert d["page"]["pdf_page_number"] == 13
    assert d["pdf_available"] is True
    assert d["lineage_complete"] is True
    with sqlite3.connect(_get_sqlite_path()) as c:
        has_flag = c.execute("SELECT 1 FROM data_quality_flags WHERE flag_id LIKE 'DQ-CORR-%' AND observation_id=?", (oid,)).fetchone()
    if has_flag:
        assert d["evidence_class"] == "CORRECTED_AND_VERIFIED"
        assert d["corrections"][0]["original_value"] == "13"


def test_pdf_served_only_for_checksum_verified_documents():
    r = client.get("/api/v1/evidence/documents/ETERNAL-Q2FY27/pdf")
    assert r.status_code == 200 and r.headers["content-type"] == "application/pdf" and r.content[:4] == b"%PDF"
    assert client.get("/api/v1/evidence/documents/NOT-A-DOC/pdf").status_code == 404
    docs = data(client.get("/api/v1/evidence/documents"))
    assert all("file_path" not in d for d in docs)


def test_coverage_counts_come_from_database():
    cov = data(client.get("/api/v1/evidence/coverage"))
    with sqlite3.connect(_get_sqlite_path()) as c:
        assert cov["observations"] == c.execute("SELECT COUNT(*) FROM metric_observations").fetchone()[0]
        assert cov["unverified_observations"] == c.execute("SELECT COUNT(*) FROM metric_observations WHERE observation_type='MANAGEMENT_ESTIMATE'").fetchone()[0]
    assert cov["observations_missing_source_page"] == 0


# ------------------------------------------------------------------ Phase 13
@pytest.mark.parametrize("a,b,pa,pb,seg_a,verdict", [
    ("ETERNAL.QC.DARK_STORES", "SWIGGY.QC.DARK_STORES", "Q2FY27", "Q2FY27", None, "COMPARABLE"),
    ("DERIVED.ETERNAL.ADJ_EBITDA_MARGIN_NOV", "SWIGGY.FOOD.ADJ_EBITDA_MARGIN", "Q1FY26", "Q1FY26", "ETERNAL_FOOD", "COMPARABLE_AFTER_ADJUSTMENT"),
    ("ETERNAL.FOOD.ADJ_REVENUE", "SWIGGY.FOOD.ADJ_REVENUE", "Q2FY27", "Q2FY27", None, "DIRECTIONAL_ONLY"),
    ("SWIGGY.FOOD.CM_PCT", "ETERNAL.FOOD.ADJ_EBITDA", "Q2FY27", "Q2FY27", None, "BLOCKED"),
    ("ETERNAL.FOOD.NOV", "SWIGGY.FOOD.GOV", "Q2FY27", "Q2FY27", None, "BLOCKED"),
    ("DERIVED.ETERNAL.ADJ_EBITDA_MARGIN_NOV", "SWIGGY.FOOD.ADJ_EBITDA_MARGIN", "Q2FY27", "Q2FY27", "ETERNAL_FOOD", "BLOCKED"),
    ("ETERNAL.FOOD.ADJ_EBITDA", "SWIGGY.FOOD.ADJ_EBITDA", "Q2FY27", "Q1FY27", None, "BLOCKED"),
    ("ETERNAL.QC.ADJ_REVENUE", "SWIGGY.QC.ADJ_REVENUE", "Q2FY27", "Q2FY27", None, "BLOCKED"),
    ("ETERNAL.QC.ADJ_REVENUE", "ETERNAL.QC.ADJ_REVENUE", "Q1FY26", "Q2FY26", None, "BLOCKED"),
])
def test_four_verdicts(a, b, pa, pb, seg_a, verdict):
    r = svc.evaluate_comparison(a, b, pa, pb, seg_a, None, persist=False)
    assert r["verdict"] == verdict, r["incompatibility_findings"]
    assert r["rules_evaluated"] and r["allowed_interpretation"] and r["prohibited_interpretation"]
    if verdict == "BLOCKED":
        assert r["gap"] is None


def test_adjustment_is_reproducible_and_cross_checked():
    r = svc.evaluate_comparison("DERIVED.ETERNAL.ADJ_EBITDA_MARGIN_NOV", "SWIGGY.FOOD.ADJ_EBITDA_MARGIN", "Q1FY26", "Q1FY26", "ETERNAL_FOOD", None, persist=False)
    ebitda, gov = (i["value"] for i in r["adjustment"]["inputs"])
    assert r["adjustment"]["adjusted_value"] == pytest.approx(round(ebitda / gov * 100, 2))
    assert r["adjustment"]["adjusted_value"] == pytest.approx(4.2, abs=0.05)  # Eternal's own table: 4.2% of GOV (ETERNAL-Q1FY26-P12)


def test_similar_names_never_comparable_without_rule():
    r = svc.evaluate_comparison("ETERNAL.FOOD.ADJ_EBITDA", "SWIGGY.FOOD.ADJ_EBITDA", "Q2FY27", "Q2FY27", persist=False)
    assert r["verdict"] in ("DIRECTIONAL_ONLY", "BLOCKED")


def test_evaluation_history_keeps_rule_set_version():
    before = len(svc.evaluation_history(500))
    r = data(client.post("/api/v1/workbench/evaluate", json={"contract_a": "ETERNAL.QC.DARK_STORES", "contract_b": "SWIGGY.QC.DARK_STORES",
                                                              "period_a": "Q2FY27", "period_b": "Q2FY27"}))
    h = svc.evaluation_history(500)
    assert len(h) == before + 1 and h[0]["rule_set_version"] == r["rule_set_version"]


def test_invalid_requests_rejected():
    assert client.post("/api/v1/workbench/evaluate", json={"contract_a": "X", "contract_b": "Y", "period_a": "2027", "period_b": "Q2FY27"}).status_code == 422
    assert client.post("/api/v1/workbench/evaluate", json={"contract_a": "X", "contract_b": "Y", "period_a": "Q2FY27", "period_b": "Q2FY27"}).status_code == 404


# ------------------------------------------------------------------ Phase 14
def test_verified_breaks_have_evidence_on_page():
    for b in svc.list_breaks(status="SOURCE_VERIFIED"):
        assert b["evidence_page_id"] and excerpt_on_page(b["evidence_excerpt"], b["evidence_page_id"]), b["break_id"]
        assert b["effective_period"] and b["comparison_restrictions"]


def test_candidates_are_not_presented_as_verified():
    cands = [b for b in svc.list_breaks() if b["detection_method"] == "AUTOMATED"]
    assert cands and all(c["verification_status"] != "SOURCE_VERIFIED" for c in cands)
    # unreviewed candidates keep LOW confidence; reviewed ones carry the analyst's evidence
    assert all(c["confidence"] == "LOW" for c in cands if c["verification_status"] == "CANDIDATE")


def test_effective_and_announcement_periods_distinguished():
    b = next(x for x in svc.list_breaks() if x["break_id"] == "SB-ETERNAL-BLINKIT-1P")
    assert b["effective_period"] == "Q2FY26" and b["announcement_period"] == "Q1FY26"


# ------------------------------------------------------------------ Phase 16
def test_variance_blocked_across_high_break_and_computed_otherwise():
    assert svc.historical_variance("ETERNAL.QC.ADJ_REVENUE", "Q1FY26", "Q2FY26")["status"] == "BLOCKED_BY_STRUCTURAL_BREAK"
    v = svc.historical_variance("ETERNAL.QC.NOV", "Q1FY26", "Q2FY26")
    assert v["status"] == "COMPUTED" and v["change"]["absolute"] == pytest.approx(11679 - 9203)


def test_ratio_change_reported_in_bps():
    v = svc.historical_variance("SWIGGY.QC.CM_PCT", "Q1FY27", "Q2FY27")
    assert v["change"]["bps"] == pytest.approx(-80.0) and v["change"]["percent"] is None


def test_decomposition_reconciles_exactly():
    d = svc.decompose_gov("SWIGGY", "SWIGGY_QUICK_COMMERCE", "Q1FY27", "Q2FY27")
    assert d["reconciles"] is True
    assert d["volume_effect_cr"] + d["price_effect_cr"] + d["interaction_cr"] == pytest.approx(d["total_change_cr"], abs=0.02)
    assert svc.decompose_gov("ETERNAL", "ETERNAL_QUICK_COMMERCE", "Q1FY27", "Q2FY27")["status"] == "NOT_AVAILABLE"


def test_series_marks_missing_and_unverified_values():
    s = {p["quarter"]: p for p in svc.historical_series("SWIGGY.QC.NOV")["points"]}
    assert all(s[q]["value"] is None and s[q]["evidence_class"] == "UNVERIFIED" for q in s if q not in ("Q1FY27", "Q2FY27"))
    assert s["Q1FY27"]["value"] == 5817 and s["Q2FY27"]["value"] == 6594
    e = svc.historical_series("ETERNAL.FOOD.GOV")
    assert [p["evidence_class"] for p in e["points"]][-1] == "UNAVAILABLE"


# ------------------------------------------------------------------ Phase 17
def test_commitments_have_located_statements_and_no_invented_targets():
    rows = svc.list_commitments()
    assert rows and all(r["verification_status"] == "STATEMENT_LOCATED_ON_PAGE" for r in rows)
    for r in rows:
        assert excerpt_on_page(r["original_statement"], r["source_page_id"])


def test_commitment_evaluations():
    st = {r["commitment_id"]: r["evaluation_status"] for r in svc.list_commitments()}
    assert st["CMT-ET-001"] == "DELIVERED"          # 2,027 >= 2,000 by Q3FY26
    assert st["CMT-ET-002"] == "NOT_DELIVERED"      # 2,027 < 2,100 (company acknowledges ~70 short)
    assert st["CMT-ET-003"] == "IN_PROGRESS"        # deadline Mar 2027 not reached
    assert st["CMT-SW-001"] == "PARTIALLY_DELIVERED"
    assert st["CMT-SW-003"] == "INSUFFICIENT_EVIDENCE"
    assert st["CMT-SW-008"] == "NOT_MEASURABLE"


def test_summary_uses_evaluable_denominator():
    s = data(client.get("/api/v1/commitments/summary"))
    for comp in ("ETERNAL", "SWIGGY"):
        x = s[comp]
        assert x["evaluable"] == x["counts"]["DELIVERED"] + x["counts"]["PARTIALLY_DELIVERED"] + x["counts"]["NOT_DELIVERED"]
        assert f"of {x['evaluable']} evaluable" in x["statement"]
    assert s["legacy_unverified_records"] == 26


# ------------------------------------------------------------------ Workflows A-F (API)
def test_workflow_a_metric_definition():
    m = data(client.get("/api/v1/registry/metrics?search=blinkit adjusted revenue"))
    d = data(client.get(f"/api/v1/registry/metrics/{m[0]['contract_id']}"))
    assert d["definition"] and d["source_page_id"] and len(d["versions"]) >= 2
    assert client.get(f"/api/v1/evidence/documents/{d['source_page_id'].rsplit('-P', 1)[0]}/pdf").status_code == 200


def test_workflow_b_comparability():
    r = data(client.post("/api/v1/workbench/evaluate", json={"contract_a": "SWIGGY.FOOD.CM_PCT", "contract_b": "ETERNAL.FOOD.ADJ_EBITDA",
                                                              "period_a": "Q2FY27", "period_b": "Q2FY27"}))
    assert r["verdict"] == "BLOCKED" and any(d["dimension"].startswith("5 Unit") for d in r["incompatibility_findings"])
    assert r["metric_a"]["definition_page"] and r["metric_b"]["definition_page"]


def test_workflow_c_structural_break():
    b = next(x for x in data(client.get("/api/v1/drift/breaks?company=ETERNAL&status=SOURCE_VERIFIED")) if x["break_id"] == "SB-ETERNAL-BLINKIT-1P")
    assert "ETERNAL.QC.ADJ_REVENUE" in b["affected_contracts"] and "Q2FY26" in b["affected_periods"]
    v = data(client.get("/api/v1/historical/variance/ETERNAL.QC.ADJ_REVENUE?from_q=Q1FY26&to_q=Q2FY26"))
    assert v["status"] == "BLOCKED_BY_STRUCTURAL_BREAK" and v["change"] is None


def test_workflow_d_evidence_lineage():
    ov = client.get("/api/v1/analytics/overview-summary").json()
    eternal_nov = next(m for k in ov["executive_kpis"] if k["id"] == "kpi_gov_nov" for m in k["metrics"] if m["company"] == "Eternal")
    m = data(client.get("/api/v1/registry/metrics/ETERNAL.B2C.NOV"))
    obs = next(o for o in m["observations"] if o["quarter"] == ov["selected_quarter"])
    assert obs["value"] == pytest.approx(eternal_nov["raw_value"])
    lin = data(client.get(f"/api/v1/evidence/observations/{obs['observation_id']}"))
    assert lin["page"]["pdf_page_number"] and lin["pdf_url"]
    page = data(client.get(f"/api/v1/evidence/pages/{lin['page']['page_id']}"))
    assert page["physical_pdf_page"] == lin["page"]["pdf_page_number"]


def test_workflow_e_historical_analysis():
    v = data(client.get("/api/v1/historical/variance/SWIGGY.QC.GOV?from_q=Q1FY27&to_q=Q2FY27"))
    a, b = v["inputs"]
    assert v["change"]["absolute"] == pytest.approx(b["value"] - a["value"])
    assert a["source_page_id"] and b["source_page_id"]


def test_workflow_f_management_commitment():
    c = next(x for x in data(client.get("/api/v1/commitments?company=ETERNAL&search=2,100")) if x["commitment_id"] == "CMT-ET-002")
    assert c["source_pdf_url"] and c["actual_source_page_id"] and c["target_deadline"] == "Q3FY26"
    assert excerpt_on_page(c["original_statement"], c["source_page_id"])
    assert c["actual_value"] == 2027 and c["evaluation_status"] == "NOT_DELIVERED"


# ------------------------------------------------------------------ Regression guards
def test_no_forecasting_in_new_workspaces():
    js = (ROOT / "frontend" / "research.js").read_text(encoding="utf-8").lower()
    for token in ("forecast", "predict", "monte carlo", "scenario", "projection"):
        assert token not in js, token


def test_research_status_is_database_backed():
    s = data(client.get("/api/v1/research/status"))
    assert s["metric_contracts"] == len(svc.list_contracts())
    assert s["registry_validation_errors"] == 0


# ------------------------------------------------------------------ API validation: remaining read endpoints
@pytest.mark.parametrize("url", [
    "/api/v1/registry/validation",
    "/api/v1/evidence/derived/DERIVED.ETERNAL.TAKE_RATE_NOV?quarter=Q2FY27&segment=ETERNAL_FOOD",
    "/api/v1/workbench/history?limit=5",
    "/api/v1/historical/series/ETERNAL.QC.ADJ_REVENUE",
    "/api/v1/historical/decomposition?company=SWIGGY&segment=SWIGGY_QUICK_COMMERCE&from_q=Q1FY27&to_q=Q2FY27",
    "/api/v1/historical/quarters",
    "/api/v1/commitments",
])
def test_read_endpoints_return_data(url):
    assert data(client.get(url)) is not None


def test_unknown_ids_are_not_found_rather_than_empty():
    assert client.get("/api/v1/registry/metrics/NOT.A.CONTRACT").status_code == 404
    assert client.get("/api/v1/historical/series/NOT.A.CONTRACT").status_code == 404
