"""
DEPRECATED — this module is no longer used.

The active implementation lives at:
    app.core.calculators.time_converter.to_julian_day(dob, tob, geo)

This file is kept only to avoid import errors in any external tooling
that may still reference the old path.
"""
import logging
logger = logging.getLogger(__name__)

def get_timezone(lat, lon):
    """Deprecated stub. Use app.core.calculators.time_converter instead."""
    logger.warning("get_timezone() called from deprecated app.services.timezone_service")
    return {"offset": 5.5, "zone": "Asia/Kolkata"}
