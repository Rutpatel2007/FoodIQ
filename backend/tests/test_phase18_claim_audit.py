"""
Phase 18: published claim audit. Unit tests for the engine, integration tests for the register and the API,
and the human-review workflow end to end.
"""
import json
import sqlite3

import pytest
from fastapi.testclient import TestClient

from backend.app.analytics.repository import _get_sqlite_path
from backend.app.claims import store
from backend.app.claims.engine import evaluate_claim
from backend.app.main import app

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def seeded():
    store.seed_claims()


def claim(cid):
    return store.get_claim(cid)


# ---------------------------------------------------------------- register and sample
def test_sample_is_real_sized_and_wording_is_preserved_and_located():
    rows = store.list_claims()
    seed = json.load(open(store.SEED_FILE, encoding="utf-8"))["claims"]
    assert 20 <= len(seed) <= 35
    for s in seed:
        c = claim(s["claim_id"])
        assert c["claim_text"] == s["claim_text"]  # byte-for-byte original wording
        prov = [r for r in c["evaluation_json"]["checks"] if r["type"] == "source_text"]
        assert prov and prov[0]["outcome"] == "PASS", s["claim_id"]  # located in its cited source
    assert {r["claim_source_type"] for r in rows} >= {"COMPANY_DISCLOSURE", "FOODIQ_REPORT"}


def test_every_claim_has_an_evidence_backed_proposal_and_no_failed_checks():
    for r in store.list_claims():
        c = claim(r["claim_id"])
        assert c["proposed_verdict"] and c["evaluation_json"]["checks"]
        assert not any("could not run" in x["detail"] for x in c["evaluation_json"]["checks"]), r["claim_id"]


@pytest.mark.parametrize("cid,expected", [
    ("CLM-SW-001", "CORRECT"),                      # numerical, exact
    ("CLM-SW-002", "CORRECT"),                      # bps change consistent only once input rounding is allowed for
    ("CLM-SW-004", "UNSUPPORTED"),                  # NOV YoY needs an undisclosed base
    ("CLM-ET-007", "CORRECT_WITH_QUALIFICATION"),   # causal: management-stated, association only
    ("CLM-FQ-001", "INCORRECT"),                    # comparative gap wrong on the permitted basis
    ("CLM-FQ-002", "INCOMPARABLE"),                 # comparison the engine blocks
    ("CLM-FQ-004", "MISLEADING"),                   # invalid method (consolidated LFL vs segment growth)
    ("CLM-FQ-010", "CORRECT"),                      # a statement about comparability, confirmed by the engine
])
def test_proposed_verdicts(cid, expected):
    assert claim(cid)["proposed_verdict"] == expected


def test_rounding_band_is_reported_not_hidden():
    checks = claim("CLM-SW-002")["evaluation_json"]["checks"]
    yoy = next(r for r in checks if r.get("label") == "YoY change")
    assert yoy["outcome"] == "PASS" and yoy["rounding"] is True and yoy["computed"] == pytest.approx(100.0)


def test_comparative_claims_go_through_the_comparability_engine():
    with sqlite3.connect(_get_sqlite_path()) as c:
        logged = {r[0] for r in c.execute("SELECT evaluation_id FROM comparability_evaluations")}
    for r in store.list_claims(claim_type="COMPARATIVE"):
        checks = claim(r["claim_id"])["evaluation_json"]["checks"]
        comps = [x for x in checks if x["type"] == "comparison"]
        # a comparative claim either runs the engine or states why no comparable measure exists
        assert comps or any(x["type"] == "not_verifiable" for x in checks), r["claim_id"]
        for x in comps:
            assert x["comparability_verdict"] in ("COMPARABLE", "COMPARABLE_AFTER_ADJUSTMENT", "DIRECTIONAL_ONLY", "BLOCKED")
            assert x["evaluation_id"] in logged


def test_blocked_comparison_cannot_pass_even_if_the_number_matches():
    c = {"claim_id": "X", "claim_text": "t", "checks_json": json.dumps([
        {"type": "comparison", "contract_a": "SWIGGY.FOOD.CM_PCT", "period_a": "Q2FY27", "contract_b": "ETERNAL.FOOD.ADJ_EBITDA",
         "period_b": "Q2FY27", "measure": "difference", "claimed": 7.7 - 627}])}
    assert evaluate_claim(c)["proposed_verdict"] == "INCOMPARABLE"


def test_causal_claims_are_never_plain_correct():
    for r in store.list_claims(claim_type="CAUSAL"):
        assert claim(r["claim_id"])["proposed_verdict"] != "CORRECT"


