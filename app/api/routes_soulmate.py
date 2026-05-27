"""
routes_soulmate.py
------------------
API endpoint for the Soul Partner Discovery pipeline.
"""

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, status

from app.models.soulmate_models import SoulPartnerInput
from app.core.services.soulmate_service import generate_soul_partner_report_for_kundali
from app.utils.logger import get_logger

router = APIRouter(tags=["Soul Partner"])
logger = get_logger(__name__)


@router.post(
    "/soul_partner_blueprint",
    response_model=None,
    response_description="Generate a comprehensive Soul Partner Discovery report",
    status_code=status.HTTP_200_OK,
)
async def soul_partner_blueprint(body: SoulPartnerInput) -> Dict[str, Any]:
    """Run the 6-stage Soul Partner Discovery pipeline for a saved kundali.

    Stages:
      1. **Relationship DNA** — extracts emotional, romantic, commitment,
         dharma, karmic, and other relational dimensions from the user's chart.
      2. **Partner Blueprint** — derives the ideal partner's planetary
         configuration using contrapositive logic.
      3. **Ephemeris Search** — scans Swiss Ephemeris for real-world DOB
         ranges where the blueprint existed.
      4. **Synastry Simulation** — runs the full 7-layer matching engine
         against hypothetical partner charts.
      5. **Timing Filter** — filters results by Vimshottari dasha marriage
         activation periods.
      6. **Geographic Estimation** — estimates the partner's likely direction
         and distance using classical directional rules.

    **Required:** ``kundali_id`` must exist in the database
    (generated via ``/api/generate_kundali``).
    """
    try:
        result = generate_soul_partner_report_for_kundali(
            body.kundali_id,
            age_range_min=body.age_range_min,
            age_range_max=body.age_range_max,
        )
        logger.info(
            "Generated soul partner report for kundali_id=%s (score=%.1f)",
            body.kundali_id,
            result.get("overall_score", 0),
        )
        return result
    except ValueError as e:
        logger.error("Soul partner validation error: %s", e)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.exception("Error generating soul partner report: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error generating soul partner report",
        )
