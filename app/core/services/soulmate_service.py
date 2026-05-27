"""
soulmate_service.py
-------------------
DB-backed runner for the Soul Partner Discovery pipeline.

Pure computation lives in:
    app.core.soulmate.orchestrator  →  generate_soul_partner_report

This module's responsibilities:
  1. Fetch pre-computed D1 and D9 from MongoDB
  2. Fetch or compute marriage and loyalty reports
  3. Call the 6-stage orchestrator (pure function)
  4. Persist the result to astro_soulmate_reports
  5. Return the report

API entrypoint:
    generate_soul_partner_report_for_kundali(kundali_id, age_range_min, age_range_max) → Dict
"""

from __future__ import annotations

import logging
from datetime import date as _date_type
from typing import Any, Dict, Optional

from bson import ObjectId

from app.core.services._base import _save_result, get_enriched_natal, fetch_divisional
from app.core.charts import generate_d9_from_d1
from app.core.soulmate.orchestrator import generate_soul_partner_report
from app.core.services.helpers.dasha_utils import extract_active_dasha

logger = logging.getLogger(__name__)

__all__ = ["generate_soul_partner_report_for_kundali"]


def _fetch_marriage_report(kundali_id: str) -> Optional[Dict[str, Any]]:
    """Try to load existing marriage report; compute if absent."""
    existing = fetch_divisional("marriage", kundali_id, {})
    if existing:
        return existing
    try:
        from app.core.services.marriage_service import generate_marriage_report_for_kundali
        return generate_marriage_report_for_kundali(kundali_id)
    except Exception:
        logger.warning("Failed to load/generate marriage report for %s", kundali_id)
        return None


def _fetch_loyalty_report(kundali_id: str) -> Optional[Dict[str, Any]]:
    """Try to load existing loyalty report; compute if absent."""
    existing = fetch_divisional("loyalty", kundali_id, {})
    if existing:
        return existing
    try:
        from app.core.services.loyalty_service import generate_loyalty_report_for_kundali
        return generate_loyalty_report_for_kundali(kundali_id)
    except Exception:
        logger.warning("Failed to load/generate loyalty report for %s", kundali_id)
        return None


def generate_soul_partner_report_for_kundali(
    kundali_id: str,
    *,
    age_range_min: int = -8,
    age_range_max: int = 8,
) -> Dict[str, Any]:
    """Fetch all prerequisite data and run the full soul partner pipeline."""
    logger.info("Starting Soul Partner Discovery for kundali_id=%s", kundali_id)

    # ── 1. Fetch D1 & Enrich ──────────────────────────────────────────────────
    natal, d1_raw_id = get_enriched_natal(kundali_id)

    # ── 2. Fetch D9 ──────────────────────────────────────────────────
    d9 = fetch_divisional("d9", kundali_id, natal, generate_func=generate_d9_from_d1)

    # ── 3. Fetch marriage report ─────────────────────────────────────
    marriage_report = _fetch_marriage_report(kundali_id)

    # ── 4. Fetch loyalty report ──────────────────────────────────────
    loyalty_report = _fetch_loyalty_report(kundali_id)

    # ── 5. Inject active dasha if missing ────────────────────────────
    if "active_dasha" not in natal:
        natal["active_dasha"] = extract_active_dasha(natal)

    # ── 5b. Enrich with Cross-Varga afflictions if D9 is available ────
    if d9:
        from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
        enrich_natal_with_afflictions(natal, d9)

    # ── 6. Run the pipeline ──────────────────────────────────────────
    report = generate_soul_partner_report(
        natal,
        d9=d9,
        marriage_report=marriage_report,
        loyalty_report=loyalty_report,
        age_range_min=age_range_min,
        age_range_max=age_range_max,
    )

    # ── 7. Persist to DB ─────────────────────────────────────────────
    _persist_report(kundali_id, natal, report, d1_raw_id)

    return report


# ─── Persistence ─────────────────────────────────────────────────────

def _persist_report(
    kundali_id: str,
    natal: Dict[str, Any],
    report: Dict[str, Any],
    d1_raw_id: Optional[str] = None,
) -> None:
    """Save the soul partner report to ``astro_soulmate_reports``."""
    try:
        natal_meta = natal.get("meta") or {}
        meta = {
            "chart_type": "soulmate",
            "name": natal_meta.get("name"),
            "dob": natal_meta.get("dob"),
            "place": natal_meta.get("place"),
            "scored_on": str(_date_type.today()),
        }

        parent_ref = d1_raw_id or kundali_id
        inserted_id = _save_result("soulmate_report", meta, report, kundali_id=parent_ref)

        report["meta"] = meta
        report["meta"]["_id"] = str(inserted_id) if inserted_id else None
        report["kundali_id"] = parent_ref

        logger.info("Saved soul partner report id=%s for kundali_id=%s", inserted_id, kundali_id)
    except Exception:
        logger.exception("Failed to persist soul partner report for kundali_id=%s", kundali_id)
