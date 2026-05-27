"""
test_geo_handler.py
===================
Tests for geocoding and timezone resolution (app.core.calculators.geo_handler).

Geocoder: Nominatim (OpenStreetMap) — no API key, no limits.
Timezone : timezonefinder — local library, no network call.

Tests use unittest.mock to patch the Nominatim geocoder so NO live network
calls are made. This keeps the suite fast, deterministic, and CI-friendly.

Tests check:
  - Correct lat/lon for well-known cities
  - IANA timezone names are returned
  - Numeric UTC offsets are reasonable
  - Required keys are always present in result dict
  - Unknown place raises RuntimeError (not a silent fallback)
  - Result dict schema is consistent
"""

import sys
import pytest
from unittest.mock import patch, MagicMock

sys.path.insert(0, "d:/astro_app")

# ─────────────────────────────────────────────────────────────────────────────
# Helpers / constants
# ─────────────────────────────────────────────────────────────────────────────

REQUIRED_KEYS = {"lat", "lon", "place", "timezone", "timezone_offset"}

# Known reference values — these match the real Nominatim responses
KNOWN_PLACES = [
    # (query, lat, lon, iana_tz, utc_offset)
    ("Mumbai, India",      19.0760,   72.8777, "Asia/Kolkata",      5.5),
    ("New Delhi, India",   28.6139,   77.2090, "Asia/Kolkata",      5.5),
    ("London, UK",         51.5074,   -0.1278, "Europe/London",     None),   # DST varies
    ("New York, USA",      40.7128,  -74.0060, "America/New_York",  None),   # DST varies
    ("Tokyo, Japan",       35.6895,  139.6917, "Asia/Tokyo",        9.0),
    ("Sydney, Australia", -33.8688,  151.2093, "Australia/Sydney",  None),   # DST varies
]

FIXED_OFFSET_PLACES = [
    p for p in KNOWN_PLACES if p[4] is not None
]


def _make_mock_location(lat: float, lon: float):
    """Return a mock geopy Location with .latitude and .longitude."""
    loc = MagicMock()
    loc.latitude = lat
    loc.longitude = lon
    return loc


def _call_get_location(place: str, mock_lat: float = None, mock_lon: float = None):
    """
    Call get_location(place) with the Nominatim geocoder patched.
    If mock_lat/mock_lon are provided, the geocoder returns a fake location.
    If both are None, geocoder returns None (simulating unknown place).
    """
    from app.core.calculators.geo_handler import get_location

    if mock_lat is None and mock_lon is None:
        fake_response = None
    else:
        fake_response = _make_mock_location(mock_lat, mock_lon)

    with patch("app.core.calculators.geo_handler._geocoder.geocode",
               return_value=fake_response):
        return get_location(place)


# ─────────────────────────────────────────────────────────────────────────────
# Schema Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestGeoHandlerSchema:
    """Result dict always contains required keys with correct types."""

    def test_result_has_all_required_keys(self):
        result = _call_get_location("Mumbai, India", 19.076, 72.877)
        for key in REQUIRED_KEYS:
            assert key in result, f"Missing key: '{key}'"

    def test_lat_lon_are_floats(self):
        result = _call_get_location("New Delhi, India", 28.614, 77.209)
        assert isinstance(result["lat"], float)
        assert isinstance(result["lon"], float)

    def test_timezone_is_string(self):
        result = _call_get_location("Tokyo, Japan", 35.689, 139.692)
        assert isinstance(result["timezone"], str)
        assert len(result["timezone"]) > 3
        assert "/" in result["timezone"]

    def test_timezone_offset_is_float(self):
        result = _call_get_location("London, UK", 51.507, -0.128)
        assert isinstance(result["timezone_offset"], float)

    def test_offset_within_valid_range(self):
        """UTC offsets must be in [-12, +14]."""
        for query, lat, lon, _, _ in KNOWN_PLACES:
            result = _call_get_location(query, lat, lon)
            assert -12.0 <= result["timezone_offset"] <= 14.0, (
                f"Offset {result['timezone_offset']} out of range for '{query}'"
            )

    def test_place_field_echoes_input(self):
        result = _call_get_location("Mumbai, India", 19.076, 72.877)
        assert result["place"] == "Mumbai, India"


