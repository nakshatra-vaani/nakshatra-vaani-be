"""
soulmate_models.py
------------------
Pydantic models for the Soul Partner Discovery API.
"""

from __future__ import annotations

from pydantic import BaseModel, Field
from typing import Any, Dict, List, Optional


# ─── Input ────────────────────────────────────────────────────────────

class SoulPartnerInput(BaseModel):
    """Input for the soul partner blueprint endpoint.

    Requires a saved D1 kundali_id (MongoDB ``_id`` string).
    """
    kundali_id: str = Field(..., min_length=1,
                            description="MongoDB _id of the D1 kundali document")
    age_range_min: int = Field(-8, ge=-20, le=0,
                               description="Minimum age offset (negative = younger partner)")
    age_range_max: int = Field(8, ge=0, le=20,
                               description="Maximum age offset (positive = older partner)")
