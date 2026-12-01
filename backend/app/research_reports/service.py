"""
Phase 19 report service: generate → validate → store (versioned) → render. Reports are immutable once stored;
regenerating the same type and parameters creates a new version that supersedes the previous one.
A stored report is compared with the current database on every read: if any observation it used has changed,
it is marked SOURCE_DATA_CHANGED so an old report never appears to reflect new data.
"""
import hashlib
import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend.app.analytics.repository import _get_sqlite_path, sanitize_for_json
from backend.app.registry.services import RULE_SET_VERSION
from backend.app.research_reports import render
from backend.app.research_reports.builders import BUILDERS, ReportInputError
from backend.app.research_reports.core import CALC_VERSION, TEMPLATE_VERSION, fingerprint, resolve_citations, validate

OUT_DIR = Path(__file__).resolve().parents[3] / "data" / "reports" / "research"
REPORT_TYPES = {
    "COMPANY_PERFORMANCE": "Company financial performance",
    "CROSS_COMPANY_COMPARABILITY": "Cross-company comparability",
    "UNIT_ECONOMICS": "Historical unit economics",
    "PROFITABILITY_VARIANCE": "Profitability and variance",
    "MANAGEMENT_COMMITMENTS": "Management commitments",
    "CLAIM_AUDIT": "Published claim audit",
    "DATA_QUALITY": "Evidence and data quality",
}


def _conn(db_path: Optional[str] = None):
    c = sqlite3.connect(_get_sqlite_path(db_path))
    c.row_factory = sqlite3.Row
    return c


def _family(report_type: str, params: Dict[str, Any]) -> str:
    return "RF-" + hashlib.sha256(json.dumps([report_type, params], sort_keys=True).encode()).hexdigest()[:12]


def catalogue() -> List[Dict[str, Any]]:
    return [{"report_type": k, "name": v, "required": BUILDERS[k][1], "optional": BUILDERS[k][2]} for k, v in REPORT_TYPES.items()]


def generate(report_type: str, params: Dict[str, Any], actor: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    if report_type not in BUILDERS:
        raise ReportInputError(f"report_type must be one of {sorted(BUILDERS)}")
    if not (actor or "").strip():
        raise ReportInputError("actor is required")
    fn, required, optional = BUILDERS[report_type]
    missing = [k for k in required if params.get(k) in (None, "", [])]
    if missing:
        raise ReportInputError(f"missing parameters: {', '.join(missing)}")
    clean = {k: params[k] for k in required + optional if params.get(k) not in (None, "", [])}
    from backend.app.research_reports.builders import clear_cache
    clear_cache()
    doc = sanitize_for_json(fn(**clean).to_dict())
    clear_cache()
    resolve_citations(doc, db_path)
    val = validate(doc, db_path)
    fam = _family(report_type, clean)
    now = datetime.now(timezone.utc).isoformat(timespec="seconds")
    with _conn(db_path) as c:
        prev = c.execute("SELECT report_id, version FROM research_reports WHERE family_id=? ORDER BY version DESC LIMIT 1", (fam,)).fetchone()
        version = (prev["version"] + 1) if prev else 1
        rid = f"RR-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}-{uuid.uuid4().hex[:6]}"
        rec = {"report_id": rid, "family_id": fam, "version": version, "supersedes": prev["report_id"] if prev else None,
               "report_type": report_type, "title": doc["title"], "params_json": json.dumps(clean, sort_keys=True), "actor": actor.strip(),
               "generated_at": now, "data_fingerprint": fingerprint(doc["observation_ids"], db_path), "rule_set_version": RULE_SET_VERSION,
               "calc_version": CALC_VERSION, "template_version": TEMPLATE_VERSION, "validation_status": val["status"],
               "validation_json": json.dumps(val, ensure_ascii=False), "document_json": json.dumps(doc, ensure_ascii=False), "files_json": None}
        c.execute(f"INSERT INTO research_reports ({', '.join(rec)}) VALUES ({', '.join('?' for _ in rec)})", list(rec.values()))
    return get(rid, db_path)


def _record(row: sqlite3.Row, db_path: Optional[str] = None, check_data: bool = True) -> Dict[str, Any]:
    r = dict(row)
    r["params"] = json.loads(r.pop("params_json"))
    r["validation"] = json.loads(r.pop("validation_json"))
    r["document"] = json.loads(r.pop("document_json"))
    r["files"] = json.loads(r.pop("files_json") or "{}")
    if check_data:
        r["data_status"] = "CURRENT" if fingerprint(r["document"]["observation_ids"], db_path) == r["data_fingerprint"] else "SOURCE_DATA_CHANGED"
    return r


def get(report_id: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    with _conn(db_path) as c:
        row = c.execute("SELECT * FROM research_reports WHERE report_id=?", (report_id,)).fetchone()
        if not row:
            return None
        rec = _record(row, db_path)
        rec["history"] = [dict(h) for h in c.execute(
            "SELECT report_id, version, generated_at, actor, validation_status, data_fingerprint FROM research_reports WHERE family_id=? ORDER BY version",
            (rec["family_id"],))]
    return rec


def list_reports(report_type: Optional[str] = None, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    sql = "SELECT report_id, family_id, version, report_type, title, params_json, actor, generated_at, validation_status FROM research_reports"
    args = []
    if report_type:
        sql += " WHERE report_type=?"
        args.append(report_type)
    with _conn(db_path) as c:
        rows = [dict(r) for r in c.execute(sql + " ORDER BY generated_at DESC, rowid DESC LIMIT 200", args)]
    for r in rows:
        r["params"] = json.loads(r.pop("params_json"))
    return rows


def revalidate(report_id: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    """Re-run validation of the stored document against the current database (does not change the stored report)."""
    rec = get(report_id, db_path)
    if not rec:
        raise ReportInputError("Unknown report")
    return {"report_id": report_id, "stored_status": rec["validation_status"], "data_status": rec["data_status"],
            "current_validation": validate(rec["document"], db_path)}


def export(report_id: str, fmt: str, db_path: Optional[str] = None) -> Dict[str, Any]:
    rec = get(report_id, db_path)
    if not rec:
        raise ReportInputError("Unknown report")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    html_text = render.to_html(rec)
    if fmt == "html":
        return {"content": html_text, "media_type": "text/html; charset=utf-8", "filename": f"{report_id}.html"}
    if fmt == "csv":
        return {"content": render.to_csv(rec), "media_type": "text/csv; charset=utf-8", "filename": f"{report_id}.csv"}
    if fmt == "pdf":
        path = OUT_DIR / f"{report_id}{'' if rec['data_status'] == 'CURRENT' else '-stale'}.pdf"
        if not path.exists():
            render.to_pdf(html_text, str(path))
        with _conn(db_path) as c:
            files = rec["files"]
            files["pdf"] = path.name
            c.execute("UPDATE research_reports SET files_json=? WHERE report_id=?", (json.dumps(files), report_id))
        return {"path": str(path), "media_type": "application/pdf", "filename": f"{report_id}.pdf"}
    raise ReportInputError("format must be html, pdf or csv")
