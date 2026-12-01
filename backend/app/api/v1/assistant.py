"""
Phase 20 API: optional AI research assistant. Disabled unless FOODIQ_AI_ENABLED=true, a Claude credential and the
optional SDK are present, and the benchmark has been passed on that model. FoodIQ is complete without it.
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.app.assistant import assistant

router = APIRouter()


class AskIn(BaseModel):
    question: str = Field(..., min_length=3, max_length=1000)


@router.get("/assistant/status", summary="Whether the AI assistant is enabled, and why not")
def status():
    return {"status": "success", "data": assistant.status()}


@router.post("/assistant/ask", summary="Ask the assistant (only when enabled and benchmark-passed)")
def ask(body: AskIn):
    st = assistant.status()
    if not st["enabled"]:
        raise HTTPException(status_code=503, detail=f"The AI assistant is disabled: {st['reason']}")
    out = assistant.ask(body.question)
    out.pop("_ledger", None)
    return {"status": "success", "data": out}
