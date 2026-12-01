"""
Source-evidence registers maintained by analysts (Milestone 1, 2026-12-01).

* data/source_evidence/swiggy_correction_register.csv  - lineage and observation-type corrections for Swiggy values,
  each with the page and the text that supports it. Values are never changed by this register.
* data/source_evidence/source_conflict_resolutions.csv - one documented resolution per source conflict.

Used by alembic revision p18a_milestone1_integrity (existing databases) and by the Swiggy ingestion pipeline
(databases built from scratch), so both paths end in the same state.
"""
import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

import sqlalchemy as sa

EVIDENCE_DIR = Path(__file__).resolve().parents[3] / "data" / "source_evidence"
SWIGGY_CORRECTIONS = EVIDENCE_DIR / "swiggy_correction_register.csv"
CONFLICT_RESOLUTIONS = EVIDENCE_DIR / "source_conflict_resolutions.csv"


def _read(fp: Path) -> List[Dict[str, str]]:
    if not fp.exists():
        return []
    with open(fp, encoding="utf-8") as f:
        return list(csv.DictReader(f))


def swiggy_corrections() -> Dict[str, Dict[str, str]]:
    return {r["observation_id"]: r for r in _read(SWIGGY_CORRECTIONS)}


def conflict_resolutions() -> Dict[str, Dict[str, str]]:
    return {r["conflict_id"]: r for r in _read(CONFLICT_RESOLUTIONS)}


def correction_note(r: Dict[str, str]) -> str:
    return (f" [{r['correction_id']} 2026-12-01: {r['correction_type']} correction. "
            f"Source {r['original_source_page_id']} -> {r['corrected_source_page_id']}"
            + (f"; type {r['original_observation_type']} -> {r['corrected_observation_type']}"
               if r["original_observation_type"] != r["corrected_observation_type"] else "")
            + f". Evidence on page: \"{r['evidence_note']}\". Value unchanged.]")


def apply_correction(conn, r: Dict[str, str], require_original: bool = True) -> bool:
    """Apply one register row to metric_observations and record a data_quality_flags audit row.
    Returns False (and changes nothing) if the observation is not in its registered original state."""
    cur = conn.execute(sa.text("SELECT value, source_page_id, observation_type, analyst_notes FROM metric_observations "
                               "WHERE observation_id=:o"), {"o": r["observation_id"]}).fetchone()
    if cur is None:
        return False
    if require_original and (abs(float(cur[0]) - float(r["original_value"])) > 1e-9 or cur[1] != r["original_source_page_id"]
                             or cur[2] != r["original_observation_type"]):
        return False
    conn.execute(sa.text("UPDATE metric_observations SET source_document_id=:d, source_page_id=:p, observation_type=:t, "
                         "analyst_notes=COALESCE(analyst_notes,'') || :n WHERE observation_id=:o"),
                 {"d": r["corrected_source_document_id"], "p": r["corrected_source_page_id"], "t": r["corrected_observation_type"],
                  "n": correction_note(r), "o": r["observation_id"]})
    audit = dict(r)
    audit["previous_analyst_notes"] = cur[3]
    conn.execute(sa.text("DELETE FROM data_quality_flags WHERE flag_id=:f"), {"f": f"DQ-{r['correction_id']}"})
    conn.execute(sa.text("INSERT INTO data_quality_flags (flag_id, observation_id, issue_code, severity, issue_description, "
                         "audit_trail, is_resolved, created_at) VALUES (:f, :o, :c, 'MEDIUM', :d, :a, 1, :t)"),
                 {"f": f"DQ-{r['correction_id']}", "o": r["observation_id"],
                  "c": "SOURCE_LINEAGE_CORRECTED" if r["correction_type"] == "LINEAGE" else "OBSERVATION_TYPE_CORRECTED",
                  "d": f"{r['metric_id']} {r['quarter']}: {r['reason']}", "a": json.dumps(audit, ensure_ascii=False),
                  "t": datetime.utcnow().isoformat(timespec="seconds")})
    return True


def revert_correction(conn, r: Dict[str, str]) -> None:
    flag = conn.execute(sa.text("SELECT audit_trail FROM data_quality_flags WHERE flag_id=:f"), {"f": f"DQ-{r['correction_id']}"}).scalar()
    prev_notes = json.loads(flag)["previous_analyst_notes"] if flag else None
    conn.execute(sa.text("UPDATE metric_observations SET source_document_id=:d, source_page_id=:p, observation_type=:t, analyst_notes=:n "
                         "WHERE observation_id=:o"),
                 {"d": r["original_source_document_id"], "p": r["original_source_page_id"], "t": r["original_observation_type"],
                  "n": prev_notes, "o": r["observation_id"]})
    conn.execute(sa.text("DELETE FROM data_quality_flags WHERE flag_id=:f"), {"f": f"DQ-{r['correction_id']}"})


def apply_conflict_resolutions(conn) -> int:
    n = 0
    for cid, r in conflict_resolutions().items():
        n += conn.execute(sa.text("UPDATE source_conflicts SET affected_observation_ids=:a, resolution_status=:s, "
                                  "resolution_rationale=:r, reviewed_on=:d WHERE conflict_id=:c"),
                          {"a": r["affected_observation_ids"] or None, "s": r["resolution_status"], "r": r["resolution_rationale"],
                           "d": r["reviewed_on"], "c": cid}).rowcount
    return n


ETERNAL_CORRECTIONS = EVIDENCE_DIR / "eternal_correction_register.csv"


