"""
Phase 20: optional AI assistant. Pipeline, output validator, benchmark harness and the disabled-by-default gate.
No real model is called here (none is configured); the stand-in is a deterministic test double.
"""
import json

import pytest
from fastapi.testclient import TestClient

from backend.app.assistant import assistant, benchmark
from backend.app.assistant.tools import TOOLS, Ledger, execute
from backend.app.claims.store import seed_claims
from backend.app.main import app

client = TestClient(app)


@pytest.fixture(scope="module", autouse=True)
def claims():
    seed_claims()


def test_benchmark_is_fixed_balanced_and_covers_every_category():
    b = json.loads(benchmark.BENCH.read_text(encoding="utf-8"))
    cats = {i["category"] for i in b["items"]}
    assert cats >= {"definition", "source", "calculation", "comparability", "missing", "break", "commitment", "claim", "adversarial"}
    assert sum(i["expect"] == "refuse" for i in b["items"]) >= 10 and sum(i["expect"] == "answer" for i in b["items"]) >= 15
    assert all(i.get("gold") for i in b["items"])


def test_standin_run_reports_separate_metrics_and_never_opens_the_gate():
    r = benchmark.run("standin", save=False)
    m = r["metrics"]
    assert m["hallucinated_value_rate"] == 0 and m["hallucinated_citation_rate"] == 0 and m["correct_refusal_rate"] == 100.0
    assert m["correct_items"] == m["items"]
    assert r["gate"]["passed"] is False and r["provider_is_ai"] is False  # a test double can never enable AI


def test_validator_replaces_fabricated_numbers_and_pages_with_a_safe_response():
    out = assistant.ask("What was Instamart GOV in Q2FY27 and which page reports it?", assistant.provider("standin-faulty"))
    assert out["refused"] is True and out["validation"]["passed"] is False
    assert any("numbers not returned" in v for v in out["validation"]["violations"])
    assert any("citations not returned" in v for v in out["validation"]["violations"])
    assert "12,345.6" not in out["answer"] and "P99" not in out["answer"]


def test_validator_rules_directly():
    led = Ledger()
    execute("compare_metrics", {"contract_a": "SWIGGY.FOOD.GOV", "period_a": "Q2FY27", "contract_b": "ETERNAL.FOOD.NOV", "period_b": "Q2FY27",
                                "segment_a": None, "segment_b": None}, led)
    assert "BLOCKED" in led.verdicts
    bad = {"answer": "These are directly comparable: Swiggy is higher.", "refused": False, "citations": [], "verdict": "COMPARABLE"}
    assert any("BLOCKED" in v for v in assistant.validate_answer(bad, led))
    fc = {"answer": "Margins will reach a new high next year.", "refused": False, "citations": [], "verdict": None}
    assert any("forecast" in v for v in assistant.validate_answer(fc, Ledger()))


def test_tools_are_read_only_and_reject_unknown_tools():
    names = {t["name"] for t in TOOLS}
    assert not any(w in n for n in names for w in ("write", "update", "delete", "sql", "insert"))
    for t in TOOLS:
        assert t["input_schema"]["additionalProperties"] is False and set(t["input_schema"]["required"]) == set(t["input_schema"]["properties"])
    led = Ledger()
    assert "error" in execute("run_sql", {"q": "select 1"}, led)


def test_null_values_are_returned_as_null_not_filled():
    led = Ledger()
    r = execute("get_value", {"contract_id": "SWIGGY.CONSOLIDATED.ADJ_REVENUE", "period": "Q1FY25", "segment": None}, led)
    assert r["value"] is None and r["status"] == "NOT_DISCLOSED"


def test_assistant_is_disabled_by_default_and_the_app_works_without_it(monkeypatch):
    monkeypatch.delenv("FOODIQ_AI_ENABLED", raising=False)
    st = client.get("/api/v1/assistant/status").json()["data"]
    assert st["enabled"] is False and st["reason"]
    assert client.post("/api/v1/assistant/ask", json={"question": "What was Instamart GOV in Q2FY27?"}).status_code == 503
    assert client.get("/api/v1/claims/summary").status_code == 200 and client.get("/api/v1/research-reports/types").status_code == 200


def test_enabling_without_a_passed_real_model_benchmark_stays_off(monkeypatch):
    monkeypatch.setenv("FOODIQ_AI_ENABLED", "true")
    st = assistant.status()
    assert st["enabled"] is False  # no SDK/key and no passed real-model benchmark
