"""
children_service.py - DB-backed runner for children report.
Fetches D1 natal + D7 Saptamsha, enriches, calls pure report.
"""

from typing import Dict, Any

from app.core.services._base import persist_report, get_enriched_natal, fetch_divisional
from app.core.charts import generate_d7_from_d1
from app.core.reports.children import generate_children_report
import logging

logger = logging.getLogger(__name__)

__all__ = ["generate_children_report_for_kundali"]


def generate_children_report_for_kundali(kundali_id: str) -> Dict[str, Any]:
    """Fetch natal (D1), generate D7 and produce children report."""
    natal, d1_raw_id = get_enriched_natal(kundali_id)

    # D7 Saptamsha on-demand
    d7 = fetch_divisional("d7", kundali_id, natal, generate_func=generate_d7_from_d1)

    report = generate_children_report(natal, d7)

    persist_report(
        "children", kundali_id, natal.get("meta") or {},
        report, logger, d1_id=d1_raw_id,
    )

    return report
