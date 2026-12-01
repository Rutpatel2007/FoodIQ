"""
Phase 19: research and decision reports. Every report type end to end, validation (including negative cases),
reproducibility, versioning, stale-data detection and exports.
"""
import copy
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.app.analytics.repository import _get_sqlite_path
from backend.app.claims.store import seed_claims
from backend.app.main import app
from backend.app.research_reports import service
from backend.app.research_reports.core import safe_eval, validate

client = TestClient(app)

CASES = [
    ("COMPANY_PERFORMANCE", {"company": "SWIGGY", "period": "Q2FY27"}),
    ("COMPANY_PERFORMANCE", {"company": "ETERNAL", "period": "Q2FY26", "segment": "ETERNAL_QUICK_COMMERCE"}),
    ("CROSS_COMPANY_COMPARABILITY", {"segment_type": "FOOD", "period": "Q1FY26"}),
    ("CROSS_COMPANY_COMPARABILITY", {"segment_type": "QUICK_COMMERCE", "period": "Q2FY27"}),
    ("UNIT_ECONOMICS", {"company": "SWIGGY", "segment": "SWIGGY_QUICK_COMMERCE", "from_q": "Q1FY26", "to_q": "Q2FY27"}),
    ("PROFITABILITY_VARIANCE", {"segment": "ETERNAL_FOOD", "from_q": "Q2FY26", "to_q": "Q2FY27"}),
    ("MANAGEMENT_COMMITMENTS", {"company": "SWIGGY"}),
    ("CLAIM_AUDIT", {"claim_ids": ["CLM-FQ-001", "CLM-SW-004"]}),
    ("DATA_QUALITY", {}),
]


@pytest.fixture(scope="module", autouse=True)
def claims():
    seed_claims()


@pytest.fixture(scope="module")
def reports():
    return {f"{t}|{json.dumps(p, sort_keys=True)}": service.generate(t, p, "Test Analyst") for t, p in CASES}


def test_every_report_type_generates_and_verifies(reports):
    assert {k.split("|")[0] for k in reports} == set(service.REPORT_TYPES)
    for k, r in reports.items():
        assert r["validation_status"] == "VERIFIED", (k, [c for c in r["validation"]["checks"] if not c["passed"]])
        assert r["data_status"] == "CURRENT"


def test_citations_resolve_to_physical_pages_and_cells_are_labelled(reports):
    for r in reports.values():
        d = r["document"]
        for c in d["citations"]:
            assert c["resolved"] and c["physical_page"] >= 1 and c["pdf_url"].endswith(f"#page={c['physical_page']}")
        for s in d["sections"]:
            for b in s["blocks"]:
                if b["kind"] == "table":
                    for row in b["rows"]:
                        for x in row:
                            if isinstance(x, dict) and "cls" in x:
                                assert x["cls"] in d["information_classes"] or x["cls"] == "STRUCTURE"
                                if x["cls"] == "REPORTED":
                                    assert x["cite"]


def test_calculations_are_reproducible_from_stored_inputs(reports):
    n = 0
    for r in reports.values():
        for k in r["document"]["calculations"]:
            env = {name: i["value"] for name, i in k["inputs"].items()}
            assert round(safe_eval(k["formula"], env), 4) == pytest.approx(k["output"], abs=0.5 * 10 ** -int(k["rounding"].split(", ")[1].split()[0]))
            n += 1
    assert n > 50


def test_blocked_comparisons_show_no_gap(reports):
    r = reports['CROSS_COMPANY_COMPARABILITY|{"period": "Q2FY27", "segment_type": "QUICK_COMMERCE"}']
    comps = [b for s in r["document"]["sections"] for b in s["blocks"] if b["kind"] == "comparison"]
    assert any(c["verdict"] == "BLOCKED" for c in comps)
    assert all(c["gap"] is None for c in comps if c["verdict"] in ("BLOCKED", "DIRECTIONAL_ONLY"))


def test_changes_across_high_breaks_are_not_calculated():
    r = service.generate("COMPANY_PERFORMANCE", {"company": "ETERNAL", "period": "Q2FY26", "segment": "ETERNAL_QUICK_COMMERCE"}, "Test Analyst")
    rows = [row for s in r["document"]["sections"] for b in s["blocks"] if b["kind"] == "table" for row in b["rows"]]
    rev = next(row for row in rows if row[0] == "Blinkit Adjusted Revenue")
    assert rev[5]["v"] is None and rev[5]["cls"] == "COMPARABILITY_LIMITATION" and "SB-ETERNAL-BLINKIT-1P" in rev[5]["note"]


