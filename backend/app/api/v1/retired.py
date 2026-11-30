"""
Retired endpoints.

FoodIQ is limited to historical, reported and independently verifiable information. The scenario,
simulation, Monte Carlo, break-even and gap-closing ("quarters to parity") endpoints were retired on
1 Dec 2026. These handlers only exist so that old clients receive an explicit HTTP 410 Gone instead of a
generic 404. They are hidden from the OpenAPI schema and import nothing from the retired code.
See docs/FORECAST_RETIREMENT_2026-12-01.md.
"""
from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()

RETIREMENT_DOC = "docs/FORECAST_RETIREMENT_2026-12-01.md"
RETIRED_PATHS = [
    "/scenarios/run",
    "/scenarios/sensitivity",
    "/scenarios/breakeven",
    "/scenarios/monte-carlo",
    "/scenarios/save",
    "/scenarios/saved",
    "/scenarios/saved/{scenario_id}",
    "/analytics/scenario-model",
]


def _gone() -> JSONResponse:
    return JSONResponse(
        status_code=410,
        content={
            "status": "retired",
            "detail": (
                "Forward-looking scenario, simulation, Monte Carlo, break-even and quarters-to-parity "
                "functionality has been retired. FoodIQ reports historical, disclosed information only."
            ),
            "retired_on": "2026-12-01",
            "reference": RETIREMENT_DOC,
        },
    )


@router.api_route("/scenarios", methods=["GET", "POST"], include_in_schema=False)
@router.api_route("/scenarios/{path:path}", methods=["GET", "POST", "PUT", "DELETE"], include_in_schema=False)
@router.api_route("/analytics/scenario-model", methods=["GET", "POST"], include_in_schema=False)
def retired_endpoint(path: str = "") -> JSONResponse:
    return _gone()
