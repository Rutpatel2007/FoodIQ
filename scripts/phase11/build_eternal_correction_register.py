"""
Builds data/source_evidence/eternal_correction_register.csv by comparing every Eternal observation in the
database with the source transcription (data/source_evidence/eternal_source_transcription.csv).

Run once against the pre-correction database. Read-only: it does not modify the database.
"""
import csv
import json
import sqlite3
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EVIDENCE = ROOT / "data" / "source_evidence" / "eternal_source_transcription.csv"
REGISTER = ROOT / "data" / "source_evidence" / "eternal_correction_register.csv"

KEYMAP = {
    "food_gov": "eternal_food_gov", "qcomm_gov": "eternal_qcomm_gov", "going_out_gov": "eternal_going_out_gov",
    "b2c_gov": "eternal_b2c_gov", "food_nov": "eternal_food_nov", "qcomm_nov": "eternal_qcomm_nov",
    "going_out_nov": "eternal_going_out_nov", "b2c_nov": "eternal_b2c_nov", "food_adj_rev": "eternal_food_adj_rev",
    "qcomm_adj_rev": "eternal_qcomm_adj_rev", "going_out_adj_rev": "eternal_going_out_adj_rev",
    "hyperpure_rev": "eternal_hyperpure_rev", "adj_rev_total": "eternal_consolidated_adj_rev",
    "food_adj_ebitda": "eternal_food_adj_ebitda", "qcomm_adj_ebitda": "eternal_qcomm_adj_ebitda",
    "going_out_adj_ebitda": "eternal_going_out_adj_ebitda", "hyperpure_adj_ebitda": "eternal_hyperpure_adj_ebitda",
    "adj_ebitda_total": "eternal_consolidated_adj_ebitda", "darkstores": "eternal_qcomm_darkstores",
}

# Which Annexure-A tables each cited page actually contains (verified on the rendered pages / OCR)
PAGE_TABLES = {
    "ETERNAL-Q3FY25-P10": {"rev", "ebitda", "gov"},
    "ETERNAL-Q1FY26-P12": {"gov", "nov"},
    "ETERNAL-Q2FY26-P12": {"nov", "rev", "ebitda"},
    "ETERNAL-Q3FY26-P11": {"nov", "rev", "ebitda"},
    "ETERNAL-Q4FY26-P12": {"nov", "rev", "ebitda"},
    "ETERNAL-Q1FY27-P09": {"nov", "rev", "ebitda"},
    "ETERNAL-Q2FY27-P13": {"nov", "rev", "ebitda"},
}


def table_of(key: str) -> str:
    if key.endswith("_gov"):
        return "gov"
    if key.endswith("_nov"):
        return "nov"
    if "ebitda" in key:
        return "ebitda"
    if key == "darkstores":
        return "stores"
    return "rev"


def identity_checks(evidence):
    """Segment + Others = total, per quarter and table, using the transcribed source values only."""
    by_q = defaultdict(dict)
    for r in evidence:
        by_q[r["quarter"]][r["metric_key"]] = float(r["value"])
    out = {}
    for q, d in by_q.items():
        checks = {}
        if "adj_ebitda_total" in d:
            s = sum(d.get(k, 0) for k in ("food_adj_ebitda", "qcomm_adj_ebitda", "going_out_adj_ebitda", "hyperpure_adj_ebitda", "others_adj_ebitda"))
            checks["ebitda"] = (s, d["adj_ebitda_total"])
        if "adj_rev_total" in d:
            s = sum(d.get(k, 0) for k in ("food_adj_rev", "qcomm_adj_rev", "going_out_adj_rev", "hyperpure_rev", "others_adj_rev"))
            checks["rev"] = (s, d["adj_rev_total"])
        if "b2c_nov" in d:
            checks["nov"] = (sum(d.get(k, 0) for k in ("food_nov", "qcomm_nov", "going_out_nov")), d["b2c_nov"])
        if "b2c_gov" in d:
            checks["gov"] = (sum(d.get(k, 0) for k in ("food_gov", "qcomm_gov", "going_out_gov")), d["b2c_gov"])
        out[q] = {t: ("PASS" if abs(a - b) <= 2 else "FAIL", a, b) for t, (a, b) in checks.items()}
    return out


def main(db_path: str) -> None:
    evidence = list(csv.DictReader(open(EVIDENCE, encoding="utf-8")))
    ident = identity_checks(evidence)
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    db = {}
    for oid, mid, fy, fq, v, sd, sp, otype in conn.execute(
        "SELECT observation_id, metric_id, fiscal_year, fiscal_quarter, value, source_document_id, source_page_id, observation_type "
        "FROM metric_observations WHERE company_id='ETERNAL'"
    ):
        db[(mid, fq + fy)] = dict(oid=oid, value=v, doc=sd, page=sp, otype=otype)

    rows, n = [], 0
    for r in evidence:
        mid = KEYMAP.get(r["metric_key"])
        if not mid:
            continue
        cur = db[(mid, r["quarter"])]
        ev_page_id = f"{r['document_id']}-P{int(r['pdf_page']):02d}"
        new_value = float(r["value"])
        tbl = table_of(r["metric_key"])
        value_changed = abs(float(cur["value"]) - new_value) > 0.005
        if tbl == "stores":
            page_wrong = cur["page"] != ev_page_id
        else:
            page_wrong = tbl not in PAGE_TABLES.get(cur["page"], set())
        is_derived = r["evidence_type"].startswith("DERIVED")
        type_changed = is_derived and cur["otype"] != "DERIVED"
        if not (value_changed or page_wrong or type_changed):
            continue
        n += 1
        idc = ident.get(r["quarter"], {}).get(tbl)
        rows.append({
            "correction_id": f"CORR-ETERNAL-{n:03d}",
            "observation_id": cur["oid"],
            "metric_id": mid,
            "quarter": r["quarter"],
            "correction_type": "+".join(t for t, f in (("VALUE", value_changed), ("LINEAGE", page_wrong), ("OBSERVATION_TYPE", type_changed)) if f),
            "original_value": cur["value"],
            "corrected_value": new_value,
            "original_source_document_id": cur["doc"],
            "original_source_page_id": cur["page"],
            "corrected_source_document_id": r["document_id"] if page_wrong else cur["doc"],
            "corrected_source_page_id": ev_page_id if page_wrong else cur["page"],
            "original_observation_type": cur["otype"],
            "corrected_observation_type": "DERIVED" if is_derived else cur["otype"],
            "evidence_document_id": r["document_id"],
            "evidence_pdf_page": r["pdf_page"],
            "evidence_type": r["evidence_type"],
            "evidence_note": r["note"],
            "reason": (
                ("Database value differs from the source document. " if value_changed else "")
                + ("Cited page does not contain this table; lineage moved to the page that does. " if page_wrong else "")
                + ("Value is derived from reported figures, not stated directly. " if type_changed else "")
            ).strip(),
            "identity_check": f"{idc[0]} (segments+others={idc[1]:g}, reported total={idc[2]:g})" if idc else "n/a",
            "validation_status": "VERIFIED_AGAINST_SOURCE" if not is_derived else "DERIVED_FROM_SOURCE",
        })
    with open(REGISTER, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} register rows written to {REGISTER}")
    print(json.dumps({q: {t: v[0] for t, v in d.items()} for q, d in ident.items()}))


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else str(ROOT / "data" / "foodiq.db"))
