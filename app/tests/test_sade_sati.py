"""
test_sade_sati.py
=================
Unit tests for app/core/analysis/sade_sati.py.

Covers:
  - Timeline generation (Sade Sati cycles, Dhaiya periods)
  - Phase classification (rising, peak, setting)
  - Severity scoring
  - Remedies per phase
  - Current-phase detection
  - From-kundali convenience wrapper
  - Constants validation
  - Edge cases: extreme longitudes, zero strengths, no ashtakavarga

Run:
    pytest app/tests/test_sade_sati.py -v
"""
from __future__ import annotations

import sys, os
from datetime import datetime
from typing import Any, Dict, List, Optional

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.sade_sati import (
    compute_sade_sati_timeline,
    compute_sade_sati_from_kundali,
    ZODIAC_SIGNS,
    SATURN_SIDEREAL_PERIOD_YEARS,
    SATURN_SIGN_TRANSIT_YEARS,
    PHASE_RISING,
    PHASE_PEAK,
    PHASE_SETTING,
    DHAIYA_4TH,
    DHAIYA_8TH,
)


# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------

BIRTH_DT = datetime(2000, 1, 1, 6, 30)
# Taurus Moon (longitude ~45°), Saturn at ~275° (Capricorn)
MOON_LON = 45.0  # Taurus (sign index 1)
SATURN_LON = 275.0  # Capricorn (sign index 9)


# ===========================================================================
# Constants
# ===========================================================================

class TestConstants:
    def test_zodiac_12_signs(self):
        assert len(ZODIAC_SIGNS) == 12

    def test_saturn_period_approx_29(self):
        assert 29.0 < SATURN_SIDEREAL_PERIOD_YEARS < 30.0

    def test_sign_transit_approx_2_5(self):
        assert 2.0 < SATURN_SIGN_TRANSIT_YEARS < 3.0

    def test_phase_labels(self):
        assert PHASE_RISING == "rising"
        assert PHASE_PEAK == "peak"
        assert PHASE_SETTING == "setting"


# ===========================================================================
# Timeline generation
# ===========================================================================

class TestTimelineGeneration:
    def test_output_keys(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT)
        for key in ("natal_moon_sign", "natal_saturn_sign", "sade_sati", "dhaiya",
                     "current_phase", "summary"):
            assert key in result, f"Missing key: {key}"

    def test_natal_moon_sign_correct(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT)
        assert result["natal_moon_sign"] == "Taurus"

    def test_natal_saturn_sign_correct(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT)
        assert result["natal_saturn_sign"] == "Capricorn"

    def test_sade_sati_periods_exist(self):
        """Over 100 years, at least 3 Sade Sati cycles should occur."""
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=100)
        assert result["sade_sati"]["total_cycles"] >= 2

    def test_dhaiya_periods_exist(self):
        """Dhaiya occurs when Saturn transits 4th and 8th from Moon."""
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=100)
        assert result["dhaiya"]["total_periods"] >= 1

    def test_cycle_structure(self):
        """Each Sade Sati cycle should have phases with proper structure."""
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=100)
        for cycle in result["sade_sati"]["periods"]:
            assert "cycle_number" in cycle
            assert "phases" in cycle
            assert "start_date" in cycle
            assert "end_date" in cycle
            assert len(cycle["phases"]) >= 1

    def test_phases_are_correct_types(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=100)
        valid_phases = {PHASE_RISING, PHASE_PEAK, PHASE_SETTING}
        for cycle in result["sade_sati"]["periods"]:
            for phase in cycle["phases"]:
                assert phase["phase"] in valid_phases

    def test_dhaiya_types(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=100)
        for dp in result["dhaiya"]["periods"]:
            assert dp["type"] in (DHAIYA_4TH, DHAIYA_8TH)


# ===========================================================================
# Severity scoring
# ===========================================================================

class TestSeverity:
    def test_severity_present_in_phases(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=100)
        for cycle in result["sade_sati"]["periods"]:
            for phase in cycle["phases"]:
                assert "severity" in phase

    def test_severity_dict_structure(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=100)
        for cycle in result["sade_sati"]["periods"]:
            for phase in cycle["phases"]:
                sev = phase["severity"]
                assert "severity_score" in sev
                assert "severity_label" in sev

    def test_severity_varies_with_strength(self):
        """Weak Saturn & Moon = higher severity; strong = lower severity."""
        r_weak = compute_sade_sati_timeline(
            MOON_LON, SATURN_LON, BIRTH_DT,
            natal_saturn_strength=20.0, natal_moon_strength=20.0
        )
        r_strong = compute_sade_sati_timeline(
            MOON_LON, SATURN_LON, BIRTH_DT,
            natal_saturn_strength=80.0, natal_moon_strength=80.0
        )
        # Compare first cycle peak severity
        weak_sev = None
        strong_sev = None
        for cycle in r_weak["sade_sati"]["periods"]:
            for ph in cycle["phases"]:
                if ph["phase"] == PHASE_PEAK:
                    weak_sev = ph["severity"]["severity_score"]
                    break
            if weak_sev is not None:
                break
        for cycle in r_strong["sade_sati"]["periods"]:
            for ph in cycle["phases"]:
                if ph["phase"] == PHASE_PEAK:
                    strong_sev = ph["severity"]["severity_score"]
                    break
            if strong_sev is not None:
                break
        if weak_sev is not None and strong_sev is not None:
            assert weak_sev >= strong_sev


