"""
Phase 19 API: research and decision reports. Reports are generated from backend data, validated before they can
be marked VERIFIED, stored with versions and a data fingerprint, and exported as HTML, PDF or CSV.
"""
from typing import Any, Dict, Optional

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field

from backend.app.research_reports import service
from backend.app.research_reports.builders import ReportInputError
from backend.app.security.auth import audit

router = APIRouter()


def _ok(data):
    return {"status": "success", "data": data}


class GenerateIn(BaseModel):
    report_type: str = Field(..., max_length=40)
    params: Dict[str, Any] = Field(default_factory=dict)
    actor: Optional[str] = Field(None, max_length=96, description="Ignored: the signed-in user is recorded")


@router.get("/research-reports/types", summary="Report types and their parameters")
def types():
    return _ok(service.catalogue())


@router.get("/research-reports", summary="Stored reports, newest first")
def list_reports(report_type: Optional[str] = None):
    return _ok(service.list_reports(report_type))


@router.post("/research-reports", summary="Generate, validate and store a report")
def generate(body: GenerateIn, request: Request):
    u = request.state.user
    try:
        out = service.generate(body.report_type, body.params, f"{u['display_name']} ({u['username']})")
        audit(u["username"], "REPORT_GENERATED", out["report_id"], after={"type": body.report_type, "validation": out["validation_status"]})
        return _ok(out)
    except ReportInputError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.get("/research-reports/{report_id}", summary="A stored report with validation, versions and data status")
def get_report(report_id: str):
    r = service.get(report_id)
    if not r:
        raise HTTPException(status_code=404, detail="Unknown report")
    return _ok(r)


@router.post("/research-reports/{report_id}/revalidate", summary="Re-run validation against the current database")
def revalidate(report_id: str):
    try:
        return _ok(service.revalidate(report_id))
    except ReportInputError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/research-reports/{report_id}/export/{fmt}", summary="Export as html, pdf or csv")
def export(report_id: str, fmt: str):
    try:
        out = service.export(report_id, fmt)
    except ReportInputError as e:
        raise HTTPException(status_code=404 if "Unknown" in str(e) else 422, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=503, detail=str(e))
    headers = {"Content-Disposition": f'{"inline" if fmt != "csv" else "attachment"}; filename="{out["filename"]}"'}
    if "path" in out:
        return FileResponse(out["path"], media_type=out["media_type"], headers=headers)
    return Response(out["content"], media_type=out["media_type"], headers=headers)