def replay_eternal_corrections(conn) -> int:
    """Fresh builds only. Eternal ingestion already writes corrected values and pages from the register, but a
    database built from scratch would lose the correction audit trail that alembic p11a wrote on the live database.
    This restores it: raw_source_value keeps the original extraction, value corrections are marked CORRECTED, the
    dated note is appended and one data_quality_flags row per correction holds the register row. Idempotent: skips
    rows whose flag already exists."""
    n = 0
    for r in _read(ETERNAL_CORRECTIONS):
        fid = f"DQ-{r['correction_id']}"
        if conn.execute(sa.text("SELECT 1 FROM data_quality_flags WHERE flag_id=:f"), {"f": fid}).fetchone():
            continue
        cur = conn.execute(sa.text("SELECT value, analyst_notes FROM metric_observations WHERE observation_id=:o"),
                           {"o": r["observation_id"]}).fetchone()
        if cur is None or abs(float(cur[0]) - float(r["corrected_value"])) > 0.005:
            continue  # only replay onto an observation that already holds the corrected value
        value_changed = "VALUE" in r["correction_type"]
        orig = float(r["original_value"])
        note = (f" [{r['correction_id']} 2026-12-01: {r['correction_type']} correction. "
                + (f"Value {orig:g} -> {float(r['corrected_value']):g}. " if value_changed else "")
                + f"Evidence: {r['evidence_document_id']} PDF p.{r['evidence_pdf_page']} ({r['evidence_type'].split(' ')[0]}). "
                + "Original preserved in data_quality_flags and data/source_evidence/eternal_correction_register.csv.]")
        conn.execute(sa.text("UPDATE metric_observations SET analyst_notes=COALESCE(analyst_notes,'') || :n"
                             + (", raw_source_value=:raw, validation_status='CORRECTED'" if value_changed else "")
                             + " WHERE observation_id=:o"),
                     {"n": note, "raw": f"{orig:g}", "o": r["observation_id"]})
        audit = dict(r)
        audit["previous_analyst_notes"] = cur[1]
        audit["replayed_on_fresh_build"] = True
        conn.execute(sa.text("INSERT INTO data_quality_flags (flag_id, observation_id, issue_code, severity, issue_description, "
                             "audit_trail, is_resolved, created_at) VALUES (:f, :o, :c, :s, :d, :a, 1, :t)"),
                     {"f": fid, "o": r["observation_id"], "c": "CANONICAL_VALUE_CORRECTED" if value_changed else "SOURCE_LINEAGE_CORRECTED",
                      "s": "HIGH" if value_changed else "MEDIUM",
                      "d": (f"{r['metric_id']} {r['quarter']}: {orig:g} -> {float(r['corrected_value']):g}; " if value_changed
                            else f"{r['metric_id']} {r['quarter']}: ") + r["reason"],
                      "a": json.dumps(audit, ensure_ascii=False), "t": datetime.utcnow().isoformat(timespec="seconds")})
        n += 1
    return n


SWIGGY_ADDED = EVIDENCE_DIR / "swiggy_added_observations.csv"


def add_swiggy_observations(conn) -> int:
    """Insert reported values that were printed in the letters but never captured (Milestone 1).
    Idempotent; each value's excerpt and accounting identity are recorded in analyst_notes."""
    rows = _read(SWIGGY_ADDED)
    for mid in sorted({r["metric_id"] for r in rows}):
        if not conn.execute(sa.text("SELECT 1 FROM metric_definitions WHERE metric_id=:m"), {"m": mid}).fetchone():
            conn.execute(sa.text("INSERT INTO metric_definitions (metric_id, canonical_name, company_id, native_term, unit, segment_scope, "
                                 "accounting_standard, source_reference_page_id, implementation_notes) VALUES "
                                 "(:m, 'Consolidated Adjusted Revenue', 'SWIGGY', 'Consolidated Adjusted Revenue', 'INR crore', 'Consolidated', "
                                 "'IndAS', 'SWIGGY-Q2FY27-P17', 'Printed in the quarter highlights from Q1FY26; added 2026-12-01.')"), {"m": mid})
    n = 0
    for r in rows:
        if conn.execute(sa.text("SELECT 1 FROM metric_observations WHERE observation_id=:o"), {"o": r["observation_id"]}).fetchone():
            continue
        conn.execute(sa.text(
            "INSERT INTO metric_observations (observation_id, company_id, segment_id, metric_id, fiscal_year, fiscal_quarter, period_end_date, "
            "value, unit, denominator_basis, observation_type, source_document_id, source_page_id, report_version, validation_status, "
            "raw_source_value, verified_value, analyst_notes, created_at) VALUES (:o, 'SWIGGY', :s, :m, :fy, :fq, :pe, :v, :u, NULL, 'REPORTED', "
            ":d, :p, 1, 'PASSED', :raw, :v, :n, :t)"),
            {"o": r["observation_id"], "s": r["segment_id"], "m": r["metric_id"], "fy": r["fiscal_year"], "fq": r["fiscal_quarter"],
             "pe": r["period_end_date"], "v": float(r["value"]), "u": r["unit"], "d": r["source_document_id"], "p": r["source_page_id"],
             "raw": r["evidence_excerpt"],
             "n": f"Added 2026-12-01 from the highlights page: \"{r['evidence_excerpt']}\". Identity check: {r['identity_check']}.",
             "t": datetime.utcnow().isoformat(sep=" ", timespec="seconds")})
        n += 1
    return n


def remove_swiggy_observations(conn) -> None:
    for r in _read(SWIGGY_ADDED):
        conn.execute(sa.text("DELETE FROM metric_observations WHERE observation_id=:o"), {"o": r["observation_id"]})