def test_growth_across_a_high_break_is_misleading_unless_disclosed():
    base = {"type": "change", "contract": "ETERNAL.QC.ADJ_REVENUE", "from": "Q1FY26", "to": "Q2FY26", "measure": "percent", "claimed": 312.1}
    plain = evaluate_claim({"claim_id": "X", "claim_text": "t", "checks_json": json.dumps([base])})
    told = evaluate_claim({"claim_id": "X", "claim_text": "t", "checks_json": json.dumps([dict(base, acknowledges_break=True)])})
    assert plain["proposed_verdict"] == "MISLEADING" and told["proposed_verdict"] == "CORRECT_WITH_QUALIFICATION"


def test_missing_value_is_unsupported_not_zero():
    r = evaluate_claim({"claim_id": "X", "claim_text": "t", "checks_json": json.dumps([
        {"type": "value", "contract": "ETERNAL.FOOD.GOV", "period": "Q2FY27", "claimed": 0}])})
    assert r["proposed_verdict"] == "UNSUPPORTED"


# ---------------------------------------------------------------- API and human review
def test_api_lists_filters_and_summarises_with_denominators():
    s = client.get("/api/v1/claims/summary").json()["data"]
    assert s["proposed_denominator"] == s["total_claims"] == sum(s["proposed_verdicts"].values())
    assert s["final_denominator"] == s["reviewed"] == sum(s["final_verdicts"].values())
    inc = client.get("/api/v1/claims", params={"verdict": "INCORRECT", "company": "SWIGGY"}).json()["data"]
    assert inc and all(c["company"] == "SWIGGY" for c in inc)
    assert client.get("/api/v1/claims/NOPE").status_code == 404


def test_review_requires_a_named_human_and_a_reason_to_override():
    cid = "CLM-SW-003"
    with pytest.raises(store.ClaimError):  # system and AI actors can never finalise a verdict
        store.review(cid, "AI assistant", "APPROVE")
    assert client.post(f"/api/v1/claims/{cid}/review", json={"action": "OVERRIDE", "final_verdict": "INCORRECT"}).status_code == 422
    before = len(claim(cid)["history"])
    # the reviewer named in the body is ignored: the signed-in user is recorded (2026-12-02)
    r = client.post(f"/api/v1/claims/{cid}/review", json={"reviewer": "AI assistant", "action": "APPROVE", "reason": "Checked both pages"}).json()["data"]
    assert r["reviewer_status"] == "REVIEWED" and r["final_verdict"] == r["proposed_verdict"]
    h = r["history"][-1]
    assert len(r["history"]) == before + 1 and h["actor"] == "Test Administrator (test-admin)" and h["actor_type"] == "HUMAN" and h["action"] == "APPROVE"
    assert h["evidence_refs"]  # evidence references recorded with the decision


def test_override_and_history_are_retained():
    cid = "CLM-FQ-008"
    r = client.post(f"/api/v1/claims/{cid}/review", json={"reviewer": "Analyst Two", "action": "OVERRIDE", "final_verdict": "CORRECT_WITH_QUALIFICATION",
                                                         "reason": "Store-day measure uses period-end stores", "correction": "Derived with period-end stores."}).json()["data"]
    assert r["final_verdict"] == "CORRECT_WITH_QUALIFICATION" and r["correction"] == "Derived with period-end stores."
    assert r["history"][-1]["actor"] == "Test Administrator (test-admin)"
    assert r["history"][-1]["changes"].startswith("Verdict changed from proposed CORRECT")
    r2 = client.post(f"/api/v1/claims/{cid}/evaluate").json()["data"]  # same evidence: the reviewed verdict stands
    assert r2["reviewer_status"] == "REVIEWED" and r2["history"][-1]["actor_type"] == "SYSTEM"


def test_entering_a_claim_preserves_wording_and_runs_checks():
    text = "Instamart GOV grew 31.4% YoY  to INR 9,230 Cr."  # double space kept
    r = client.post("/api/v1/claims", json={"claim_text": text, "claim_source": "Test note", "company": "SWIGGY", "claim_type": "NUMERICAL",
                                           "submitted_by": "Analyst Three", "checks_json": [
                                               {"type": "change", "contract": "SWIGGY.QC.GOV", "from": "Q2FY26", "to": "Q2FY27", "measure": "percent", "claimed": 31.4}]}).json()["data"]
    assert r["claim_text"] == text and r["proposed_verdict"] == "CORRECT" and r["reviewer_status"] == "AWAITING_REVIEW" and r["final_verdict"] is None
    bare = client.post("/api/v1/claims", json={"claim_text": "Blinkit is the market leader.", "claim_source": "Test", "company": "ETERNAL",
                                              "claim_type": "QUALITATIVE", "submitted_by": "Analyst Three"}).json()["data"]
    assert bare["proposed_verdict"] == "UNSUPPORTED"
