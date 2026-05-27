"""
matching_service.py
-------------------
DB-backed runner for the Kundali Matching engine.

Pure computation lives in:
    app.core.reports.matching  →  generate_matching_report

This module's responsibilities:
  1. Fetch pre-computed D1 and D9 for both kundalis from MongoDB
  2. Fetch or compute individual marriage reports (used by filters)
  3. Derive active dasha for both charts
  4. Call generate_matching_report (pure function)
  5. Persist the result to astro_matchings
  6. Return the report

API entrypoint:
    generate_matching_report_for_kundalis(kundali_id_1, kundali_id_2) → Dict
"""

from __future__ import annotations

import logging
from datetime import date as _date_type
from typing import Any, Dict, Optional

from bson import ObjectId

from app.core.services._base import _save_result, get_enriched_natal, fetch_divisional, fetch_d1
from app.core.services import db_client
from app.core.charts import generate_d9_from_d1
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.reports.matching import generate_matching_report

logger = logging.getLogger(__name__)

__all__ = ["generate_matching_report_for_kundalis"]


def _fetch_marriage_report(kundali_id: str) -> Optional[Dict[str, Any]]:
    """Try to load existing marriage report; compute if absent."""
    try:
        from app.core.services._base import fetch_divisional
        # Use fetch_divisional to lookup existing report
        existing = fetch_divisional("marriage", kundali_id, {})
        if existing:
            return existing
    except Exception:
        pass

    # Generate on-demand
    try:
        from app.core.services.marriage_service import generate_marriage_report_for_kundali
        return generate_marriage_report_for_kundali(kundali_id)
    except Exception:
        logger.exception("Failed to generate marriage report for kundali_id=%s", kundali_id)
        return None


def generate_matching_report_for_kundalis(
    kundali_id_1: str,
    kundali_id_2: str,
    *,
    selected_filters: Optional[list] = None,
) -> Dict[str, Any]:
    """Fetch natal data for both kundalis and produce a comprehensive matching report."""
    if kundali_id_1 == kundali_id_2:
        raise ValueError("Cannot match a kundali with itself — provide two different kundali_ids")

    logger.info("Starting matching for kundali_id_1=%s  kundali_id_2=%s", kundali_id_1, kundali_id_2)

    # ── 1. Fetch D1 & Enrich ───────────────────────────────────────────
    natal_a, _ = get_enriched_natal(kundali_id_1)
    natal_b, _ = get_enriched_natal(kundali_id_2)

    # ── 2. Fetch D9 charts ───────────────────────────────────────────
    d9_a = fetch_divisional("d9", kundali_id_1, natal_a, generate_func=generate_d9_from_d1)
    d9_b = fetch_divisional("d9", kundali_id_2, natal_b, generate_func=generate_d9_from_d1)

    # ── 3. Fetch / compute marriage reports (for filter checks) ──────
    marriage_a = _fetch_marriage_report(kundali_id_1)
    marriage_b = _fetch_marriage_report(kundali_id_2)

    # ── 4. Inject active dasha into natal dicts ──────────────────────
    if "active_dasha" not in natal_a:
        natal_a["active_dasha"] = extract_active_dasha(natal_a)
    if "active_dasha" not in natal_b:
        natal_b["active_dasha"] = extract_active_dasha(natal_b)

    # ── 4b. Enrich with Cross-Varga afflictions if D9 is available ────
    if d9_a:
        from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
        enrich_natal_with_afflictions(natal_a, d9_a)
    if d9_b:
        from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
        enrich_natal_with_afflictions(natal_b, d9_b)

    # ── 5. Call pure computation ─────────────────────────────────────
    report = generate_matching_report(
        natal_a, natal_b,
        d9_a=d9_a, d9_b=d9_b,
        marriage_report_a=marriage_a,
        marriage_report_b=marriage_b,
        selected_filters=selected_filters,
    )

    # ── 6. Persist to DB ─────────────────────────────────────────────
    _persist_matching(kundali_id_1, kundali_id_2, natal_a, natal_b, report)

    return report


# ─── Persistence ─────────────────────────────────────────────────────

def _persist_matching(
    kid_1: str, kid_2: str,
    natal_a: Dict[str, Any], natal_b: Dict[str, Any],
    report: Dict[str, Any],
) -> None:
    """Save matching report to ``astro_matchings``."""
    try:
        meta_a = natal_a.get("meta") or {}
        meta_b = natal_b.get("meta") or {}

        meta = {
            "chart_type": "matching",
            "person_a": {
                "kundali_id": kid_1,
                "name": meta_a.get("name"),
                "dob": meta_a.get("dob"),
            },
            "person_b": {
                "kundali_id": kid_2,
                "name": meta_b.get("name"),
                "dob": meta_b.get("dob"),
            },
            "scored_on": str(_date_type.today()),
        }

        # Build flat payload (matching report already has the right shape)
        payload = dict(report)
        payload["meta"] = meta

        doc: Dict[str, Any] = {
            "kundali_id_1": kid_1,
            "kundali_id_2": kid_2,
        }
        doc.update(payload)

        inserted_id = db_client.insert_document("astro_matchings", doc)

        # Tag report with persisted _id so caller / API sees it
        report["_id"] = str(inserted_id) if inserted_id else None
        report["kundali_id_1"] = kid_1
        report["kundali_id_2"] = kid_2
        report["meta"] = meta

        logger.info("Saved matching report id=%s for %s ↔ %s", inserted_id, kid_1, kid_2)
    except Exception:
        logger.exception("Failed to persist matching report for %s ↔ %s", kid_1, kid_2)
