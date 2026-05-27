from geopy.geocoders import Nominatim
from timezonefinder import TimezoneFinder
from datetime import datetime, timezone, timedelta
from app.utils.cache import cache_result

_geocoder = Nominatim(user_agent="astro_engine_v1")
_tf = TimezoneFinder()

# ── In-process cache for reverse geocoding (avoids Nominatim rate limits) ──
_reverse_cache: dict = {}


@cache_result(ttl_seconds=86400)
def get_location(place: str):
    """Return lat, lon, and IANA timezone for a place.

    Uses Nominatim (OpenStreetMap) for geocoding — completely free,
    no API key required, no daily/monthly limits.
    Timezone is resolved locally via timezonefinder (no network call).

    Raises RuntimeError if the place cannot be geocoded.
    """
    location = _geocoder.geocode(place, timeout=10)
    if location is None:
        raise RuntimeError(
            f"Could not geocode place: '{place}'. "
            "Try a more specific name, e.g. 'Mumbai, India'."
        )

    lat = location.latitude
    lon = location.longitude

    # Local timezone lookup — no API call needed
    timezone_name = _tf.timezone_at(lat=lat, lng=lon) or "Asia/Kolkata"

    # Compute current UTC offset for this timezone
    try:
        import pytz
        from datetime import datetime as _dt
        tz = pytz.timezone(timezone_name)
        timezone_offset = _dt.now(tz).utcoffset().total_seconds() / 3600.0
    except Exception:
        timezone_offset = 5.5  # fallback: IST

    return {
        "lat": lat,
        "lon": lon,
        "place": place,
        "timezone": timezone_name,
        "timezone_offset": timezone_offset,
    }


def reverse_geocode(lat: float, lon: float) -> dict:
    """Convert lat/lon to city, country, and IANA timezone.

    Uses Nominatim reverse geocoding (network call — cached aggressively)
    and TimezoneFinder (local, no network).

    Returns
    -------
    dict : {"city": str, "country": str, "timezone": str, "timezone_offset": float}
    """
    # Round to 1 decimal for cache key — ~11 km resolution is fine for city-level
    cache_key = (round(lat, 1), round(lon, 1))
    if cache_key in _reverse_cache:
        return _reverse_cache[cache_key]

    city = "Unknown"
    country = "Unknown"

    try:
        location = _geocoder.reverse((lat, lon), timeout=10, language="en")
        if location and location.raw:
            addr = location.raw.get("address", {})
            city = (
                addr.get("city")
                or addr.get("town")
                or addr.get("village")
                or addr.get("county")
                or addr.get("state_district")
                or addr.get("state")
                or "Unknown"
            )
            country = addr.get("country", "Unknown")
    except Exception:
        pass  # network failure — fall through to timezone-only

    # Timezone — local lookup, no network
    tz_name = _tf.timezone_at(lat=lat, lng=lon) or "Asia/Kolkata"
    try:
        import pytz
        tz = pytz.timezone(tz_name)
        tz_offset = datetime.now(tz).utcoffset().total_seconds() / 3600.0
    except Exception:
        tz_offset = 5.5

    result = {
        "city": city,
        "country": country,
        "timezone": tz_name,
        "timezone_offset": tz_offset,
    }
    _reverse_cache[cache_key] = result
    return result
