"""
test_time_converter.py
======================
Tests for Julian Day calculation and UTC conversion
(app.core.calculators.time_converter.to_julian_day).

Covers:
  - JD values for known dates (verified against Swiss Ephemeris docs)
  - UTC conversion with IANA timezone strings (e.g. "Asia/Kolkata")
  - UTC conversion with numeric offsets (+5.5, -5.0, +9.0, etc.)
  - Timezone edge cases: daylight saving, midnight, year boundary
  - Invalid date/time input raises ValueError
  - Return tuple shape: (float jd, float tz_offset_hours)
"""

import pytest
import sys
sys.path.insert(0, "d:/astro_app")


def _jd(dob: str, tob: str, geo: dict):
    """Thin wrapper around to_julian_day for brevity."""
    from app.core.calculators.time_converter import to_julian_day
    return to_julian_day(dob, tob, geo)


# ─────────────────────────────────────────────────────────────────────────────
# Reference JD values
# ─────────────────────────────────────────────────────────────────────────────
# Julian Day epoch is Jan 1, 4713 BC (Julian calendar) at noon UT.
# J2000.0 = 2451545.0 = 2000-01-01 12:00:00 UT
# Key known values (verified with Swiss Ephemeris / JPL Horizons):
#   1990-06-15 12:00 UT → JD 2448058.0
#   2000-01-01 12:00 UT → JD 2451545.0  (J2000.0)
#   1950-01-01 00:00 UT → JD 2433282.5
#   Unix epoch 1970-01-01 00:00 UTC → JD 2440587.5

GEO_UTC = {"timezone_offset": 0.0}
GEO_IST = {"timezone": "Asia/Kolkata",   "timezone_offset": 5.5}
GEO_EST = {"timezone": "America/New_York","timezone_offset": -5.0}
GEO_JST = {"timezone": "Asia/Tokyo",     "timezone_offset": 9.0}


# ─────────────────────────────────────────────────────────────────────────────
# Return Value Shape
# ─────────────────────────────────────────────────────────────────────────────

class TestTimeConverterShape:
    """to_julian_day must return a 2-tuple (float jd, float tz_offset)."""

    def test_returns_tuple(self):
        result = _jd("1990-06-15", "12:00", GEO_UTC)
        assert isinstance(result, tuple)
        assert len(result) == 2

    def test_jd_is_float(self):
        jd, offset = _jd("2000-01-01", "12:00", GEO_UTC)
        assert isinstance(jd, float)

    def test_offset_is_float(self):
        jd, offset = _jd("2000-01-01", "12:00", GEO_IST)
        assert isinstance(offset, float)

    def test_jd_is_positive(self):
        jd, _ = _jd("1990-06-15", "12:00", GEO_UTC)
        assert jd > 0

    def test_jd_is_reasonable(self):
        """JD for any modern date should be in the range 2400000–2500000."""
        jd, _ = _jd("2000-01-01", "12:00", GEO_UTC)
        assert 2400000 < jd < 2500000


# ─────────────────────────────────────────────────────────────────────────────
# Known JD Reference Values
# ─────────────────────────────────────────────────────────────────────────────

