"""
Phases 12-17 API (2026-12-01): metric registry, evidence lineage, comparability workbench, definition drift,
historical analysis and management commitments. Responses: {"status": "success", "data": ...} or HTTP errors.
"""
import re
from typing import Optional

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from backend.app.analytics.repository import _get_sqlite_path
from backend.app.registry import services as svc
from backend.app.registry.seed import QUARTERS
from backend.app.registry.sources import resolve_pdf, page_text

router = APIRouter()
_Q = re.compile(r"^Q[1-4]FY\d{2}$")


def _ok(data):
    return {"status": "success", "data": data}


def _check_q(q: Optional[str], name: str):
    if q is not None and not _Q.match(q):
        raise HTTPException(status_code=422, detail=f"{name} must look like Q2FY27")


# ---------------- Phase 12: metric registry ----------------
@router.get("/registry/metrics", summary="Search and filter metric contracts")
def registry_metrics(company: Optional[str] = None, segment: Optional[str] = None, category: Optional[str] = None,
                     status: Optional[str] = None, search: Optional[str] = Query(None, max_length=100)):
    return _ok(svc.list_contracts(company, segment, category, status, search))


@router.get("/registry/metrics/{contract_id}", summary="Metric contract with versions, breaks, rules and observations")
def registry_metric(contract_id: str):
    d = svc.contract_detail(contract_id)
    if not d:
        raise HTTPException(status_code=404, detail="Unknown metric contract")
    return _ok(d)


@router.get("/registry/validation", summary="Registry integrity checks (reported, never auto-repaired)")
def registry_validation():
    return _ok(svc.validate_registry())


# ---------------- Phase 15: evidence lineage ----------------
@router.get("/evidence/documents", summary="Source document register")
def evidence_documents():
    return _ok(svc.list_documents())


@router.get("/evidence/documents/{document_id}/pdf", summary="Archived PDF (checksum-verified); add #page=N to open a page")
def evidence_pdf(document_id: str):
    path = resolve_pdf(document_id, _get_sqlite_path())
    if path is None:
        raise HTTPException(status_code=404, detail="No archived PDF matches this document's checksum")
    return FileResponse(str(path), media_type="application/pdf", headers={"Content-Disposition": "inline"})


@router.get("/evidence/pages/{page_id}", summary="Extracted text of a physical PDF page")
def evidence_page(page_id: str):
    if not re.match(r"^(ETERNAL|SWIGGY)-[A-Za-z0-9]+-P\d+$", page_id):
        raise HTTPException(status_code=422, detail="Invalid page id")
    t = page_text(page_id)
    return _ok({"page_id": page_id, "physical_pdf_page": int(page_id.rsplit("-P", 1)[1]), "text": t,
                "text_status": "EXTRACTED" if t else "NO_TEXT_LAYER_OR_NOT_EXTRACTED"})


@router.get("/evidence/observations/{observation_id}", summary="Full lineage chain for an observation")
def evidence_observation(observation_id: str):
    d = svc.observation_lineage(observation_id)
    if not d:
        raise HTTPException(status_code=404, detail="Unknown observation")
    return _ok(d)


@router.get("/evidence/derived/{contract_id}", summary="Derived value with inputs, formula and lineage")
def evidence_derived(contract_id: str, quarter: str, segment: Optional[str] = None):
    _check_q(quarter, "quarter")
    d = svc.derived_value(contract_id, quarter, segment)
    if "error" in d:
        raise HTTPException(status_code=404, detail=d["error"])
    return _ok(d)


@router.get("/evidence/coverage", summary="Evidence coverage counts from the database")
def evidence_coverage():
    return _ok(svc.evidence_coverage())


# ---------------- Phase 13: comparability workbench ----------------
class CompareRequest(BaseModel):
    contract_a: str = Field(..., max_length=96)
    contract_b: str = Field(..., max_length=96)
    period_a: str
    period_b: str
    segment_a: Optional[str] = None
    segment_b: Optional[str] = None


@router.post("/workbench/evaluate", summary="Evaluate comparability of two registered metrics")
def workbench_evaluate(req: CompareRequest):
    _check_q(req.period_a, "period_a")
    _check_q(req.period_b, "period_b")
    r = svc.evaluate_comparison(req.contract_a, req.contract_b, req.period_a, req.period_b, req.segment_a, req.segment_b)
    if "error" in r:
        raise HTTPException(status_code=404, detail=r["error"])
    return _ok(r)


@router.get("/workbench/history", summary="Recorded comparability evaluations with rule-set versions")
def workbench_history(limit: int = Query(50, ge=1, le=500)):
    return _ok(svc.evaluation_history(limit))


# ---------------- Phase 14: definition drift ----------------
@router.get("/drift/breaks", summary="Structural break register and automated candidates")
def drift_breaks(company: Optional[str] = None, status: Optional[str] = None):
    return _ok(svc.list_breaks(company, status))


# ---------------- Phase 16: historical analysis ----------------
@router.get("/historical/series/{contract_id}", summary="Historical series with evidence class and break markers")
def historical_series(contract_id: str, segment: Optional[str] = None):
    d = svc.historical_series(contract_id, segment)
    if "error" in d:
        raise HTTPException(status_code=404, detail=d["error"])
    return _ok(d)


@router.get("/historical/variance/{contract_id}", summary="Change between two quarters (blocked across high-materiality breaks)")
def historical_variance(contract_id: str, from_q: str, to_q: str, segment: Optional[str] = None):
    _check_q(from_q, "from_q")
    _check_q(to_q, "to_q")
    d = svc.historical_variance(contract_id, from_q, to_q, segment)
    if "error" in d:
        raise HTTPException(status_code=404, detail=d["error"])
    return _ok(d)


@router.get("/historical/decomposition", summary="Exact volume x value-per-order decomposition (where orders are disclosed)")
def historical_decomposition(company: str, segment: str, from_q: str, to_q: str):
    _check_q(from_q, "from_q")
    _check_q(to_q, "to_q")
    return _ok(svc.decompose_gov(company, segment, from_q, to_q))


@router.get("/historical/quarters", summary="Quarters available in the database")
def historical_quarters():
    return _ok(QUARTERS)


# ---------------- Phase 17: management commitments ----------------
@router.get("/commitments", summary="Management commitments with evidence and evaluation")
def commitments(company: Optional[str] = None, segment: Optional[str] = None, status: Optional[str] = None,
                commitment_type: Optional[str] = None, search: Optional[str] = Query(None, max_length=100), include_legacy: bool = False):
    return _ok(svc.list_commitments(company, segment, status, commitment_type, search, include_legacy))


@router.get("/commitments/summary", summary="Delivery summary with explicit denominators")
def commitments_summary():
    return _ok(svc.commitments_summary())


# ---------------- Shared status ----------------
@router.get("/research/status", summary="Database-backed coverage status for all research workstreams")
def research_status():
    return _ok(svc.research_status())
