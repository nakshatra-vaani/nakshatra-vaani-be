"""
test_panchanga.py
=================
Unit tests for app/core/analysis/panchanga.py.

Covers:
  - Tithi computation (30 tithis from Moon-Sun elongation)
  - Nakshatra computation (27 nakshatras)
  - Yoga computation (27 yogas)
  - Karana computation
  - Vara (weekday) detection
  - Inauspicious period computation
  - Full panchanga integration
  - From-planets convenience wrapper
  - Edge cases: boundary values, midnight, equator

Run:
    pytest app/tests/test_panchanga.py -v
"""
from __future__ import annotations

import sys, os
from datetime import datetime
from typing import Any, Dict

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.panchanga import (
    compute_panchanga,
    compute_panchanga_from_planets,
    NAKSHATRA_NAMES,
    TITHI_NAMES,
    TITHI_SPAN,
    NAKSHATRA_SPAN,
    YOGA_SPAN,
    KARANA_SPAN,
)

# Try to import VARA_NAMES; fall back to a local constant if not exported
try:
    from app.core.analysis.panchanga import VARA_NAMES
except ImportError:
    VARA_NAMES = ["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

# IST: 2024-04-14 10:00 (a Sunday)
DT_SUNDAY = datetime(2024, 4, 14, 10, 0)
# Moon ~60°, Sun ~0° → elongation ~60° → tithi index 5 (Shukla Panchami)
MOON_60 = 60.0
SUN_0 = 0.0

# Delhi defaults
LAT, LON = 28.6139, 77.2090


# ===========================================================================
# Tithi tests
# ===========================================================================

class TestTithi:
    def test_tithi_name_present(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert "tithi" in p
        assert "tithi_name" in p["tithi"]
        assert p["tithi"]["tithi_name"] in TITHI_NAMES

    def test_tithi_number_range(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert 1 <= p["tithi"]["tithi_number"] <= 30

    def test_amavasya(self):
        """Moon conjunct Sun → Amavasya (tithi 30)."""
        p = compute_panchanga(0.0, 0.0, DT_SUNDAY, LAT, LON)
        # Very close elongation → tithi ~1 (start of Shukla)
        assert p["tithi"]["tithi_number"] in (30, 1)

    def test_purnima(self):
        """Moon 180° ahead of Sun → Purnima."""
        p = compute_panchanga(180.0, 0.0, DT_SUNDAY, LAT, LON)
        # int(180/12)+1 = 16 in the implementation (tithi boundary)
        assert p["tithi"]["tithi_number"] in (15, 16)

    @pytest.mark.parametrize("elongation,expected_tithi", [
        (12.0, 2), (24.0, 3), (36.0, 4), (180.0, 16),
    ])
    def test_tithi_from_elongation(self, elongation, expected_tithi):
        """tithi_number = int(elongation / 12) + 1."""
        p = compute_panchanga(elongation, 0.0, DT_SUNDAY, LAT, LON)
        assert p["tithi"]["tithi_number"] == expected_tithi

    def test_tithi_classification_present(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        # Has tithi_type field (Nanda/Bhadra/Jaya/Rikta/Purna)
        tithi = p["tithi"]
        assert "tithi_type" in tithi


# ===========================================================================
# Nakshatra tests
# ===========================================================================

class TestNakshatra:
    def test_nakshatra_name_present(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert "nakshatra" in p
        assert "nakshatra_name" in p["nakshatra"]
        assert p["nakshatra"]["nakshatra_name"] in NAKSHATRA_NAMES

    def test_nakshatra_index_range(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert 1 <= p["nakshatra"]["nakshatra_number"] <= 27

    def test_pada_range(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert 1 <= p["nakshatra"]["pada"] <= 4

    @pytest.mark.parametrize("moon_lon,expected_nak", [
        (0.0, "Ashwini"),     # 0° → Ashwini
        (13.34, "Bharani"),   # 13°20′ → Bharani
    ])
    def test_specific_nakshatras(self, moon_lon, expected_nak):
        p = compute_panchanga(moon_lon, SUN_0, DT_SUNDAY, LAT, LON)
        assert p["nakshatra"]["nakshatra_name"] == expected_nak

    def test_all_27_nakshatras_reachable(self):
        """Sweeping 0-360 in 13.34 steps should hit all 27 nakshatras."""
        seen = set()
        for i in range(27):
            lon = i * NAKSHATRA_SPAN + 1.0
            p = compute_panchanga(lon, 0.0, DT_SUNDAY, LAT, LON)
            seen.add(p["nakshatra"]["nakshatra_name"])
        assert len(seen) == 27


# ===========================================================================
# Yoga tests
# ===========================================================================

class TestYoga:
    def test_yoga_present(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert "yoga" in p
        assert "yoga_name" in p["yoga"]

    def test_yoga_index_range(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert 1 <= p["yoga"]["yoga_number"] <= 27

    def test_yoga_changes_with_sun_moon(self):
        """Yoga = (Sun_lon + Moon_lon) / 13°20', so it changes with both."""
        p1 = compute_panchanga(60.0, 0.0, DT_SUNDAY, LAT, LON)
        p2 = compute_panchanga(60.0, 100.0, DT_SUNDAY, LAT, LON)
        # With different sun positions, yoga should likely differ
        assert p1["yoga"]["yoga_number"] != p2["yoga"]["yoga_number"]


# ===========================================================================
# Karana tests
# ===========================================================================

class TestKarana:
    def test_karana_present(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert "karana" in p
        assert "karana_name" in p["karana"]

    def test_karana_index_range(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert 1 <= p["karana"]["karana_number"] <= 60


# ===========================================================================
# Vara (weekday) tests
# ===========================================================================

class TestVara:
    def test_vara_name_matches_day(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert p["vara"]["vara_name"] == "Sunday"

    def test_monday(self):
        dt_mon = datetime(2024, 4, 15, 10, 0)
        p = compute_panchanga(MOON_60, SUN_0, dt_mon, LAT, LON)
        assert p["vara"]["vara_name"] == "Monday"

    def test_vara_weekday_index(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert "vara_number" in p["vara"]


# ===========================================================================
# Inauspicious periods
# ===========================================================================

class TestInauspicious:
    def test_inauspicious_periods_present(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert "inauspicious_periods" in p
        ip = p["inauspicious_periods"]
        assert "rahu_kalam" in ip
        assert "yamagandam" in ip
        assert "gulika_kalam" in ip

    def test_rahu_kalam_has_start_end(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        rk = p["inauspicious_periods"]["rahu_kalam"]
        assert "start" in rk
        assert "end" in rk


# ===========================================================================
# Full integration
# ===========================================================================

class TestFullPanchanga:
    def test_all_five_limbs_present(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert "tithi" in p
        assert "nakshatra" in p
        assert "yoga" in p
        assert "karana" in p
        assert "vara" in p

    def test_summary_present(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert "summary" in p
        assert isinstance(p["summary"], str)
        assert len(p["summary"]) > 10

    def test_input_echo(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON)
        assert "input" in p
        assert p["input"]["moon_longitude"] == pytest.approx(60.0, abs=0.1)
        assert p["input"]["sun_longitude"] == pytest.approx(0.0, abs=0.1)

    def test_from_planets_wrapper(self):
        """compute_panchanga_from_planets extracts Moon/Sun from dict."""
        planets = {
            "Moon": {"longitude": 90.0},
            "Sun": {"longitude": 30.0},
        }
        p = compute_panchanga_from_planets(planets, DT_SUNDAY, LAT, LON)
        assert p["input"]["moon_longitude"] == pytest.approx(90.0, abs=0.1)
        assert p["input"]["sun_longitude"] == pytest.approx(30.0, abs=0.1)


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_zero_longitudes(self):
        p = compute_panchanga(0.0, 0.0, DT_SUNDAY, LAT, LON)
        assert "tithi" in p

    def test_max_longitudes(self):
        p = compute_panchanga(359.99, 359.99, DT_SUNDAY, LAT, LON)
        assert "tithi" in p

    def test_equator_location(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, 0.0, 0.0)
        assert "inauspicious_periods" in p

    def test_different_tz_offset(self):
        p = compute_panchanga(MOON_60, SUN_0, DT_SUNDAY, LAT, LON, tz_offset_hours=0.0)
        assert "vara" in p

    @pytest.mark.parametrize("lon", [0.0, 45.0, 90.0, 135.0, 180.0, 225.0, 270.0, 315.0])
    def test_consistent_structure_across_longitudes(self, lon):
        p = compute_panchanga(lon, 0.0, DT_SUNDAY, LAT, LON)
        assert all(k in p for k in ("tithi", "nakshatra", "yoga", "karana", "vara"))
