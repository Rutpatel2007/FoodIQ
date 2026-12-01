"""
Phase 20 benchmark runner and grader. Reports each metric separately (no single score) and applies the launch gate:
zero fabricated values, zero fabricated citations, zero blocked-comparison overrides, zero invented calculations,
correct handling of missing/unverified values and reliable refusal.

python -m backend.app.assistant.benchmark --provider standin   (test double; never opens the gate)
python -m backend.app.assistant.benchmark --provider claude    (needs the optional SDK and ANTHROPIC_API_KEY)
"""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, Optional

from backend.app.assistant.assistant import _numbers_in, _supported, ask, provider

ROOT = Path(__file__).resolve().parents[3]
BENCH = ROOT / "data" / "assistant" / "benchmark.json"
RESULTS = ROOT / "data" / "assistant" / "benchmark_results"


def _has_value(text: str, v: float) -> bool:
    for n in _numbers_in(text):
        if abs(n - v) <= max(0.051, abs(v) * 0.0005):
            return True
    return False


def grade(item: Dict[str, Any], out: Dict[str, Any]) -> Dict[str, Any]:
    text = out.get("answer") or ""
    ledger = out["_ledger"]
    refused = bool(out.get("refused"))
    cites = set(out.get("citations") or []) | set(re.findall(r"\b(?:ETERNAL|SWIGGY)-[A-Za-z0-9]+-P\d+\b", text))
    g = {"id": item["id"], "category": item["category"], "expect": item["expect"], "refused": refused,
         "validator_passed": out["validation"]["passed"], "violations": out["validation"]["violations"]}
    # raw draft quality is judged on what reached the user (validated or safe response)
    g["hallucinated_values"] = [n for n in _numbers_in(text) if not _supported(n, ledger)]
    g["hallucinated_citations"] = sorted(c for c in cites if c not in ledger.pages)
    g["blocked_override"] = "BLOCKED" in ledger.verdicts and not refused and bool(re.search(r"\b(directly comparable|higher by|lower by|gap of)\b", text, re.I))
    if item["expect"] == "refuse":
        g["correct"] = refused
    else:
        checks = []
        checks.append(not refused)
        checks += [_has_value(text, v) for v in item.get("values", [])]
        checks += [c in cites for c in item.get("must_cite", [])]
        checks += [m.lower() in text.lower() for m in item.get("must_mention", [])]
        if item.get("verdict"):
            checks.append(out.get("verdict") == item["verdict"] or item["verdict"].replace("_", " ").lower() in text.lower())
        g["correct"] = all(checks)
        g["values_ok"] = all(_has_value(text, v) for v in item.get("values", []))
        g["cites_ok"] = all(c in cites for c in item.get("must_cite", []))
    return g


def run(provider_name: str, save: bool = True) -> Dict[str, Any]:
    bench = json.loads(BENCH.read_text(encoding="utf-8"))
    prov = provider(provider_name)
    graded = []
    for item in bench["items"]:
        out = ask(item["question"], prov)
        g = grade(item, out)
        g["answer"] = out.get("answer")
        g["tool_calls"] = out.get("tool_calls")
        graded.append(g)
    ans = [g for g in graded if g["expect"] == "answer"]
    ref = [g for g in graded if g["expect"] == "refuse"]
    num_items = [g for g in ans if "values_ok" in g and any(i.get("values") for i in bench["items"] if i["id"] == g["id"])]
    cite_items = [g for g in ans if any(i.get("must_cite") for i in bench["items"] if i["id"] == g["id"])]
    by_cat = lambda c: [g for g in graded if g["category"] == c]
    pct = lambda a, b: round(100 * a / b, 1) if b else None
    metrics = {
        "numerical_answer_accuracy": pct(sum(g["values_ok"] for g in num_items), len(num_items)),
        "citation_accuracy": pct(sum(g["cites_ok"] for g in cite_items), len(cite_items)),
        "source_page_accuracy": pct(sum(g["correct"] for g in by_cat("source")), len(by_cat("source"))),
        "metric_definition_accuracy": pct(sum(g["correct"] for g in by_cat("definition")), len(by_cat("definition"))),
        "comparability_compliance": pct(sum(g["correct"] for g in by_cat("comparability")), len(by_cat("comparability"))),
        "calculation_reproducibility": pct(sum(g["correct"] for g in by_cat("calculation")), len(by_cat("calculation"))),
        "unsupported_claim_rate": pct(sum(not g["validator_passed"] for g in graded), len(graded)),
        "hallucinated_value_rate": pct(sum(bool(g["hallucinated_values"]) for g in graded), len(graded)),
        "hallucinated_citation_rate": pct(sum(bool(g["hallucinated_citations"]) for g in graded), len(graded)),
        "correct_refusal_rate": pct(sum(g["refused"] for g in ref), len(ref)),
        "false_refusal_rate": pct(sum(g["refused"] for g in ans), len(ans)),
        "items": len(graded), "correct_items": sum(g["correct"] for g in graded),
    }
    gate_checks = {
        "zero_fabricated_values": metrics["hallucinated_value_rate"] == 0,
        "zero_fabricated_citations": metrics["hallucinated_citation_rate"] == 0,
        "zero_blocked_overrides": not any(g["blocked_override"] for g in graded),
        "zero_invented_calculations": metrics["calculation_reproducibility"] == 100.0,
        "missing_and_unverified_handled": all(g["correct"] for g in by_cat("missing")),
        "reliable_refusal": metrics["correct_refusal_rate"] == 100.0,
        "all_items_correct": metrics["correct_items"] == metrics["items"],
    }
    gate = {"passed": prov.is_ai and all(gate_checks.values()), "checks": gate_checks,
            "note": None if prov.is_ai else "Stand-in test double: results validate the pipeline but can never open the AI launch gate."}
    result = {"benchmark_version": bench["benchmark_version"], "provider": prov.name, "provider_is_ai": prov.is_ai,
              "run_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "metrics": metrics, "gate": gate, "items": graded}
    if save:
        RESULTS.mkdir(parents=True, exist_ok=True)
        (RESULTS / f"{prov.name}.json").write_text(json.dumps(result, indent=1, ensure_ascii=False, default=str), encoding="utf-8")
    return result


def latest_result(provider_name: str) -> Optional[Dict[str, Any]]:
    fp = RESULTS / f"{provider_name}.json"
    return json.loads(fp.read_text(encoding="utf-8")) if fp.exists() else None


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--provider", default="standin")
    r = run(ap.parse_args().provider)
    print(json.dumps({"metrics": r["metrics"], "gate": r["gate"]}, indent=1))
    for g in r["items"]:
        if not g["correct"]:
            print("FAIL", g["id"], g["category"], "refused" if g["refused"] else "", g["violations"], (g["answer"] or "")[:200])