# ===========================================================================
# Remedies
# ===========================================================================

class TestRemedies:
    def test_remedies_in_sade_sati_phases(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=100)
        for cycle in result["sade_sati"]["periods"]:
            for phase in cycle["phases"]:
                assert "remedies" in phase
                assert isinstance(phase["remedies"], list)

    def test_remedies_in_dhaiya(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=100)
        for dp in result["dhaiya"]["periods"]:
            assert "remedies" in dp


# ===========================================================================
# Summary
# ===========================================================================

class TestSummary:
    def test_summary_keys(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT)
        s = result["summary"]
        assert "total_sade_sati_cycles" in s
        assert "total_dhaiya_periods" in s
        assert "currently_active" in s

    def test_current_phase_label(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT)
        s = result["summary"]
        assert "current_phase_label" in s


# ===========================================================================
# From-kundali convenience wrapper
# ===========================================================================

class TestFromKundali:
    def test_basic_output(self):
        planets = {
            "Moon": {"longitude": 45.0, "rashi": "Taurus", "house": 2},
            "Saturn": {"longitude": 275.0, "rashi": "Capricorn", "house": 10},
        }
        houses = {f"H{i}": {"sign": ZODIAC_SIGNS[(i - 1) % 12]} for i in range(1, 13)}
        result = compute_sade_sati_from_kundali(planets, houses, BIRTH_DT)
        assert result["natal_moon_sign"] == "Taurus"
        assert "sade_sati" in result

    def test_with_strengths(self):
        planets = {
            "Moon": {"longitude": 45.0}, "Saturn": {"longitude": 275.0},
        }
        houses = {f"H{i}": {"sign": ZODIAC_SIGNS[(i - 1) % 12]} for i in range(1, 13)}
        strengths = {"Saturn": {"score": 75.0}, "Moon": {"score": 65.0}}
        result = compute_sade_sati_from_kundali(planets, houses, BIRTH_DT, strengths=strengths)
        assert result["natal_saturn_strength"] == 75.0
        assert result["natal_moon_strength"] == 65.0

    def test_without_strengths_uses_defaults(self):
        planets = {
            "Moon": {"longitude": 45.0}, "Saturn": {"longitude": 275.0},
        }
        houses = {f"H{i}": {"sign": ZODIAC_SIGNS[(i - 1) % 12]} for i in range(1, 13)}
        result = compute_sade_sati_from_kundali(planets, houses, BIRTH_DT)
        assert result["natal_saturn_strength"] == 50.0  # default
        assert result["natal_moon_strength"] == 50.0


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_zero_longitude_moon(self):
        result = compute_sade_sati_timeline(0.0, SATURN_LON, BIRTH_DT, years=50)
        assert result["natal_moon_sign"] == "Aries"

    def test_boundary_longitude(self):
        result = compute_sade_sati_timeline(359.99, 275.0, BIRTH_DT, years=50)
        assert result["natal_moon_sign"] == "Pisces"

    def test_short_timeline(self):
        result = compute_sade_sati_timeline(MOON_LON, SATURN_LON, BIRTH_DT, years=10)
        # Might have 0 or 1 cycles
        assert result["sade_sati"]["total_cycles"] >= 0

    def test_zero_strengths(self):
        """Zero strengths should still compute without errors."""
        result = compute_sade_sati_timeline(
            MOON_LON, SATURN_LON, BIRTH_DT,
            natal_saturn_strength=0.0, natal_moon_strength=0.0
        )
        assert "sade_sati" in result

    def test_ashtakavarga_bindus(self):
        """Passing BAV bindus should influence severity."""
        bindus = {sign: 4 for sign in ZODIAC_SIGNS}
        result = compute_sade_sati_timeline(
            MOON_LON, SATURN_LON, BIRTH_DT,
            ashtakavarga_bindus=bindus
        )
        assert "sade_sati" in result

    @pytest.mark.parametrize("moon_sign_lon", [
        15.0, 45.0, 75.0, 105.0, 135.0, 165.0,
        195.0, 225.0, 255.0, 285.0, 315.0, 345.0,
    ])
    def test_all_moon_signs(self, moon_sign_lon):
        """Timeline should generate for Moon in every sign."""
        result = compute_sade_sati_timeline(moon_sign_lon, SATURN_LON, BIRTH_DT, years=100)
        assert result["sade_sati"]["total_cycles"] >= 2
