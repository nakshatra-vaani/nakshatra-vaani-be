"""Chart-generation endpoints: D1, D2, D3, D4, D5, D6, D7, D8, D9, D10, D11, D12, D16, D20, D24, D27, D30, D40, D45, D60."""
from typing import Any, Dict

# pyrefly: ignore [missing-import]
from fastapi import APIRouter, HTTPException, status, Body

from app.models.input_models import KundaliInput, DivisionalChartInput, GenericDivisionalChartInput
from app.core.services.kundali_service import (
    generate_kundali,
    generate_divisional,
)
from app.utils.logger import get_logger

router = APIRouter(tags=["Charts"])
logger = get_logger(__name__)


@router.post("/generate_kundali",
             response_model=None,
             response_description="Generate complete Kundali chart",
             status_code=status.HTTP_200_OK)
async def generate(
    data: KundaliInput = Body(
        ...,
        examples={
            "by_kundali_id": {
                "summary": "By kundali_id (recommended)",
                "description": "Use a previously generated D1 kundali from database",
                "value": {
                    "kundali_id": "507f1f77bcf86cd799439011"
                }
            },
            "by_birth_data": {
                "summary": "By birth data",
                "description": "Generate new D1 from full birth details",
                "value": {
                    "name": "Anant",
                    "dob": "1990-05-15",
                    "time": "14:30",
                    "place": "Mumbai, India",
                    "timezone": "Asia/Kolkata",
                    "gender": "M"
                }
            }
        }
    )
) -> Dict[str, Any]:
    """Generate a complete D1 Kundali chart for the given birth details.
    
    **Two input methods:**
    
    1. **By kundali_id (recommended for D1 already generated):**
       - Pass only `kundali_id` to retrieve and use saved D1 data from database
    
    2. **By birth data (for fresh D1 generation):**
       - Provide: `name`, `dob` (YYYY-MM-DD), `time` (HH:MM), `place`, `timezone` (required), `gender`
       - System computes chart from scratch and saves with new `kundali_id`
    """
    try:
        result = generate_kundali(data)
        logger.info(f"Generated Kundali for {data.name} ({data.dob})")
        return result
    except ValueError as e:
        logger.error(f"Validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error generating Kundali: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail="Error generating Kundali chart")


@router.post("/generate_divisional",
             response_model=None,
             response_description="Generate any Divisional Chart",
             status_code=status.HTTP_200_OK)
async def generate_divisional_api(data: GenericDivisionalChartInput) -> Dict[str, Any]:
    """Generate any divisional chart from the saved D1 kundali identified by ``kundali_id``."""
    try:
        result = generate_divisional(data.kundali_id, data.chart_id)
        logger.info(f"Generated {data.chart_id} for kundali_id={data.kundali_id}")
        return result
    except ValueError as e:
        logger.error(f"{data.chart_id} validation error: {e}")
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(e))
    except Exception as e:
        logger.error(f"Error generating {data.chart_id}: {e}")
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail=f"Error generating {data.chart_id} chart")

