"""
loyalty_service.py
------------------
DB-backed runner for loyalty / fidelity scoring.

Pure computation lives in:
    app.core.services.reports.loyalty  →  generate_loyalty_report

This module's only responsibility is:
  1. Fetch the pre-computed D1 natal document from MongoDB
  2. Derive the active dasha
  3. Call generate_loyalty_report (pure function)
  4. Persist the result to astro_loyaltys
  5. Return the report

API entrypoint (backward-compatible):
    generate_loyalty_report_for_kundali(kundali_id) -> Dict
"""

from typing import Dict, Any

from app.core.services import db_client
from bson import ObjectId
from app.core.services._base import persist_report
from app.core.services.helpers.dasha_utils import extract_active_dasha
from app.core.reports.loyalty import generate_loyalty_report  # re-exported below
from app.core.analysis.dignity_resolver import enrich_natal_with_dignity
from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions
import logging

logger = logging.getLogger(__name__)

# Re-export for any callers that import generate_loyalty_report from this module
__all__ = ["generate_loyalty_report_for_kundali", "generate_loyalty_report"]


def generate_loyalty_report_for_kundali(kundali_id: str) -> Dict[str, Any]:
    """Fetch natal D1 from DB and generate loyalty report. Persists result to astro_loyaltys.

    ``kundali_id`` may be a MongoDB ObjectId string or a ``meta.kundali_id`` slug.
    All planetary data is loaded from the pre-computed D1 document —
    no re-computation of planets/aspects/strengths/ashtakavarga is performed.
    """
    try:
        obj = ObjectId(kundali_id)
        natal = db_client.find_one("astro_kundalis", {"_id": obj})
    except Exception:
        natal = db_client.find_one("astro_kundalis", {"meta.kundali_id": kundali_id})

    if not natal:
        raise ValueError(f"No natal kundali found for id {kundali_id}")

    # Capture the D1 document's own MongoDB _id for explicit cross-collection linking.
    d1_raw_id = str(natal["_id"]) if natal.get("_id") is not None else None

    # ---- Load / generate D9 (Navamsa) on demand ----
    navamsa = None
    try:
        # 1) Try DB cache first
        d9_doc = (
            db_client.find_one("astro_d9s", {"meta.kundali_id": kundali_id})
            or (d1_raw_id and db_client.find_one("astro_d9s", {"meta.kundali_id": d1_raw_id}))
        )
        if d9_doc:
            navamsa = d9_doc
            logger.debug("Loyalty: loaded D9 from DB for kundali_id=%s", kundali_id)
        else:
            # 2) On-demand generation from D1 data
            from app.core.charts import generate_d9_from_d1  # local import to avoid circular
            navamsa = generate_d9_from_d1(
                natal.get("planets") or {},
                natal.get("houses")  or {},
            )
            logger.debug("Loyalty: generated D9 on-demand for kundali_id=%s", kundali_id)
    except Exception:
        logger.exception("Loyalty: D9 generation failed for kundali_id=%s — proceeding without D9", kundali_id)
        navamsa = None

    active_dasha = extract_active_dasha(natal)
    enrich_natal_with_dignity(natal)
    enrich_natal_with_afflictions(natal, navamsa)
    report = generate_loyalty_report(natal, navamsa=navamsa, active_dasha=active_dasha)
    persist_report("loyalty", kundali_id, natal.get("meta") or {}, report, logger,
                   d1_id=d1_raw_id)
    return report
