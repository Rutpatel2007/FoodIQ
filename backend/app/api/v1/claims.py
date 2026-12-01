"""
Phase 18 API: published claim audit. Responses: {"status": "success", "data": ...} or HTTP errors.

Verdicts proposed by the engine are never final. A named human reviewer approves or overrides them through
POST /claims/{id}/review; every action is appended to the claim's history.
"""
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from backend.app.claims import store
from backend.app.claims.engine import CHECKS, VERDICTS
from backend.app.security.auth import audit

router = APIRouter()


def _ok(data):
    return {"status": "success", "data": data}


class ClaimIn(BaseModel):
    claim_text: str = Field(..., min_length=5, max_length=4000, description="Exact published wording; stored unchanged")
    claim_source: str = Field(..., min_length=3, max_length=500)
    claim_source_type: str = Field("THIRD_PARTY", pattern="^(COMPANY_DISCLOSURE|FOODIQ_REPORT|THIRD_PARTY|ANALYST_ENTRY)$")
    claim_source_ref: Optional[str] = Field(None, max_length=160)
    claim_author: Optional[str] = Field(None, max_length=160)
    publication_date: Optional[str] = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    company: str = Field(..., pattern="^(ETERNAL|SWIGGY|BOTH)$")
    segment: Optional[str] = Field(None, max_length=64)
    metric: Optional[str] = Field(None, max_length=500)
    reporting_period: Optional[str] = Field(None, max_length=48)
    claim_type: str = Field(..., pattern="^(NUMERICAL|COMPARATIVE|CAUSAL|QUALITATIVE|ACCOUNTING)$")
    extracted_values: Optional[Dict[str, Any]] = None
    expected_definition: Optional[str] = Field(None, max_length=1000)
    checks_json: Optional[List[Dict[str, Any]]] = Field(None, description="Structured checks; see GET /claims/check-types")
    source_references: Optional[List[str]] = None
    evaluation_method: Optional[str] = Field(None, max_length=2000)
    limitations: Optional[str] = Field(None, max_length=2000)
    submitted_by: Optional[str] = Field(None, max_length=96, description="Ignored when signed in: the session user is recorded")


class ReviewIn(BaseModel):
    reviewer: Optional[str] = Field(None, max_length=96, description="Ignored: the signed-in user is the reviewer")
    action: str = Field(..., pattern="^(APPROVE|OVERRIDE|RETURN_FOR_EVIDENCE|REOPEN)$")
    final_verdict: Optional[str] = None
    reason: Optional[str] = Field(None, max_length=4000)
    correction: Optional[str] = Field(None, max_length=4000)


@router.get("/claims", summary="Search the claim register")
def list_claims(company: Optional[str] = None, segment: Optional[str] = None, claim_type: Optional[str] = None,
                verdict: Optional[str] = None, status: Optional[str] = None, search: Optional[str] = Query(None, max_length=100),
                date_from: Optional[str] = None, date_to: Optional[str] = None):
    return _ok(store.list_claims(company, segment, claim_type, verdict, status, search, date_from, date_to))


@router.get("/claims/summary", summary="Database-backed claim counts with denominators")
def claims_summary():
    return _ok(store.summary())


@router.get("/claims/check-types", summary="Check types the engine understands")
def check_types():
    return _ok({"check_types": sorted(CHECKS), "verdicts": VERDICTS})


@router.get("/claims/{claim_id}", summary="Claim with its checks, evidence and review history")
def get_claim(claim_id: str):
    c = store.get_claim(claim_id)
    if not c:
        raise HTTPException(status_code=404, detail="Unknown claim")
    return _ok(c)


@router.post("/claims", summary="Enter a claim with its exact wording (evaluated immediately, left awaiting review)")
def create_claim(body: ClaimIn, request: Request):
    data = body.model_dump()
    data.pop("submitted_by")
    u = request.state.user
    try:
        out = store.create_claim(data, created_by=f"{u['display_name']} ({u['username']})")
        audit(u["username"], "CLAIM_CREATED", out["claim_id"], after={"proposed_verdict": out["proposed_verdict"]})
        return _ok(out)
    except store.ClaimError as e:
        raise HTTPException(status_code=422, detail=str(e))


@router.post("/claims/{claim_id}/evaluate", summary="Re-run the deterministic checks against the current database")
def evaluate_claim(claim_id: str):
    try:
        return _ok(store.evaluate(claim_id))
    except store.ClaimError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/claims/{claim_id}/review", summary="Human review: approve, override (with reason), return for evidence or reopen")
def review_claim(claim_id: str, body: ReviewIn, request: Request):
    u = request.state.user
    before = store.get_claim(claim_id)
    try:
        out = store.review(claim_id, f"{u['display_name']} ({u['username']})", body.action, body.final_verdict, body.reason, body.correction)
        audit(u["username"], "CLAIM_REVIEWED", claim_id, before={"status": before["reviewer_status"], "final": before["final_verdict"]} if before else None,
              after={"status": out["reviewer_status"], "final": out["final_verdict"], "action": body.action}, detail=body.reason)
        return _ok(out)
    except store.ClaimError as e:
        code = 404 if str(e) == "Unknown claim" else 422
        raise HTTPException(status_code=code, detail=str(e))
