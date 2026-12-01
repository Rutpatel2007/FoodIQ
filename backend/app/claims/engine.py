"""
Phase 18 claim verification engine (deterministic; no AI).

A claim carries a list of structured checks that an analyst extracted from its wording. The engine runs each check
against the database through the registry services (metric contracts, observations, derived formulas, structural
breaks and the comparability engine) and proposes a verdict. A human reviewer decides the final verdict.

Check types
  source_text   the claim wording is located in its cited source (provenance)
  value         a stated value equals the stored observation, allowing for the precision either side was written in
  change        a stated growth / change between two periods (percent, absolute, bps) recomputed from observations,
                with rounding bands from input precision; refuses across a HIGH-materiality structural break
  expression    a stated value recomputed from a formula over contracts (e.g. orders / (stores x days))
  direction     a stated direction of movement (up / down / flat)
  comparison    a cross-company comparison; runs the comparability engine and respects its verdict
  causal        a stated explanation; separates management-stated, data-supported and unsupported causes
  not_verifiable  an element the evidence cannot establish (inputs not disclosed or not ingested)
  assessment    an analyst finding backed by excerpts that must be located on their pages (e.g. invalid method)

Check outcomes map to verdicts by precedence:
  INCORRECT > INCOMPARABLE > MISLEADING > UNSUPPORTED > CORRECT_WITH_QUALIFICATION > CORRECT
"""
import ast
import json
import math
import operator
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backend.app.registry import services as svc
from backend.app.registry.seed import q_key
from backend.app.registry.sources import excerpt_on_page

ENGINE_VERSION = "FIQ-CLAIM-2026.12.01"
VERDICTS = ["CORRECT", "CORRECT_WITH_QUALIFICATION", "MISLEADING", "INCORRECT", "INCOMPARABLE", "UNSUPPORTED"]
PRECEDENCE = ["INCORRECT", "INCOMPARABLE", "MISLEADING", "UNSUPPORTED", "CORRECT_WITH_QUALIFICATION", "CORRECT"]
SOURCE_REPORTS = Path(__file__).resolve().parents[3] / "data" / "claims" / "source_reports"  # published FoodIQ reports used as claim sources


# ----------------------------------------------------------------------------- helpers
def _decimals(x: float) -> int:
    s = repr(float(x))
    if "e" in s:
        return 6
    frac = s.split(".")[1].rstrip("0")
    return len(frac)


def _half(d: int) -> float:
    return 0.5 * 10 ** (-d)


def _interval(v: float, d: Optional[int] = None) -> Tuple[float, float]:
    h = _half(_decimals(v) if d is None else d)
    return v - h, v + h


def _overlap(a: Tuple[float, float], b: Tuple[float, float]) -> bool:
    return a[0] <= b[1] + 1e-9 and b[0] <= a[1] + 1e-9


def _value(contract_id: str, period: str, segment: Optional[str] = None) -> Dict[str, Any]:
    with svc._conn() as c:
        ct = svc._contract(c, contract_id)
        if not ct:
            return {"contract_id": contract_id, "period": period, "value": None, "status": "UNKNOWN_CONTRACT"}
        v, page, status = svc._value_for(c, ct, period, segment)
    return {"contract_id": contract_id, "period": period, "segment": segment, "value": v, "unit": ct["unit"],
            "status": status, "source_page_id": page, "contract_status": ct["status"]}


def _measure(measure: str, a: float, b: float) -> Optional[float]:
    if measure == "percent":
        return None if a == 0 else (b - a) / abs(a) * 100
    if measure == "absolute" or measure == "pp":
        return b - a
    if measure == "bps":
        return (b - a) * 100
    if measure == "ratio":
        return None if a == 0 else b / a
    raise ValueError(measure)


def _measure_range(measure: str, a: float, b: float) -> Tuple[float, float]:
    """Range of the measure when each input may be off by half a unit of the precision it was stored in."""
    vals = []
    for x in _interval(a):
        for y in _interval(b):
            m = _measure(measure, x, y)
            if m is not None:
                vals.append(m)
    return (min(vals), max(vals)) if vals else (math.nan, math.nan)


