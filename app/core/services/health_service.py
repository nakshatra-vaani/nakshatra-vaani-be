"""
health_service.py
-----------------
DB-backed runner for health report generation.

Pure computation lives in:
    app.core.reports.health  ->  generate_health_report

Responsibilities:
  1. Fetch D1 natal from MongoDB
  2. Generate D6, D27, D30 on-demand
  3. Enrich with dignity & affliction resolvers
  4. Call generate_health_report (pure function)
  5. Persist to astro_healths collection
  6. Return report
"""

from typing import Dict, Any, Optional

from app.core.services._base import persist_report, get_enriched_natal, fetch_divisional
from app.core.charts import generate_d6_from_d1, generate_d27_from_d1, generate_d30_from_d1
from app.core.reports.health import generate_health_report
import logging

logger = logging.getLogger(__name__)

__all__ = ["generate_health_report_for_kundali"]


def generate_health_report_for_kundali(kundali_id: str) -> Dict[str, Any]:
    """Fetch natal (D1), generate D6/D27/D30 and produce health report."""
    # ── Fetch natal (D1) & Enrich ──
    natal, d1_raw_id = get_enriched_natal(kundali_id)

    # ── Generate D-charts on-demand ──
    d6 = fetch_divisional("d6", kundali_id, natal, generate_func=generate_d6_from_d1)
    d27 = fetch_divisional("d27", kundali_id, natal, generate_func=generate_d27_from_d1)
    d30 = fetch_divisional("d30", kundali_id, natal, generate_func=generate_d30_from_d1)

    # ── Generate report ──
    report = generate_health_report(natal, d6, d27, d30)

    # ── Persist ──
    persist_report(
        "health", kundali_id, natal.get("meta") or {},
        report, logger, d1_id=d1_raw_id,
    )

    return report
