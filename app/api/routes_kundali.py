"""Backward-compatibility shim.

routes_kundali has been split into:
  - app.api.routes_charts     (chart generation: D1, D7, D9, D10, D12, D60)
  - app.api.routes_predictive (transit_score, forecast, backtest)
  - app.api.routes_reports    (loyalty_report, marriage_report, /health)

Kept here so any code that imported this module or its ``router`` directly
continues to work.
"""
from fastapi import APIRouter

from app.api.routes_charts import router as _charts_router
from app.api.routes_predictive import router as _predictive_router
from app.api.routes_reports import router as _reports_router

# Aggregate router for legacy callers that do:
#   from app.api.routes_kundali import router
router = APIRouter()
router.include_router(_charts_router)
router.include_router(_predictive_router)
router.include_router(_reports_router)
