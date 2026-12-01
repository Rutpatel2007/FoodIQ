"""
Milestone 1 (pre-launch audit, 2026-12-01): regression tests for the issues carried from Phases 11-17.
"""
import csv
import json
import os
import sqlite3
import subprocess
import sys
from pathlib import Path

import pytest

from backend.app.analytics.repository import _get_sqlite_path
from backend.app.registry import services as svc
from backend.app.registry.registers import conflict_resolutions, swiggy_corrections
from backend.app.registry.sources import excerpt_on_page, page_text

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "milestone1"))


def _db():
    return sqlite3.connect(_get_sqlite_path())


# ---------------------------------------------------------------- A. Swiggy source verification
def test_every_swiggy_value_is_verified_on_its_cited_page_or_excluded():
    import swiggy_row_verify as v
    with _db() as c:
        rows = c.execute("SELECT observation_id, segment_id, metric_id, fiscal_quarter||fiscal_year, value, source_page_id, observation_type "
                         "FROM metric_observations WHERE company_id='SWIGGY'").fetchall()
    assert len(rows) == 406
    added = {r["observation_id"]: r for r in csv.DictReader(open(ROOT / "data" / "source_evidence" / "swiggy_added_observations.csv", encoding="utf-8"))}
    for oid, seg, met, q, val, pid, otype in rows:
        if oid in added:
            assert excerpt_on_page(added[oid]["evidence_excerpt"], pid) and f"{val:,.0f}" in added[oid]["evidence_excerpt"], oid
            continue
        found, how = v.row_value(page_text(pid), met, seg, q)
        if found is not None:
            assert abs(found[0] - val) < 1e-9, (oid, val, found)  # exact value at the page's printed precision
        elif oid in v.REGISTER:
            assert excerpt_on_page(v.REGISTER[oid]["evidence_note"], pid), oid
        elif otype == "MANAGEMENT_ESTIMATE":
            pass  # unverified seed, excluded from analytics (tested below)
        else:
            # chart-only values (pages 6-8), checked visually on the rendered page; see the audit report
            assert pid in v.VISUAL_PAGES and met in v.VISUAL_METRICS, (oid, how)


def test_lineage_corrections_keep_values_and_leave_an_audit_trail():
    with _db() as c:
        for oid, r in swiggy_corrections().items():
            val, page, otype = c.execute("SELECT value, source_page_id, observation_type FROM metric_observations WHERE observation_id=?", (oid,)).fetchone()
            assert val == pytest.approx(float(r["corrected_value"])) and page == r["corrected_source_page_id"] and otype == r["corrected_observation_type"]
            audit = c.execute("SELECT audit_trail FROM data_quality_flags WHERE flag_id=?", (f"DQ-{r['correction_id']}",)).fetchone()
            assert audit and json.loads(audit[0])["original_source_page_id"] == r["original_source_page_id"]


# ---------------------------------------------------------------- B. Swiggy QC NOV
def test_unreported_swiggy_qc_nov_stays_excluded():
    s = {p["quarter"]: p for p in svc.historical_series("SWIGGY.QC.NOV")["points"]}
    for q, p in s.items():
        if q in ("Q1FY27", "Q2FY27"):
            assert p["value"] is not None and p["source_page_id"].endswith("-P04")
        else:
            assert p["value"] is None and p["evidence_class"] == "UNVERIFIED"


# ---------------------------------------------------------------- C. Missing consolidated adjusted revenue
def test_swiggy_consolidated_adjusted_revenue_is_reported_where_printed_and_unavailable_otherwise():
    c = svc.contract_detail("SWIGGY.CONSOLIDATED.ADJ_REVENUE")
    assert c["status"] == "ACTIVE"
    pts = {p["quarter"]: p["value"] for p in svc.historical_series("SWIGGY.CONSOLIDATED.ADJ_REVENUE")["points"]}
    assert all(pts[q] is None for q in ("Q1FY25", "Q2FY25", "Q3FY25", "Q4FY25"))  # not printed: never derived
    with _db() as db:
        for q, v in pts.items():
            if v is None:
                continue
            seg = db.execute("SELECT SUM(value) FROM metric_observations WHERE company_id='SWIGGY' AND fiscal_quarter||fiscal_year=? AND "
                             "(metric_id='swiggy_adjusted_revenue_cr' OR (metric_id='swiggy_revenue_cr' AND segment_id='SWIGGY_SUPPLY_CHAIN'))",
                             (q,)).fetchone()[0]
            assert abs(seg - v) <= 1, (q, v, seg)  # consolidated = sum of segments, within rounding


# ---------------------------------------------------------------- D. Eternal NOV definitions
def test_resolved_nov_definitions_cite_a_page_with_the_rule():
    for cid in ("ETERNAL.FOOD.NOV", "ETERNAL.QC.NOV"):
        c = svc.contract_detail(cid)
        assert c["status"] == "ACTIVE" and excerpt_on_page("NOV = GOV less discounts", c["source_page_id"])
    assert svc.contract_detail("ETERNAL.GOING_OUT.NOV")["status"] == "DEFINITION_PARTIAL"


