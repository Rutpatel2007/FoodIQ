"""
Idempotent seeding of the Phase 12-17 reference tables from curated, source-cited specs.

Called by alembic revision p12a_research_registry and by the ingestion runner (so a freshly built database gets
the same records). Curated rows are replaced on each run; comparability_evaluations (history) are never touched.
"""
import csv
import json
import re
import sqlite3
from pathlib import Path
from typing import Dict, List, Optional

from backend.app.registry.contract_specs import REPORTED, DERIVED, VERSIONS
from backend.app.registry.curated_records import BREAKS, COMMITMENTS
from backend.app.registry.sources import excerpt_on_page

QUARTERS = ["Q1FY25", "Q2FY25", "Q3FY25", "Q4FY25", "Q1FY26", "Q2FY26", "Q3FY26", "Q4FY26", "Q1FY27", "Q2FY27"]


def q_key(q: str):
    m = re.match(r"Q(\d)FY(\d+)", q or "")
    return (int(m.group(2)), int(m.group(1))) if m else (99, 9)


def _page_ok(conn, page_id: Optional[str]) -> Optional[str]:
    if not page_id:
        return None
    return page_id if conn.execute("SELECT 1 FROM source_pages WHERE page_id=?", (page_id,)).fetchone() else None


def seed_contracts(conn: sqlite3.Connection) -> int:
    dictionary = {r[0]: r[1] for r in conn.execute("SELECT metric_id, native_term FROM metric_definitions")}
    rows = []
    for (cid, comp, seg, obs_mid, name, cat, unit, cur, num, den, definition, page, status, notes, basis) in REPORTED:
        src_def = None
        if definition and definition in dictionary:
            src_def, definition = definition, dictionary[definition]
        span = conn.execute(
            "SELECT MIN(fiscal_year||fiscal_quarter), MAX(fiscal_year||fiscal_quarter), COUNT(*) FROM metric_observations "
            "WHERE metric_id=? AND segment_id=?", (obs_mid, seg)).fetchone() if obs_mid else (None, None, 0)
        to_q = lambda fyq: f"{fyq[4:]}{fyq[:4]}" if fyq else None
        rows.append(dict(contract_id=cid, canonical_key=cid.lower().replace(".", "_"), company_id=comp, segment_id=seg,
                         observation_metric_id=obs_mid, metric_name=name, metric_category=cat, unit=unit, currency=cur,
                         numerator=num, denominator=den, formula=None, definition=definition, inclusion_rules=None, exclusion_rules=None,
                         reporting_frequency="QUARTERLY", reporting_basis=basis, source_page_id=_page_ok(conn, page),
                         source_note=(f"definition text from metric_definitions['{src_def}']" if src_def else None),
                         valid_from=to_q(span[0]), valid_to=(to_q(span[1]) if status == "DISCONTINUED" else None),
                         definition_version=max([v[1] for v in VERSIONS if v[0] == cid], default=1), status=status,
                         comparability_notes=notes, input_contracts=None, rounding_rule="As reported", missing_input_behaviour="NULL (not disclosed)",
                         validation_rules=None))
    for (cid, comp, seg, name, cat, unit, num, den, formula, inputs, rounding, missing, validation, notes) in DERIVED:
        rows.append(dict(contract_id=cid, canonical_key=cid.lower().replace(".", "_"), company_id=comp, segment_id=seg,
                         observation_metric_id=None, metric_name=name, metric_category=cat, unit=unit, currency=None,
                         numerator=num, denominator=den, formula=formula, definition=f"Derived by FoodIQ: {formula}",
                         inclusion_rules=None, exclusion_rules=None, reporting_frequency="QUARTERLY", reporting_basis="DERIVED",
                         source_page_id=None, source_note="Derived; inputs carry their own source pages",
                         valid_from="Q1FY25", valid_to=None, definition_version=1, status="ACTIVE", comparability_notes=notes,
                         input_contracts=json.dumps(inputs), rounding_rule=rounding, missing_input_behaviour=missing, validation_rules=validation))
    cols = list(rows[0].keys())
    conn.executemany(f"INSERT OR REPLACE INTO metric_contracts ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})", rows)

    # Versions: v1 for every contract without curated versions, curated versions otherwise
    conn.execute("DELETE FROM metric_contract_versions")
    curated = {v[0] for v in VERSIONS}
    vrows = []
    for r in rows:
        if r["contract_id"] in curated:
            continue
        vrows.append(dict(version_id=f"{r['contract_id']}#v1", contract_id=r["contract_id"], version=1, valid_from=r["valid_from"],
                          valid_to=r["valid_to"], definition=r["definition"], numerator=r["numerator"], denominator=r["denominator"],
                          change_reason="Initial registered definition", break_id=None, source_page_id=r["source_page_id"], status=r["status"]))
    for (cid, ver, vf, vt, definition, reason, break_id, page, status) in VERSIONS:
        vrows.append(dict(version_id=f"{cid}#v{ver}", contract_id=cid, version=ver, valid_from=vf, valid_to=vt, definition=definition,
                          numerator=None, denominator=None, change_reason=reason, break_id=break_id, source_page_id=_page_ok(conn, page), status=status))
    vcols = list(vrows[0].keys())
    conn.executemany(f"INSERT INTO metric_contract_versions ({', '.join(vcols)}) VALUES ({', '.join(':' + c for c in vcols)})", vrows)
    return len(rows)


