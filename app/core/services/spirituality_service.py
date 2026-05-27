"""
spirituality_service.py - DB-backed runner for spirituality report.
Fetches D1 natal + D20 Vimshamsha + D12 Dwadashamsha, enriches, calls pure report.
"""

from typing import Dict, Any

from app.core.services._base import persist_report, get_enriched_natal, fetch_divisional
from app.core.charts import generate_d20_from_d1, generate_d12_from_d1
from app.core.reports.spirituality import generate_spirituality_report
import logging

logger = logging.getLogger(__name__)

__all__ = ["generate_spirituality_report_for_kundali"]


def generate_spirituality_report_for_kundali(kundali_id: str) -> Dict[str, Any]:
    """Fetch natal (D1), generate D20/D12 and produce spirituality report."""
    # ── Fetch natal (D1) & Enrich ──
    natal, d1_raw_id = get_enriched_natal(kundali_id)

    # ── Generate D-charts on-demand ──
    d20 = fetch_divisional("d20", kundali_id, natal, generate_func=generate_d20_from_d1)
    d12 = fetch_divisional("d12", kundali_id, natal, generate_func=generate_d12_from_d1)

    report = generate_spirituality_report(natal, d20, d12)

    persist_report(
        "spirituality", kundali_id, natal.get("meta") or {},
        report, logger, d1_id=d1_raw_id,
    )

    return report