def _doc(reports):
    return copy.deepcopy(reports['PROFITABILITY_VARIANCE|{"from_q": "Q2FY26", "segment": "ETERNAL_FOOD", "to_q": "Q2FY27"}']["document"])


def test_validation_catches_tampering(reports):
    d = _doc(reports)
    d["calculations"][0]["output"] += 1
    assert "Every calculation is reproducible from its stored inputs" in validate(d)["critical_failures"]
    d = _doc(reports)
    d["sections"][0]["blocks"].append({"kind": "statement", "text": "Margins will reach 7% by FY28.", "cls": "ANALYST_INTERPRETATION", "cites": [], "calcs": []})
    assert "No forecasting language or projections" in validate(d)["critical_failures"]
    d = _doc(reports)
    d["sections"][0]["blocks"].append({"kind": "statement", "text": "EBITDA rose because of lower delivery costs.", "cls": "DERIVED", "cites": [], "calcs": []})
    assert "Causal statements are attributed (management, with page) or labelled as interpretation" in validate(d)["critical_failures"]
    d = _doc(reports)
    d["sections"][0]["blocks"].append({"kind": "table", "title": "t", "columns": ["x"], "rows": [[{"v": 0, "cls": "UNAVAILABLE"}]]})
    assert "Missing and unverified values are not shown as numbers" in validate(d)["critical_failures"]
    d = _doc(reports)
    d["citations"][0]["resolved"] = False
    assert "Every citation resolves to a physical PDF page" in validate(d)["critical_failures"]


def test_versions_and_stale_data_detection():
    p = {"segment": "SWIGGY_FOOD", "from_q": "Q2FY26", "to_q": "Q2FY27"}
    a = service.generate("PROFITABILITY_VARIANCE", p, "Test Analyst")
    b = service.generate("PROFITABILITY_VARIANCE", p, "Test Analyst")
    assert b["version"] == a["version"] + 1 and b["supersedes"] == a["report_id"] and b["family_id"] == a["family_id"]
    oid = a["document"]["observation_ids"][0]
    with sqlite3.connect(_get_sqlite_path()) as c:
        old = c.execute("SELECT value FROM metric_observations WHERE observation_id=?", (oid,)).fetchone()[0]
        c.execute("UPDATE metric_observations SET value=value+1 WHERE observation_id=?", (oid,))
    try:
        stale = service.get(a["report_id"])
        assert stale["data_status"] == "SOURCE_DATA_CHANGED"
        assert service.revalidate(a["report_id"])["current_validation"]["status"] == "FAILED_VALIDATION"
    finally:
        with sqlite3.connect(_get_sqlite_path()) as c:
            c.execute("UPDATE metric_observations SET value=? WHERE observation_id=?", (old, oid))
    assert service.get(a["report_id"])["data_status"] == "CURRENT"


def test_api_generation_validation_errors_and_exports():
    assert client.post("/api/v1/research-reports", json={"report_type": "NOPE", "params": {}, "actor": "Test Analyst"}).status_code == 422
    assert client.post("/api/v1/research-reports", json={"report_type": "UNIT_ECONOMICS", "params": {"company": "SWIGGY"}, "actor": "Test Analyst"}).status_code == 422
    assert client.post("/api/v1/research-reports", json={"report_type": "COMPANY_PERFORMANCE", "params": {"company": "SWIGGY", "period": "Q9FY99"}, "actor": "T A"}).status_code == 422
    r = client.post("/api/v1/research-reports", json={"report_type": "MANAGEMENT_COMMITMENTS", "params": {"company": "ETERNAL"}, "actor": "Test Analyst"}).json()["data"]
    h = client.get(f"/api/v1/research-reports/{r['report_id']}/export/html")
    assert h.status_code == 200 and 'counter(page) " of " counter(pages)' in h.text  # printed page numbers
    assert "Validation" in h.text and r["report_id"] in h.text
    c = client.get(f"/api/v1/research-reports/{r['report_id']}/export/csv")
    assert c.status_code == 200 and "Sources" in c.text
    pdf = client.get(f"/api/v1/research-reports/{r['report_id']}/export/pdf")
    assert pdf.status_code in (200, 503)  # 503 only where no headless browser is installed
    if pdf.status_code == 200:
        assert pdf.content[:4] == b"%PDF"
    assert client.get("/api/v1/research-reports/NOPE").status_code == 404