def seed_breaks(conn: sqlite3.Connection) -> int:
    conn.execute("DELETE FROM structural_breaks")
    n = 0
    for b in BREAKS:
        found = excerpt_on_page(b["evidence_excerpt"], b["evidence_page_id"])
        row = dict(b)
        row["affected_contracts"] = json.dumps(b["affected_contracts"])
        row["affected_periods"] = json.dumps(b["affected_periods"])
        row["evidence_page_id"] = _page_ok(conn, b["evidence_page_id"])
        if found is not True:
            row["verification_status"] = "ANALYST_REVIEWED"  # never claim source-verified unless the excerpt is on the page
        cols = list(row.keys())
        conn.execute(f"INSERT INTO structural_breaks ({', '.join(cols)}) VALUES ({', '.join(':' + c for c in cols)})", row)
        n += 1
    n += _detect_candidates(conn)
    return n


CANDIDATE_REVIEWS = Path(__file__).resolve().parents[3] / "data" / "source_evidence" / "break_candidate_reviews.csv"
REVIEW_STATUSES = {"LINKED_TO_VERIFIED_BREAK", "REJECTED_CANDIDATE", "REQUIRES_FURTHER_EVIDENCE", "UNRESOLVED"}


def _candidate_reviews() -> Dict[str, Dict[str, str]]:
    """Analyst reviews of automated candidates (Milestone 1). A review only applies when its excerpt is on its page."""
    if not CANDIDATE_REVIEWS.exists():
        return {}
    with open(CANDIDATE_REVIEWS, encoding="utf-8") as f:
        return {r["candidate_id"]: r for r in csv.DictReader(f)}


def _apply_review(conn: sqlite3.Connection, break_id: str, review: Optional[Dict[str, str]]) -> None:
    if not review or review["review_status"] not in REVIEW_STATUSES:
        return
    if excerpt_on_page(review["evidence_excerpt"], review["evidence_page_id"]) is not True:
        return  # evidence not located: the row stays an unreviewed CANDIDATE
    linked = review.get("linked_break_id") or None
    if linked and not conn.execute("SELECT 1 FROM structural_breaks WHERE break_id=? AND detection_method='CURATED'", (linked,)).fetchone():
        return
    note = (f"Reviewed {review['reviewed_on']}: {review['review_status']}"
            + (f" (linked to {linked})" if linked else "") + f". {review['rationale']}")
    conn.execute("UPDATE structural_breaks SET verification_status=?, confidence=?, evidence_page_id=?, evidence_excerpt=?, "
                 "analyst_notes=?, permitted_adjustments=? WHERE break_id=?",
                 (review["review_status"], review["confidence"], _page_ok(conn, review["evidence_page_id"]),
                  review["evidence_excerpt"], note, (f"See {linked}" if linked else None), break_id))