# ---------------------------------------------------------------- E. Structural-break candidates
def test_every_candidate_is_reviewed_with_evidence_on_the_page():
    cands = [b for b in svc.list_breaks() if b["detection_method"] == "AUTOMATED"]
    assert len(cands) == 22
    curated = {b["break_id"] for b in svc.list_breaks() if b["detection_method"] == "CURATED"}
    for b in cands:
        assert b["verification_status"] in ("LINKED_TO_VERIFIED_BREAK", "REJECTED_CANDIDATE", "REQUIRES_FURTHER_EVIDENCE"), b["break_id"]
        assert excerpt_on_page(b["evidence_excerpt"], b["evidence_page_id"]), b["break_id"]
        if b["verification_status"] == "LINKED_TO_VERIFIED_BREAK":
            assert b["permitted_adjustments"].replace("See ", "") in curated


def test_only_curated_breaks_restrict_comparisons():
    linked = [b for c in svc.list_contracts() for b in c["structural_breaks"]]
    assert linked and not any(x.startswith("CAND-") for x in linked)
    v = svc.historical_variance("ETERNAL.QC.ADJ_EBITDA", "Q3FY26", "Q4FY26")
    assert v["status"] == "COMPUTED"  # a rejected candidate must not block the calculation


def test_new_platform_innovations_break_is_source_verified():
    b = next(x for x in svc.list_breaks() if x["break_id"] == "SB-SWIGGY-PI-PORTFOLIO")
    assert b["verification_status"] == "SOURCE_VERIFIED" and excerpt_on_page(b["evidence_excerpt"], b["evidence_page_id"])


# ---------------------------------------------------------------- F. Legacy commitments
def test_legacy_commitments_are_excluded_from_delivery_statistics():
    s = svc.commitments_summary()
    rows = svc.list_commitments()
    legacy = [r for r in rows if r["commitment_id"].startswith("LEGACY-")]
    for code in ("ETERNAL", "SWIGGY"):
        ident = [r for r in rows if r["company_id"] == code and not r["commitment_id"].startswith("LEGACY-")]
        assert s[code]["identified"] == len(ident)
    assert all(r["evaluation_status"] == "INSUFFICIENT_EVIDENCE" for r in legacy)


# ---------------------------------------------------------------- G. Source coverage
def test_page_discrepancy_is_exactly_the_image_only_covers():
    with _db() as c:
        missing = []
        for d, n in c.execute("SELECT document_id, total_pages FROM source_documents"):
            have = {r[0] for r in c.execute("SELECT pdf_page_number FROM source_pages WHERE document_id=?", (d,))}
            missing += [(d, p) for p in range(1, n + 1) if p not in have]
    assert sorted(missing) == [("SWIGGY-Q1FY26", 1), ("SWIGGY-Q1FY27", 1), ("SWIGGY-Q2FY27", 1), ("SWIGGY-Q4FY26", 1)]
    for d, _ in missing:
        assert not (page_text(f"{d}-P01") or "").strip()  # no text layer: cover artwork


# ---------------------------------------------------------------- H. Source conflicts
def test_every_conflict_has_a_documented_resolution():
    res = conflict_resolutions()
    with _db() as c:
        rows = c.execute("SELECT conflict_id, resolution_status, resolution_rationale, affected_observation_ids FROM source_conflicts").fetchall()
        assert len(rows) == 9
        for cid, status, why, obs in rows:
            assert status and why and cid in res, cid
            for oid in filter(None, (obs or "").split(";")):
                assert c.execute("SELECT 1 FROM metric_observations WHERE observation_id=?", (oid,)).fetchone(), oid
    assert svc.evidence_coverage()["source_conflicts_open"] == 1  # SC-008, partly resolved


# ---------------------------------------------------------------- Reproducibility
def test_fresh_build_reproduces_the_canonical_observations(tmp_path):
    db = tmp_path / "fresh.db"
    env = dict(os.environ, DATABASE_URL=f"sqlite:///{db.as_posix()}")
    subprocess.run([sys.executable, "-c", "from backend.app.ingestion.runner import run_full_ingestion; run_full_ingestion()"],
                   cwd=ROOT, env=env, check=True, capture_output=True, timeout=600)
    q = ("SELECT observation_id, value, validation_status, raw_source_value, source_page_id, observation_type "
         "FROM metric_observations ORDER BY 1")
    with sqlite3.connect(db) as a, _db() as b:
        assert a.execute(q).fetchall() == b.execute(q).fetchall()
        for t in ("SELECT issue_code, COUNT(*) FROM data_quality_flags GROUP BY 1 ORDER BY 1",
                  "SELECT verification_status, COUNT(*) FROM structural_breaks GROUP BY 1 ORDER BY 1",
                  "SELECT resolution_status, COUNT(*) FROM source_conflicts GROUP BY 1 ORDER BY 1",
                  "SELECT evaluation_status, COUNT(*) FROM commitments GROUP BY 1 ORDER BY 1"):
            assert a.execute(t).fetchall() == b.execute(t).fetchall(), t
