"""
DEPRECATED — this module is no longer used.

The active implementation lives at:
    app.core.calculators.geo_handler.get_location(place)

This file is kept only to avoid import errors in any external tooling
that may still reference the old path.
"""
from app.core.calculators.geo_handler import get_location

# Backward-compat alias
get_lat_lon = get_location
