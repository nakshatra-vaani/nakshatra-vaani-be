"""
routes_matching.py
------------------
API endpoint for Kundali Matching (compatibility between two charts).
"""

from typing import Any, Dict

from fastapi import APIRouter, HTTPException, status

from app.models.input_models import MatchingInput
from app.core.services.matching_service import generate_matching_report_for_kundalis
from app.utils.logger import get_logger

router = APIRouter(tags=["Matching"])
logger = get_logger(__name__)


@router.post(
    "/matching_report",
    response_model=None,
    response_description="Generate a comprehensive compatibility matching report for two kundalis",
    status_code=status.HTTP_200_OK,
)
async def matching_report(body: MatchingInput) -> Dict[str, Any]:
    """Produce a multi-layer Vedic compatibility report for two saved kundalis.

    Evaluates deal-breaker filters (Nadi Dosh, Manglik mismatch, Marriage
    score < 50, Bhakut Dosh), then scores 7 compatibility layers:
    Emotional, Romantic, Stability, Intimacy, Practical, Family, and Karma.

    Total score is out of 100 with a Vedic-priority weighted breakdown.

    **Required:** both ``kundali_id_1`` and ``kundali_id_2`` must exist in
    the database (generated via ``/api/generate_kundali``).
    """
    try:
        result = generate_matching_report_for_kundalis(
            body.kundali_id_1,
            body.kundali_id_2,
        )
        logger.info(
            "Generated matching report for %s ↔ %s",
            body.kundali_id_1, body.kundali_id_2,
        )
        return result
    except ValueError as e:
        logger.error("Matching report validation error: %s", e)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e),
        )
    except Exception as e:
        logger.exception("Error generating matching report: %s", e)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Error generating matching report",
        )
