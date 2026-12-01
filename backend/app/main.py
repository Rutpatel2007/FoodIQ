"""
FoodIQ Competitive Intelligence Engine - FastAPI Application
"""
import logging
import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from backend.app.config import settings
from backend.app.api.v1 import claims as claims_api
from backend.app.api.v1 import research_reports as research_reports_api
from backend.app.api.v1 import assistant as assistant_api
from backend.app.api.v1 import (
    health,
    companies,
    documents,
    segments,
    metrics,
    observations,
    data_quality,
    comparability,
    guidance,
    analytics,
    competitive,
    credibility,
    quantitative,
    reports,
    disclosures,
    extensions,
    research,
    retired
)

from backend.app.security.middleware import SecurityMiddleware
from backend.app.security.startup import check_or_exit, environment
from backend.app.api.v1 import auth as auth_api

FOODIQ_VERSION = "2.0.0-rc1"
logging.basicConfig(level=os.getenv("FOODIQ_LOG_LEVEL", "INFO"), format="%(asctime)s %(levelname)s %(name)s %(message)s")
_DOCS = environment() != "production" or os.getenv("FOODIQ_DOCS_PUBLIC", "false").lower() == "true"

app = FastAPI(
    title=settings.PROJECT_NAME,
    description="Evidence-backed financial intelligence and comparability platform for Eternal Limited and Swiggy Limited disclosures.",
    version=FOODIQ_VERSION,
    docs_url="/docs" if _DOCS else None,
    redoc_url="/redoc" if _DOCS else None,
    openapi_url="/openapi.json" if _DOCS else None,
)

# Same-origin application: cross-origin access is off unless FOODIQ_CORS_ORIGINS lists trusted origins
_origins = [o.strip() for o in os.getenv("FOODIQ_CORS_ORIGINS", "").split(",") if o.strip()]
if _origins:
    app.add_middleware(CORSMiddleware, allow_origins=_origins, allow_credentials=True, allow_methods=["GET", "POST"],
                       allow_headers=["Content-Type", "X-FoodIQ-CSRF"])
app.add_middleware(SecurityMiddleware, docs_public=environment() != "production")


@app.on_event("startup")
def _validate_configuration():
    check_or_exit()


# Register v1 API routes
app.include_router(health.router, prefix=settings.API_V1_PREFIX, tags=["System Health"])
app.include_router(auth_api.router, prefix=settings.API_V1_PREFIX, tags=["Accounts, Sessions & Audit"])
app.include_router(companies.router, prefix=settings.API_V1_PREFIX, tags=["Companies"])
app.include_router(documents.router, prefix=settings.API_V1_PREFIX, tags=["Source Documents"])
app.include_router(segments.router, prefix=settings.API_V1_PREFIX, tags=["Business Segments"])
app.include_router(metrics.router, prefix=settings.API_V1_PREFIX, tags=["Metric Definitions"])
app.include_router(observations.router, prefix=settings.API_V1_PREFIX, tags=["Metric Observations & Lineage"])
app.include_router(data_quality.router, prefix=settings.API_V1_PREFIX, tags=["Data Quality & Integrity"])
app.include_router(comparability.router, prefix=settings.API_V1_PREFIX, tags=["Financial Governance & Comparability"])
app.include_router(guidance.router, prefix=settings.API_V1_PREFIX, tags=["Management Guidance & Commitments"])
app.include_router(analytics.router, prefix=settings.API_V1_PREFIX, tags=["Financial Analytics & Decomposition Core"])
app.include_router(competitive.router, prefix=settings.API_V1_PREFIX, tags=["Competitive Intelligence & Structural Break Engine"])
app.include_router(credibility.router, prefix=settings.API_V1_PREFIX, tags=["Management Credibility & Narrative Verification"])
app.include_router(quantitative.router, prefix=settings.API_V1_PREFIX, tags=["Quantitative Research & Statistical Analysis"])
app.include_router(reports.router, prefix=settings.API_V1_PREFIX, tags=["Institutional Research Report Generation"])
app.include_router(disclosures.router, prefix=settings.API_V1_PREFIX, tags=["Corporate Disclosure Intelligence & Research Monitoring"])
app.include_router(extensions.router, prefix=settings.API_V1_PREFIX, tags=["Extensible Architecture & Plugins"])
app.include_router(research.router, prefix=settings.API_V1_PREFIX, tags=["Research: Registry, Evidence, Comparability, Drift, History, Commitments"])
app.include_router(claims_api.router, prefix=settings.API_V1_PREFIX, tags=["Published Claim Audit"])
app.include_router(research_reports_api.router, prefix=settings.API_V1_PREFIX, tags=["Research & Decision Reports"])
app.include_router(assistant_api.router, prefix=settings.API_V1_PREFIX, tags=["AI Assistant (optional, off by default)"])
# Retired forecasting endpoints: explicit 410 Gone, hidden from the API docs
app.include_router(retired.router, prefix=settings.API_V1_PREFIX, include_in_schema=False)

# Mount static frontend files if frontend directory exists
frontend_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "frontend"))
class RevalidatingStaticFiles(StaticFiles):
    """Static files that browsers must revalidate (ETag / Last-Modified, so unchanged files cost a 304).
    Without this, a browser keeps running an old app.js against a newer API after an update."""

    async def get_response(self, path, scope):
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


if os.path.exists(frontend_dir):
    app.mount("/static", RevalidatingStaticFiles(directory=frontend_dir), name="static")

@app.get("/")
def root():
    index_path = os.path.join(frontend_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path, headers={"Cache-Control": "no-cache"})
    return {
        "message": "Welcome to FoodIQ Competitive Intelligence Engine API",
        "docs": "/docs",
        "version": "1.0.0"
    }

@app.get("/api")
def api_info():
    return {
        "message": "FoodIQ Competitive Intelligence Engine API v1",
        "docs": "/docs",
        "version": "1.0.0"
    }