def _detect_candidates(conn: sqlite3.Connection, threshold_pct: float = 60.0) -> int:
    """Flag quarter-on-quarter moves above the threshold in INR/count contracts that no curated break explains.
    These are CANDIDATES only: a large move is not evidence of a definition change."""
    covered = {}
    for cid, eff in conn.execute("SELECT affected_contracts, effective_period FROM structural_breaks WHERE detection_method='CURATED'"):
        for c in json.loads(cid):
            covered.setdefault(c, set()).add(eff)
    n = 0
    reviews = _candidate_reviews()
    for cid, comp, seg, mid, unit in conn.execute(
            "SELECT contract_id, company_id, segment_id, observation_metric_id, unit FROM metric_contracts "
            "WHERE reporting_basis='REPORTED' AND observation_metric_id IS NOT NULL AND unit IN ('INR crore','count')").fetchall():
        series = sorted(conn.execute("SELECT fiscal_quarter||fiscal_year, value, source_page_id FROM metric_observations WHERE metric_id=? AND segment_id=?",
                                     (mid, seg)).fetchall(), key=lambda r: q_key(r[0]))
        for (q0, v0, _), (q1, v1, p1) in zip(series, series[1:]):
            if v0 is None or v1 is None or v0 == 0 or (v0 < 0) != (v1 < 0):
                continue
            chg = (v1 - v0) / abs(v0) * 100
            if abs(chg) >= threshold_pct and q1 not in covered.get(cid, set()):
                conn.execute(
                    "INSERT INTO structural_breaks (break_id, company_id, affected_segment, affected_contracts, change_category, description, "
                    "effective_period, announcement_period, previous_definition, new_definition, affected_periods, restated, evidence_page_id, "
                    "evidence_excerpt, materiality, confidence, comparison_restrictions, permitted_adjustments, analyst_notes, verification_status, detection_method) "
                    "VALUES (?,?,?,?,?,?,?,NULL,NULL,NULL,?,'UNKNOWN',?,NULL,'UNKNOWN','LOW',?,NULL,?,'CANDIDATE','AUTOMATED')",
                    (f"CAND-{cid}-{q1}", comp, seg, json.dumps([cid]), "VALUE_DISCONTINUITY",
                     f"{cid}: {chg:+.0f}% QoQ from {q0} ({v0:g}) to {q1} ({v1:g}); no curated reporting change explains it.",
                     q1, json.dumps([q1]), _page_ok(conn, p1),
                     "None applied automatically; review the source before restricting comparisons.",
                     "Automated statistical flag only. A large movement is not proof that a definition changed."))
                _apply_review(conn, f"CAND-{cid}-{q1}", reviews.get(f"CAND-{cid}-{q1}"))
                n += 1
    return n


def _actual(conn, contract_id: str, quarter: str):
    row = conn.execute("SELECT observation_metric_id, segment_id FROM metric_contracts WHERE contract_id=?", (contract_id,)).fetchone()
    if not row or not row[0]:
        return None
    return conn.execute(
        "SELECT observation_id, value, source_page_id FROM metric_observations WHERE metric_id=? AND segment_id=? AND fiscal_quarter||fiscal_year=?",
        (row[0], row[1], quarter)).fetchone()


def _evaluate(conn, c: Dict) -> Dict:
    rule, latest = c["evaluation_rule"], QUARTERS[-1]
    out = dict(actual_result=None, actual_value=None, actual_observation_id=None, actual_source_page_id=None)
    unit = None
    if c.get("target_contract_id"):
        u = conn.execute("SELECT unit FROM metric_contracts WHERE contract_id=?", (c["target_contract_id"],)).fetchone()
        unit = u[0] if u else None
    deadline_future = bool(c.get("target_deadline")) and q_key(c["target_deadline"].split("-")[0]) > q_key(latest)
    act_q = c.get("actual_quarter") or (latest if c.get("target_contract_id") and rule in (">=", ">") else None)
    act = _actual(conn, c["target_contract_id"], act_q) if c.get("target_contract_id") and act_q else None
    if act:
        value, text = act[1], f"{act[1]:g} {unit or ''} reported for {act_q}".strip()
        if c.get("actual_transform") == "ANNUALISE":
            value, text = act[1] * 4, f"{act[1]:g} {unit} in {act_q} x 4 = {act[1] * 4:g} annualised (derived)"
        elif c.get("actual_transform") == "NET_ADDITIONS":
            prev = _actual(conn, c["target_contract_id"], QUARTERS[QUARTERS.index(act_q) - 1])
            if prev:
                value, text = act[1] - prev[1], f"Net change in {unit}: {prev[1]:g} -> {act[1]:g} = {act[1] - prev[1]:+g} in {act_q} (derived)"
        out.update(actual_observation_id=act[0], actual_value=value, actual_source_page_id=act[2], actual_result=text)
    if rule in (">=", ">") and deadline_future:
        status = "IN_PROGRESS"
        method = f"Deadline {c['target_deadline']} is after the latest reported quarter; latest value shown for progress only." if act else "Deadline not reached."
    elif rule in (">=", ">"):
        if act is None:
            status, method = "INSUFFICIENT_EVIDENCE", "No reported value for the evaluation period."
        else:
            met = act[1] >= c["target_value"] if rule == ">=" else act[1] > c["target_value"]
            status = "DELIVERED" if met else ("PARTIALLY_DELIVERED" if c.get("partial_if_near") else "NOT_DELIVERED")
            method = f"Reported {act_q} value {act[1]:g} compared with target {rule} {c['target_value']:g} on the same registered metric ({c['target_contract_id']})."
    elif rule.startswith("RANGE:"):
        lo, hi = map(float, rule.split(":")[1:])
        status = "IN_PROGRESS" if act is not None else "PENDING_EVALUATION"
        method = (f"{act_q} value {act[1]:g} is {'inside' if lo <= act[1] <= hi else 'outside'} the stated range [{lo:g}, {hi:g}]; "
                  "remaining quarters of the window not yet reported.") if act else "No reported value yet."
    elif rule == "PROGRESS":
        status = "IN_PROGRESS"
        method = "Deadline not reached; latest reported value shown for progress only."
    elif rule == "PENDING":
        status, method = "PENDING_EVALUATION", "Evaluation period is after the latest reported quarter."
    elif rule == "INSUFFICIENT":
        status, method = "INSUFFICIENT_EVIDENCE", "Target definition cannot be matched to a disclosed metric."
    else:
        status, method = "NOT_MEASURABLE", "No measurable target with an evaluation period."
    out.update(evaluation_status=status, evaluation_method=method)
    return out


