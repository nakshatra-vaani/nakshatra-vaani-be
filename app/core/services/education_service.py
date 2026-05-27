"""
education_service.py - DB-backed runner for education report.
Fetches D1 natal + D24 Chaturvimshamsha, enriches, calls pure report.
"""

from typing import Dict, Any

from app.core.services._base import persist_report, get_enriched_natal, fetch_divisional
from app.core.charts import generate_d24_from_d1
from app.core.reports.education import generate_education_report
import logging

logger = logging.getLogger(__name__)

__all__ = ["generate_education_report_for_kundali"]


def generate_education_report_for_kundali(kundali_id: str) -> Dict[str, Any]:
    """Fetch natal (D1), generate D24 and produce education report."""
    natal, d1_raw_id = get_enriched_natal(kundali_id)

    # D24 on-demand
    d24 = fetch_divisional("d24", kundali_id, natal, generate_func=generate_d24_from_d1)

    report = generate_education_report(natal, d24)

    persist_report(
        "education", kundali_id, natal.get("meta") or {},
        report, logger, d1_id=d1_raw_id,
    )

    return report