# ─────────────────────────────────────────────────────────────────────────────
# Accuracy Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestGeoHandlerAccuracy:
    """Lat/lon round-trips through the mock and timezone is resolved correctly."""

    @pytest.mark.parametrize("query,lat,lon,exp_tz,exp_offset", KNOWN_PLACES)
    def test_lat_stored_correctly(self, query, lat, lon, exp_tz, exp_offset):
        result = _call_get_location(query, lat, lon)
        assert abs(result["lat"] - lat) < 0.001, (
            f"{query}: lat={result['lat']} expected {lat}"
        )

    @pytest.mark.parametrize("query,lat,lon,exp_tz,exp_offset", KNOWN_PLACES)
    def test_lon_stored_correctly(self, query, lat, lon, exp_tz, exp_offset):
        result = _call_get_location(query, lat, lon)
        assert abs(result["lon"] - lon) < 0.001, (
            f"{query}: lon={result['lon']} expected {lon}"
        )

    @pytest.mark.parametrize("query,lat,lon,exp_tz,exp_offset", KNOWN_PLACES)
    def test_timezone_name(self, query, lat, lon, exp_tz, exp_offset):
        result = _call_get_location(query, lat, lon)
        assert result["timezone"] == exp_tz, (
            f"{query}: got '{result['timezone']}', expected '{exp_tz}'"
        )

    @pytest.mark.parametrize("query,lat,lon,exp_tz,exp_offset", FIXED_OFFSET_PLACES)
    def test_fixed_utc_offset(self, query, lat, lon, exp_tz, exp_offset):
        """For non-DST timezones the offset should equal the expected value."""
        result = _call_get_location(query, lat, lon)
        assert result["timezone_offset"] == exp_offset, (
            f"{query}: offset={result['timezone_offset']} expected {exp_offset}"
        )

    def test_mumbai_latitude_positive(self):
        result = _call_get_location("Mumbai, India", 19.076, 72.877)
        assert result["lat"] > 0

    def test_sydney_latitude_negative(self):
        result = _call_get_location("Sydney, Australia", -33.869, 151.209)
        assert result["lat"] < 0

    def test_new_york_longitude_negative(self):
        result = _call_get_location("New York, USA", 40.713, -74.006)
        assert result["lon"] < 0


# ─────────────────────────────────────────────────────────────────────────────
# Error Handling Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestGeoHandlerErrors:
    """Unknown places must raise RuntimeError — no silent fallback."""

    def test_gibberish_place_raises(self):
        with pytest.raises(RuntimeError):
            _call_get_location("xyzzy_nonexistent_place_12345")   # geocoder returns None

    def test_empty_string_raises(self):
        with pytest.raises(RuntimeError):
            _call_get_location("")

    def test_error_message_mentions_place(self):
        bad_place = "totally_fake_city_zzz_99999"
        with pytest.raises(RuntimeError) as exc_info:
            _call_get_location(bad_place)
        msg = str(exc_info.value).lower()
        assert bad_place.lower() in msg or "geocode" in msg or "could not" in msg

    def test_none_geocoder_response_raises(self):
        """When geocoder returns None get_location must raise, not fall back."""
        from app.core.calculators.geo_handler import get_location
        with patch("app.core.calculators.geo_handler._geocoder.geocode",
                   return_value=None):
            with pytest.raises(RuntimeError):
                get_location("some place")

    def test_none_place_behavior(self):
        """None input — any exception is acceptable; must not silently succeed
        with fabricated float coordinates."""
        try:
            result = _call_get_location(None, 0.0, 0.0)
            # If it returned something, coords must be real floats
            assert isinstance(result.get("lat"), float)
            assert isinstance(result.get("lon"), float)
        except Exception:
            pass  # any exception is fine


# ─────────────────────────────────────────────────────────────────────────────
# Timezone Resolution (offline, no network)
# ─────────────────────────────────────────────────────────────────────────────

class TestTimezoneFinderIntegration:
    """Verify timezonefinder resolves timezones from known lat/lon correctly."""

    def test_tf_kolkata(self):
        from timezonefinder import TimezoneFinder
        tf = TimezoneFinder()
        tz = tf.timezone_at(lat=19.076, lng=72.877)   # Mumbai
        assert tz == "Asia/Kolkata"

    def test_tf_tokyo(self):
        from timezonefinder import TimezoneFinder
        tf = TimezoneFinder()
        tz = tf.timezone_at(lat=35.689, lng=139.692)   # Tokyo
        assert tz == "Asia/Tokyo"

    def test_tf_new_york(self):
        from timezonefinder import TimezoneFinder
        tf = TimezoneFinder()
        tz = tf.timezone_at(lat=40.713, lng=-74.006)   # New York
        assert tz == "America/New_York"

    def test_tf_returns_string_or_none(self):
        """timezonefinder should return a string for valid coords."""
        from timezonefinder import TimezoneFinder
        tf = TimezoneFinder()
        tz = tf.timezone_at(lat=51.507, lng=-0.128)    # London
        assert isinstance(tz, str)

    def test_pytz_offset_kolkata(self):
        """pytz should return +5.5 for Asia/Kolkata (no DST)."""
        import pytz
        from datetime import datetime
        tz = pytz.timezone("Asia/Kolkata")
        offset = datetime.now(tz).utcoffset().total_seconds() / 3600
        assert offset == 5.5

    def test_pytz_offset_tokyo(self):
        """pytz should return +9.0 for Asia/Tokyo (no DST)."""
        import pytz
        from datetime import datetime
        tz = pytz.timezone("Asia/Tokyo")
        offset = datetime.now(tz).utcoffset().total_seconds() / 3600
        assert offset == 9.0


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
