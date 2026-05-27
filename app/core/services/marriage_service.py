"""
marriage_service.py
-------------------
DB-backed runner for marriage compatibility / timing scoring.

Pure computation lives in:
    app.core.services.reports.marriage  ->  generate_marriage_report

This module's only responsibilities are:
  1. Fetch the pre-computed D1 and D9 natal documents from MongoDB
  2. Optionally recompute ashtakavarga if SAV data is absent (legacy docs)
  3. Derive the active dasha
  4. Call generate_marriage_report (pure function)
  5. Persist the result to astro_marriagess
  6. Return the report

API entrypoint (backward-compatible):
    generate_marriage_report_for_kundali(kundali_id) -> Dict
"""

from typing import Dict, Any, Optional

from app.core.services._base import persist_report, get_enriched_natal, fetch_divisional
from app.core.charts import generate_d9_from_d1
from app.core.analysis.ashtakavarga import compute_ashtakavarga
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.reports.marriage import generate_marriage_report
import logging

logger = logging.getLogger(__name__)

__all__ = ["generate_marriage_report_for_kundali", "generate_marriage_report"]


def generate_marriage_report_for_kundali(kundali_id: str) -> Dict[str, Any]:
    """Fetch natal (D1), D9 and compute/fetch ashtakavarga, then produce marriage report."""
    # ── Fetch natal (D1) & Enrich ──
    natal, d1_raw_id = get_enriched_natal(kundali_id)

    # ── Fetch D9 (generate on-demand if never persisted) ──
    d9_payload = fetch_divisional("d9", kundali_id, natal, generate_func=generate_d9_from_d1)

    # Ashtakavarga — only recompute if H7.sav is missing (legacy / data-integrity issue)
    asht: Dict[str, Any] = {}
    h7_hs = (natal.get("house_strengths") or {}).get("H7") or {}
    if h7_hs.get("sav") is None:
        try:
            lagna_sign = (
                (natal.get("lagna") or {}).get("sign")
                or (natal.get("houses") or {}).get("H1", {}).get("sign")
            )
            planets = natal.get("planets") or {}
            if planets and lagna_sign:
                asht = compute_ashtakavarga(planets, lagna_sign)
                logger.warning(
                    "house_strengths.H7.sav absent for kundali_id=%s — recomputed ashtakavarga",
                    kundali_id,
                )
        except Exception:
            logger.exception("Ashtakavarga fallback recompute failed for kundali_id=%s", kundali_id)
            asht = {}

    active_dasha = extract_active_dasha(natal)
    
    # D1 and D9 are already enriched via get_enriched_natal (natal) 
    # but we need to enrich D9 explicitly if it was fetched/generated here.
    if d9_payload and d9_payload.get("planets"):
        try:
            from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
            enrich_natal_with_afflictions(natal, d9_payload)
        except Exception:
            logger.debug("Marriage D9 enrichment failed for kundali_id=%s", kundali_id)

    gender = str((natal.get("meta") or {}).get("gender") or "M").upper()
    report = generate_marriage_report(
        natal, d9_payload or {}, asht,
        active_dasha=active_dasha,
        gender=gender,
    )
    persist_report("marriage", kundali_id, natal.get("meta") or {}, report, logger,
                   d1_id=d1_raw_id)
    return report