def seed_commitments(conn: sqlite3.Connection) -> int:
    conn.execute("DELETE FROM commitments")
    docs = {r[0]: r[1] for r in conn.execute("SELECT document_id, original_file_name FROM source_documents")}
    n = 0
    for c in COMMITMENTS:
        found = excerpt_on_page(c["original_statement"], c["source_page_id"])
        doc_id = c["source_page_id"].rsplit("-P", 1)[0]
        ev = _evaluate(conn, c)
        row = dict(commitment_id=c["commitment_id"], company_id=c["company_id"], business_segment=c["business_segment"],
                   commitment_title=c["commitment_title"], original_statement=c["original_statement"], commitment_type=c["commitment_type"],
                   target_contract_id=c.get("target_contract_id"), target_metric=c.get("target_metric"), baseline_value=c.get("baseline_value"),
                   target_value=c.get("target_value"), target_unit=c.get("target_unit"), announcement_period=c.get("announcement_period"),
                   target_deadline=c.get("target_deadline"), source_document_name=docs.get(doc_id), source_document_id=doc_id,
                   source_page_id=c["source_page_id"], physical_pdf_page=int(c["source_page_id"].rsplit("-P", 1)[1]),
                   evidence_excerpt=c["original_statement"], evaluation_period=c.get("evaluation_period"),
                   evaluation_notes=c.get("evaluation_notes"),
                   verification_status="STATEMENT_LOCATED_ON_PAGE" if found else "STATEMENT_NOT_LOCATED",
                   legacy_ids=None, **ev)
        cols = list(row.keys())
        conn.execute(f"INSERT INTO commitments ({', '.join(cols)}) VALUES ({', '.join(':' + k for k in cols)})", row)
        n += 1
    # Legacy tracker entries are preserved but not evaluated: their quotes were not found on the cited pages
    try:
        from backend.app.analytics.credibility_engine import MASTER_MANAGEMENT_COMMITMENTS
    except Exception:
        MASTER_MANAGEMENT_COMMITMENTS = []
    for m in MASTER_MANAGEMENT_COMMITMENTS:
        cited = m.get("source_doc") or ""
        doc_id = next((d for d, f in docs.items() if f and (f == cited or cited.endswith(f))), None)
        conn.execute(
            "INSERT INTO commitments (commitment_id, company_id, business_segment, commitment_title, original_statement, commitment_type, "
            "target_metric, target_value, target_unit, announcement_period, target_deadline, source_document_name, source_document_id, "
            "source_page_id, physical_pdf_page, evidence_excerpt, evaluation_status, evaluation_method, evaluation_notes, verification_status, legacy_ids) "
            "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,NULL,'INSUFFICIENT_EVIDENCE',?,?,?,?)",
            (f"LEGACY-{m['commitment_id']}", m["company"].upper(), m.get("segment"), m["verbatim_quote"][:250], m["verbatim_quote"],
             "QUANTITATIVE" if m.get("target_value") is not None else "QUALITATIVE", m.get("metric_targeted"), m.get("target_value"),
             m.get("target_unit"), m.get("issued_quarter"), m.get("target_period"), cited, doc_id,
             f"{doc_id}-P{int(m['source_page']):02d}" if doc_id and m.get("source_page") else None, m.get("source_page"),
             "Not evaluated: the recorded wording could not be located on the cited page.",
             f"Legacy tracker status was {m.get('outcome_status')}; retained for audit only.",
             "LEGACY_SOURCE_NOT_IN_ARCHIVE" if doc_id is None else "LEGACY_QUOTE_NOT_LOCATED",
             m.get("legacy_id")))
        n += 1
    return n


def seed_all(conn: sqlite3.Connection) -> Dict[str, int]:
    out = {"contracts": seed_contracts(conn), "breaks": seed_breaks(conn), "commitments": seed_commitments(conn)}
    conn.commit()
    return out
