"""
career_service.py
-----------------
DB-backed runner for career report generation.

Pure computation lives in:
    app.core.reports.career  ->  generate_career_report

This module's only responsibilities are:
  1. Fetch the pre-computed D1 natal document from MongoDB
  2. Fetch (or generate on-demand) the D10 Dashamsha document
  3. Enrich with dignity & affliction resolvers for accuracy
  4. Optionally recompute ashtakavarga if SAV data is absent
  5. Call generate_career_report (pure function)
  6. Persist the result to astro_careers collection
  7. Return the report

API entrypoint:
    generate_career_report_for_kundali(kundali_id) -> Dict
"""

from typing import Dict, Any, Optional

from app.core.services._base import persist_report, get_enriched_natal, fetch_divisional
from app.core.charts import generate_d10_from_d1
from app.core.analysis.ashtakavarga import compute_ashtakavarga
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.reports.career import generate_career_report
import logging

logger = logging.getLogger(__name__)

__all__ = ["generate_career_report_for_kundali", "generate_career_report"]


def generate_career_report_for_kundali(kundali_id: str) -> Dict[str, Any]:
    """Fetch natal (D1), D10 and produce comprehensive career report.

    ``kundali_id`` may be a MongoDB ObjectId string or a ``meta.kundali_id`` slug.
    All planetary data is loaded from pre-computed documents —
    no re-computation of planets/aspects/strengths in the normal flow.
    """
    # ── Fetch natal (D1) & Enrich ──
    natal, d1_raw_id = get_enriched_natal(kundali_id)

    # ── Fetch D10 (generate on-demand if never persisted) ──
    d10_payload = fetch_divisional("d10", kundali_id, natal, generate_func=generate_d10_from_d1)

    # ── Ashtakavarga fallback (recompute if H10.sav is missing) ──
    h10_hs = (natal.get("house_strengths") or {}).get("H10") or {}
    if h10_hs.get("sav") is None:
        try:
            lagna_sign = (
                (natal.get("lagna") or {}).get("sign")
                or (natal.get("houses") or {}).get("H1", {}).get("sign")
            )
            planets = natal.get("planets") or {}
            if planets and lagna_sign:
                asht = compute_ashtakavarga(planets, lagna_sign)
                # Patch house_strengths with SAV data
                if asht and natal.get("house_strengths"):
                    for hk, hv in (asht.get("sarvashtakavarga") or {}).items():
                        if hk in natal["house_strengths"]:
                            natal["house_strengths"][hk]["sav"] = hv
                logger.warning(
                    "house_strengths.H10.sav absent for kundali_id=%s — recomputed ashtakavarga",
                    kundali_id,
                )
        except Exception:
            logger.exception("Ashtakavarga fallback recompute failed for kundali_id=%s", kundali_id)

    # ── Enrich D10 if available ──
    if d10_payload and d10_payload.get("planets"):
        try:
            from app.core.analysis.dignity_resolver import enrich_natal_with_dignity
            from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
            enrich_natal_with_dignity(d10_payload)
            enrich_natal_with_afflictions(d10_payload)
        except Exception:
            logger.debug("D10 enrichment failed (non-fatal) for kundali_id=%s", kundali_id)

    # ── Generate the career report ──
    report = generate_career_report(natal, d10_payload or {})

    # ── Persist to astro_careers ──
    persist_report(
        "career", kundali_id, natal.get("meta") or {},
        report, logger, d1_id=d1_raw_id,
    )

    return report
