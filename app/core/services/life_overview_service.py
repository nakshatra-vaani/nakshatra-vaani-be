"""
life_overview_service.py - DB-backed runner for life overview report.
Fetches D1 natal + all available D-charts, enriches, calls orchestrator.
"""

from typing import Dict, Any

from app.core.services._base import persist_report, get_enriched_natal
from app.core.reports.life_overview import generate_life_overview
from app.core.charts import generate_divisional_chart
import logging

logger = logging.getLogger(__name__)

__all__ = ["generate_life_overview_for_kundali"]


def generate_life_overview_for_kundali(kundali_id: str) -> Dict[str, Any]:
    """Fetch natal + all D-charts and produce life overview."""
    natal, d1_raw_id = get_enriched_natal(kundali_id)

    # Generate all D-charts on-demand
    d_charts: Dict[str, Any] = {}
    planets = natal.get("planets", {})
    houses = natal.get("houses", {})
    for chart_name in ["D2", "D6", "D7", "D9", "D10", "D12", "D20", "D24", "D27", "D30"]:
        try:
            d_charts[chart_name] = generate_divisional_chart(chart_name, planets, houses)
        except Exception:
            logger.debug("%s generation failed (non-fatal) for kundali_id=%s", chart_name, kundali_id)

    report = generate_life_overview(natal, d_charts)

    persist_report(
        "life_overview", kundali_id, natal.get("meta") or {},
        report, logger, d1_id=d1_raw_id,
    )

    return report
