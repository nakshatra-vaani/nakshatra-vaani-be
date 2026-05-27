"""
wealth_service.py
-----------------
DB-backed runner for wealth report generation.
Fetches D1 natal + D2 Hora, enriches, calls pure report.
"""

from typing import Dict, Any

from app.core.services._base import persist_report, get_enriched_natal, fetch_divisional
from app.core.charts import generate_d2_from_d1
from app.core.reports.wealth import generate_wealth_report
import logging

logger = logging.getLogger(__name__)

__all__ = ["generate_wealth_report_for_kundali"]


def generate_wealth_report_for_kundali(kundali_id: str) -> Dict[str, Any]:
    """Fetch natal (D1), generate D2 and produce wealth report."""
    natal, d1_raw_id = get_enriched_natal(kundali_id)

    # D2 Hora on-demand
    d2 = fetch_divisional("d2", kundali_id, natal, generate_func=generate_d2_from_d1)

    report = generate_wealth_report(natal, d2)

    persist_report(
        "wealth", kundali_id, natal.get("meta") or {},
        report, logger, d1_id=d1_raw_id,
    )

    return report