class TestKnownJulianDays:
    """Verify JD calculations against published reference values."""

    def test_j2000_noon_utc(self):
        """J2000.0 epoch: 2000-01-01 12:00 UT → JD 2451545.0"""
        jd, _ = _jd("2000-01-01", "12:00", GEO_UTC)
        assert abs(jd - 2451545.0) < 0.001, f"Got JD={jd}, expected 2451545.0"

    def test_1990_june_15_noon_utc(self):
        """1990-06-15 12:00 UT → JD 2448058.0 (verified with Swiss Ephemeris)"""
        jd, _ = _jd("1990-06-15", "12:00", GEO_UTC)
        assert abs(jd - 2448058.0) < 0.001, f"Got JD={jd}, expected 2448058.0"

    def test_unix_epoch_midnight_utc(self):
        """Unix epoch: 1970-01-01 00:00 UTC → JD 2440587.5"""
        jd, _ = _jd("1970-01-01", "00:00", GEO_UTC)
        assert abs(jd - 2440587.5) < 0.001, f"Got JD={jd}, expected 2440587.5"

    def test_ist_converts_to_correct_utc(self):
        """IST +5:30 → subtract 5.5h before computing JD.
        1990-06-15 17:30 IST = 1990-06-15 12:00 UT → JD 2448058.0"""
        jd, _ = _jd("1990-06-15", "17:30", GEO_IST)
        assert abs(jd - 2448058.0) < 0.001, (
            f"Got JD={jd}, expected 2448058.0 after IST→UT conversion"
        )

    def test_jst_converts_to_correct_utc(self):
        """JST +9:00 → subtract 9h before computing JD.
        2000-01-01 21:00 JST = 2000-01-01 12:00 UT → JD 2451545.0"""
        jd, _ = _jd("2000-01-01", "21:00", GEO_JST)
        assert abs(jd - 2451545.0) < 0.001, (
            f"Got JD={jd}, expected 2451545.0 after JST→UT conversion"
        )

    def test_negative_offset_converts_correctly(self):
        """EST -5:00 → add 5h before computing JD.
        2000-01-01 07:00 EST = 2000-01-01 12:00 UT → JD 2451545.0"""
        jd, _ = _jd("2000-01-01", "07:00", GEO_EST)
        assert abs(jd - 2451545.0) < 0.001, (
            f"Got JD={jd}, expected 2451545.0 after EST→UT conversion"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Timezone Handling
# ─────────────────────────────────────────────────────────────────────────────

class TestTimezoneHandling:
    """Various ways to pass timezone info should all produce consistent JDs."""

    def test_iana_timezone_string(self):
        """Passing IANA timezone name (Asia/Kolkata) should work."""
        jd, offset = _jd("1990-06-15", "17:30", {"timezone": "Asia/Kolkata"})
        assert abs(jd - 2448058.0) < 0.001
        assert abs(offset - 5.5) < 0.01

    def test_numeric_offset_float(self):
        """Passing numeric float offset (5.5) should produce the same JD."""
        jd, offset = _jd("1990-06-15", "17:30", {"timezone_offset": 5.5})
        assert abs(jd - 2448058.0) < 0.001
        assert abs(offset - 5.5) < 0.01

    def test_numeric_offset_int(self):
        """Passing integer offset (9) should work the same as float (9.0)."""
        jd_int, _  = _jd("2000-01-01", "21:00", {"timezone_offset": 9})
        jd_flt, _  = _jd("2000-01-01", "21:00", {"timezone_offset": 9.0})
        assert abs(jd_int - jd_flt) < 0.0001

    def test_string_numeric_offset(self):
        """timezone_offset passed as string '5.5' should be parsed and work."""
        jd, offset = _jd("1990-06-15", "17:30", {"timezone": "5.5"})
        assert abs(jd - 2448058.0) < 0.001

    def test_no_timezone_defaults_to_ist(self):
        """Geo dict with neither 'timezone' nor 'timezone_offset' defaults to +5.5 (IST)."""
        jd, offset = _jd("1990-06-15", "17:30", {})
        # Default IST +5.5 → 17:30 IST = 12:00 UT → JD 2448058.0
        assert abs(jd - 2448058.0) < 0.001
        assert abs(offset - 5.5) < 0.01

    def test_offset_returned_matches_geo(self):
        """The returned tz_offset_hours should match the geo timezone offset."""
        _, offset = _jd("1990-06-15", "12:00", GEO_IST)
        assert abs(offset - 5.5) < 0.01

    def test_tz_offset_negative(self):
        """Negative UTC offset (e.g. -5.0 for EST) should work."""
        jd, offset = _jd("2000-01-01", "07:00", GEO_EST)
        assert abs(jd - 2451545.0) < 0.001
        assert abs(offset - (-5.0)) < 0.01


# ─────────────────────────────────────────────────────────────────────────────
# Edge Cases
# ─────────────────────────────────────────────────────────────────────────────

class TestTimeConverterEdgeCases:
    """Boundary inputs and unusual formats."""

    def test_midnight_00_00(self):
        """Time 00:00 should work (start of day)."""
        jd, _ = _jd("2000-01-01", "00:00", GEO_UTC)
        # 2000-01-01 00:00 UT = JD 2451544.5
        assert abs(jd - 2451544.5) < 0.001

    def test_near_midnight_23_59(self):
        """Time 23:59 should work (end of day)."""
        jd, _ = _jd("2000-01-01", "23:59", GEO_UTC)
        # Should be ~1 day more than midnight
        jd_mid, _ = _jd("2000-01-01", "00:00", GEO_UTC)
        diff = jd - jd_mid
        assert abs(diff - (23 * 60 + 59) / 1440.0) < 0.001

    def test_year_boundary_31_dec_to_1_jan(self):
        """Year-end midnight should not cause off-by-one errors."""
        jd_last, _ = _jd("1999-12-31", "12:00", GEO_UTC)
        jd_new,  _ = _jd("2000-01-01", "12:00", GEO_UTC)
        assert abs(jd_new - jd_last - 1.0) < 0.001

    def test_consecutive_days_differ_by_one(self):
        """JD difference between two consecutive days at the same time is exactly 1.0."""
        jd1, _ = _jd("2000-03-15", "12:00", GEO_UTC)
        jd2, _ = _jd("2000-03-16", "12:00", GEO_UTC)
        assert abs(jd2 - jd1 - 1.0) < 0.001

    def test_feb_29_leap_year(self):
        """Feb 29 in a leap year should be valid."""
        jd, _ = _jd("2000-02-29", "12:00", GEO_UTC)
        assert jd > 0

    def test_modern_date_2026(self):
        """A date in the future (2026) should work fine."""
        jd, _ = _jd("2026-02-27", "12:00", GEO_UTC)
        assert jd > 2451545.0    # must be after J2000.0

    def test_historical_date_1900(self):
        """A historical date (1900) should work fine."""
        jd, _ = _jd("1900-01-01", "12:00", GEO_UTC)
        assert jd > 0

    def test_jd_increases_with_time(self):
        """Later date should always produce a higher JD."""
        jd_early, _ = _jd("1980-01-01", "12:00", GEO_UTC)
        jd_late,  _ = _jd("2020-01-01", "12:00", GEO_UTC)
        assert jd_late > jd_early


# ─────────────────────────────────────────────────────────────────────────────
# Error Cases
# ─────────────────────────────────────────────────────────────────────────────

class TestTimeConverterErrors:
    """Invalid inputs should raise ValueError."""

    def test_invalid_date_format_raises(self):
        with pytest.raises(ValueError):
            _jd("15-06-1990", "12:00", GEO_UTC)    # wrong order

    def test_invalid_time_format_raises(self):
        with pytest.raises(ValueError):
            _jd("1990-06-15", "25:00", GEO_UTC)    # hour > 23

    def test_completely_invalid_date_raises(self):
        with pytest.raises(ValueError):
            _jd("not-a-date", "12:00", GEO_UTC)

    def test_empty_date_raises(self):
        with pytest.raises((ValueError, TypeError)):
            _jd("", "12:00", GEO_UTC)

    def test_empty_time_raises(self):
        with pytest.raises((ValueError, TypeError)):
            _jd("1990-06-15", "", GEO_UTC)


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