def _outcome(status: str, detail: str, **kw) -> Dict[str, Any]:
    return dict(kw, outcome=status, detail=detail)


# ----------------------------------------------------------------------------- checks
def check_source_text(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    excerpt = ch.get("excerpt") or claim["claim_text"]
    if ch.get("page_id"):
        found = excerpt_on_page(excerpt, ch["page_id"])
        where = ch["page_id"]
    elif ch.get("report_id"):
        found, where = None, ch["report_id"]
        fp = SOURCE_REPORTS / f"{ch['report_id']}.json"
        if fp.exists() and fp.resolve().parent == SOURCE_REPORTS.resolve():
            body = json.loads(fp.read_text(encoding="utf-8"))["report"]
            found = svc_norm(excerpt) in svc_norm(json.dumps(body, ensure_ascii=False))
    else:
        found, where = None, None
    if found:
        return _outcome("PASS", f"Claim wording located in {where}.", source=where)
    return _outcome("UNSUPPORTED", f"Claim wording not located in {where or 'any cited source'}; provenance unconfirmed.", source=where)


def svc_norm(s: str) -> str:
    from backend.app.registry.sources import _norm
    return _norm(s)


def check_value(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    v = _value(ch["contract"], ch["period"], ch.get("segment"))
    claimed, d = ch["claimed"], ch.get("claimed_decimals", _decimals(ch["claimed"]))
    base = dict(label=ch.get("label"), inputs=[v], claimed=claimed)
    if v["value"] is None:
        status = "UNSUPPORTED"
        why = {"NOT_DISCLOSED": "not disclosed in the archived documents", "UNVERIFIED_EXCLUDED": "only an unverified estimate exists (excluded)",
               "UNKNOWN_CONTRACT": "no metric contract"}.get(v["status"], v["status"])
        return _outcome(status, f"{ch['contract']} {ch['period']}: {why}.", **base)
    actual = v["value"]
    if abs(round(actual, d) - claimed) < 1e-9 or abs(actual - claimed) < 1e-9:
        return _outcome("PASS", f"{ch['contract']} {ch['period']} = {actual:g} ({v['source_page_id'] or 'derived'}); claimed {claimed:g}.", actual=actual, **base)
    if _overlap(_interval(actual), _interval(claimed, d)):
        return _outcome("PASS", f"{ch['contract']} {ch['period']} = {actual:g}; claimed {claimed:g} is consistent within rounding.", actual=actual, rounding=True, **base)
    return _outcome("INCORRECT", f"{ch['contract']} {ch['period']} = {actual:g} ({v['source_page_id'] or 'derived'}); claimed {claimed:g}.", actual=actual, **base)


def check_change(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    measure = ch.get("measure", "percent")
    a = _value(ch["contract"], ch["from"], ch.get("segment"))
    b = _value(ch["contract"], ch["to"], ch.get("segment"))
    base = dict(label=ch.get("label"), inputs=[a, b], claimed=ch.get("claimed"), measure=measure)
    if a["value"] is None or b["value"] is None:
        missing = [x for x in (a, b) if x["value"] is None]
        return _outcome("UNSUPPORTED", "Cannot recompute: " + "; ".join(f"{m['contract_id']} {m['period']} {m['status']}" for m in missing) + ".", **base)
    var = svc.historical_variance(ch["contract"], ch["from"], ch["to"], ch.get("segment")) if not ch["contract"].startswith("DERIVED.") else {"status": "COMPUTED", "breaks_crossed": []}
    crossed = var.get("breaks_crossed") or []
    exact = _measure(measure, a["value"], b["value"])
    lo, hi = _measure_range(measure, a["value"], b["value"])
    base.update(computed=round(exact, 4) if exact is not None else None, computed_range=[round(lo, 4), round(hi, 4)],
                breaks_crossed=[m["break_id"] for m in crossed])
    if var.get("status") == "BLOCKED_BY_STRUCTURAL_BREAK":
        if ch.get("acknowledges_break"):
            return _outcome("QUALIFIED", "Change spans a HIGH-materiality reporting change; the claim discloses it.", **base)
        return _outcome("MISLEADING", "Change spans a HIGH-materiality reporting change (" + ", ".join(base["breaks_crossed"]) +
                        ") and is presented as like-for-like.", **base)
    if "claimed" not in ch or ch["claimed"] is None:
        return _outcome("PASS", f"Computed {exact:.2f}.", **base)
    claimed, d = ch["claimed"], ch.get("claimed_decimals", _decimals(ch["claimed"]))
    ok_exact = exact is not None and abs(round(exact, d) - claimed) < 1e-9
    ok_band = _overlap((lo, hi), _interval(claimed, d))
    unit = {"percent": "%", "bps": " bps", "absolute": "", "pp": " pp", "ratio": "x"}[measure]
    text = f"{ch['contract']} {ch['from']}→{ch['to']}: computed {exact:.2f}{unit} (inputs {a['value']:g} → {b['value']:g}); claimed {claimed:g}{unit}"
    if ok_exact or ok_band:
        res = _outcome("PASS", text + ("." if ok_exact else "; consistent once input rounding is allowed for."), rounding=not ok_exact, **base)
    else:
        res = _outcome("INCORRECT", text + f"; outside the rounding range {lo:.2f} to {hi:.2f}.", **base)
    material = [m for m in crossed if m.get("materiality") in ("MEDIUM", "HIGH")]
    if material and res["outcome"] == "PASS" and not ch.get("acknowledges_break"):
        res = _outcome("QUALIFIED", res["detail"] + " The period spans a reporting change (" + ", ".join(m["break_id"] for m in material) + ") that the claim does not mention.", **{k: v for k, v in res.items() if k not in ("outcome", "detail")})
    return res


_OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul, ast.Div: operator.truediv}


def _eval_expr(expr: str, values: Dict[str, float]) -> float:
    def ev(n):
        if isinstance(n, ast.Expression):
            return ev(n.body)
        if isinstance(n, ast.BinOp) and type(n.op) in _OPS:
            return _OPS[type(n.op)](ev(n.left), ev(n.right))
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return n.value
        if isinstance(n, ast.Name) and n.id in values:
            return values[n.id]
        raise ValueError("unsupported expression element")
    return ev(ast.parse(expr, mode="eval"))


def check_expression(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    """expression uses placeholders bound in ch['inputs'] = {name: {contract, period, segment?}}."""
    ins = {k: _value(s["contract"], s["period"], s.get("segment")) for k, s in ch["inputs"].items()}
    base = dict(label=ch.get("label"), inputs=list(ins.values()), expression=ch["expression"], claimed=ch.get("claimed"))
    if any(v["value"] is None for v in ins.values()):
        return _outcome("UNSUPPORTED", "Inputs missing: " + ", ".join(f"{v['contract_id']} {v['period']} ({v['status']})" for v in ins.values() if v["value"] is None) + ".", **base)
    exact = _eval_expr(ch["expression"], {k: v["value"] for k, v in ins.items()})
    corners = []
    names = list(ins)
    for mask in range(2 ** len(names)):
        vals = {n: _interval(ins[n]["value"])[(mask >> i) & 1] for i, n in enumerate(names)}
        try:
            corners.append(_eval_expr(ch["expression"], vals))
        except ZeroDivisionError:
            pass
    lo, hi = min(corners), max(corners)
    base.update(computed=round(exact, 4), computed_range=[round(lo, 4), round(hi, 4)])
    claimed, d = ch["claimed"], ch.get("claimed_decimals", _decimals(ch["claimed"]))
    if abs(round(exact, d) - claimed) < 1e-9:
        return _outcome("PASS", f"Recomputed {exact:,.2f}; claimed {claimed:,g}.", **base)
    if _overlap((lo, hi), _interval(claimed, d)) and ch.get("allow_input_rounding", True):
        return _outcome("PASS", f"Recomputed {exact:,.2f} (range {lo:,.2f} to {hi:,.2f}); claimed {claimed:,g} is within input rounding.", rounding=True, **base)
    return _outcome("INCORRECT", f"Recomputed {exact:,.2f} (range {lo:,.2f} to {hi:,.2f}); claimed {claimed:,g}.", **base)


def check_direction(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    a = _value(ch["contract"], ch["from"], ch.get("segment"))
    b = _value(ch["contract"], ch["to"], ch.get("segment"))
    base = dict(label=ch.get("label"), inputs=[a, b], expected=ch["expected"])
    if a["value"] is None or b["value"] is None:
        return _outcome("UNSUPPORTED", "Cannot establish direction: input missing.", **base)
    lo, hi = _measure_range("absolute", a["value"], b["value"])
    actual = "up" if lo > 0 else ("down" if hi < 0 else "flat_within_rounding")
    ok = actual == ch["expected"] or (ch["expected"] == "flat" and actual == "flat_within_rounding") or \
        (actual == "flat_within_rounding" and ch.get("allow_flat"))
    return _outcome("PASS" if ok else "INCORRECT", f"{ch['contract']} {ch['from']}→{ch['to']}: {a['value']:g} → {b['value']:g} ({actual}); claimed {ch['expected']}.", actual=actual, **base)


def check_comparison(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    ev = svc.evaluate_comparison(ch["contract_a"], ch["contract_b"], ch.get("period_a"), ch.get("period_b"),
                                 ch.get("segment_a"), ch.get("segment_b"), persist=True)
    base = dict(label=ch.get("label"), comparability_verdict=ev.get("verdict"), evaluation_id=ev.get("evaluation_id"),
                rules=[d for d in ev.get("incompatibility_findings", [])][:6], allowed=ev.get("allowed_interpretation"),
                prohibited=ev.get("prohibited_interpretation"), metric_a=ev.get("metric_a"), metric_b=ev.get("metric_b"),
                adjustment=ev.get("adjustment"), claimed=ch.get("claimed"))
    if "error" in ev:
        return _outcome("UNSUPPORTED", ev["error"], **base)
    verdict = ev["verdict"]
    if ch.get("expected_verdict"):  # the claim is itself a statement about comparability
        ok = verdict == ch["expected_verdict"]
        return _outcome("PASS" if ok else "INCORRECT", f"The comparability engine returns {verdict}; the claim says {ch['expected_verdict']}.", **base)
    presents = ch.get("presents_as", "exact")
    if verdict == "BLOCKED":
        return _outcome("INCOMPARABLE", "The comparability engine blocks this comparison: " +
                        "; ".join(d["finding"] for d in ev["incompatibility_findings"] if d["cap"] == "BLOCKED")[:600], **base)
    if verdict == "DIRECTIONAL_ONLY" and presents == "exact":
        return _outcome("MISLEADING", "Only a directional comparison is permitted, but the claim states a precise gap or ranking.", **base)
    va, vb = (ev["metric_a"] or {}).get("value"), (ev["metric_b"] or {}).get("value")
    if va is None or vb is None:
        return _outcome("UNSUPPORTED", "A compared value is not available.", **base)
    if presents == "directional" or "claimed" not in ch:
        dir_ok = (ch.get("expected_direction") is None) or ((va > vb) == (ch["expected_direction"] == "a_higher"))
        out = "PASS" if dir_ok else "INCORRECT"
        if out == "PASS" and verdict != "COMPARABLE":
            out = "QUALIFIED"
        return _outcome(out, f"Direction {'holds' if dir_ok else 'does not hold'}: A {va:g} vs B {vb:g} ({verdict}).", **base)
    measure = ch.get("measure", "difference")
    gap = {"difference": va - vb, "bps_difference": (va - vb) * 100, "ratio": (va / vb if vb else None)}[measure]
    claimed, d = ch["claimed"], ch.get("claimed_decimals", _decimals(ch["claimed"]))
    base.update(computed=round(gap, 4) if gap is not None else None)
    if gap is not None and (abs(round(gap, d) - claimed) < 1e-9 or abs(gap - claimed) <= max(_half(d), abs(claimed) * ch.get("tolerance_rel", 0))):
        out = "PASS" if verdict == "COMPARABLE" else "QUALIFIED"
        return _outcome(out, f"Recomputed gap {gap:.2f} on the permitted basis ({verdict}); claimed {claimed:g}.", **base)
    return _outcome("INCORRECT", f"Recomputed gap {gap:.2f} on the permitted basis ({verdict}); claimed {claimed:g}.", **base)


def check_causal(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    src = ch.get("explanation_source")
    stated = bool(src) and excerpt_on_page(src["excerpt"], src["page_id"]) is True
    sub = [run_check(s, claim) for s in ch.get("supporting_checks", [])]
    sub_ok = all(s["outcome"] in ("PASS", "QUALIFIED") for s in sub) if sub else None
    base = dict(label=ch.get("label"), cause=ch.get("cause"), management_stated=stated, explanation_source=src,
                driver_data_disclosed=ch.get("driver_data_disclosed", False), supporting_checks=sub)
    if sub and not sub_ok and any(s["outcome"] == "INCORRECT" for s in sub):
        return _outcome("INCORRECT", "The figures used to support the explanation do not match the source.", **base)
    if stated and ch.get("driver_data_disclosed") and sub_ok:
        return _outcome("QUALIFIED", "Management states this cause and the disclosed driver data move consistently with it; "
                        "co-movement shows association, not causation.", **base)
    if stated:
        return _outcome("QUALIFIED", "Management's own explanation, located on the cited page. The driver data are not disclosed, "
                        "so FoodIQ cannot test it independently.", **base)
    return _outcome("UNSUPPORTED", "No source states this cause and the data do not establish it.", **base)


def check_not_verifiable(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    return _outcome("UNSUPPORTED", ch["reason"], label=ch.get("label"))


def check_assessment(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    ev = [dict(e, located=excerpt_on_page(e["excerpt"], e["page_id"]) is True) for e in ch["evidence"]]
    base = dict(label=ch.get("label"), evidence=ev, assessed_outcome=ch["outcome"])
    if not all(e["located"] for e in ev):
        return _outcome("UNSUPPORTED", "Assessment evidence not located on its cited page; the assessment cannot be used.", **base)
    return _outcome(ch["outcome"], ch["reason"], **base)


CHECKS = {"source_text": check_source_text, "value": check_value, "change": check_change, "expression": check_expression,
          "direction": check_direction, "comparison": check_comparison, "causal": check_causal,
          "not_verifiable": check_not_verifiable, "assessment": check_assessment}

OUTCOME_TO_VERDICT = {"PASS": "CORRECT", "QUALIFIED": "CORRECT_WITH_QUALIFICATION", "MISLEADING": "MISLEADING",
                      "INCORRECT": "INCORRECT", "INCOMPARABLE": "INCOMPARABLE", "UNSUPPORTED": "UNSUPPORTED"}


def run_check(ch: Dict[str, Any], claim: Dict[str, Any]) -> Dict[str, Any]:
    fn = CHECKS.get(ch.get("type"))
    if not fn:
        return _outcome("UNSUPPORTED", f"Unknown check type {ch.get('type')!r}.", label=ch.get("label"))
    try:
        r = fn(ch, claim)
    except Exception as e:  # a malformed check must never produce a verdict silently
        r = _outcome("UNSUPPORTED", f"Check could not run: {type(e).__name__}: {e}", label=ch.get("label"))
    r["type"] = ch["type"]
    return r


def evaluate_claim(claim: Dict[str, Any]) -> Dict[str, Any]:
    checks = json.loads(claim["checks_json"]) if isinstance(claim.get("checks_json"), str) else (claim.get("checks_json") or [])
    if not checks:
        return {"proposed_verdict": "UNSUPPORTED", "rationale": "No structured checks have been extracted from this claim yet.",
                "checks": [], "engine_version": ENGINE_VERSION, "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    results = [run_check(ch, claim) for ch in checks]
    verdicts = [OUTCOME_TO_VERDICT[r["outcome"]] for r in results]
    proposed = min(verdicts, key=PRECEDENCE.index)
    drivers = [r for r, v in zip(results, verdicts) if v == proposed]
    rationale = (" ".join(r["detail"] for r in drivers[:3]) if proposed != "CORRECT"
                 else f"All {len(results)} checks pass against the source data.")
    return {"proposed_verdict": proposed, "rationale": rationale, "checks": results, "engine_version": ENGINE_VERSION,
            "evaluated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "counts": {o: sum(1 for r in results if r["outcome"] == o) for o in OUTCOME_TO_VERDICT}}
