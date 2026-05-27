"""
test_ashtottari_dasha.py
========================
Unit tests for app/core/analysis/ashtottari_dasha.py.

Covers:
  - 108-year cycle constant validation
  - Nakshatra-to-lord mapping (28-nak system)
  - Applicability check (Rahu in kendra/trikona from lagna lord)
  - Dasha timeline generation: balance, maha/antardasha structure
  - From-components convenience wrapper
  - Edge cases: boundary longitudes, missing planets, non-applicable charts

Run:
    pytest app/tests/test_ashtottari_dasha.py -v
"""
from __future__ import annotations

import sys, os
from datetime import datetime
from typing import Any, Dict, List, Optional

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.ashtottari_dasha import (
    ASHTOTTARI_SEQUENCE,
    TOTAL_CYCLE_YEARS,
    DAYS_PER_YEAR,
    generate_ashtottari_dasha,
    generate_ashtottari_from_components,
    is_ashtottari_applicable,
)


# ---------------------------------------------------------------------------
# Fixture helpers
# ---------------------------------------------------------------------------

_SIGN_LORDS = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury", "Cancer": "Moon",
    "Leo": "Sun", "Virgo": "Mercury", "Libra": "Venus", "Scorpio": "Mars",
    "Sagittarius": "Jupiter", "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
}

def _planet(rashi: str, house: int, lon: float = 15.0) -> Dict[str, Any]:
    sign_idx = [
        "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
        "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
    ].index(rashi)
    return {
        "longitude": sign_idx * 30 + lon,
        "rashi": rashi,
        "house": house,
        "is_exalted": False,
        "is_debilitated": False,
    }

def _house(sign: str, planets: Optional[List[str]] = None) -> Dict[str, Any]:
    return {"sign": sign, "lord": _SIGN_LORDS[sign], "planets": planets or []}

def _mk_chart(*, lagna: str = "Aries", rahu_house: int = 1, rahu_rashi: str = "Aries",
               moon_lon: float = 45.0) -> tuple:
    """Return (planets, houses, moon_lon)."""
    planets = {
        "Sun":     _planet("Leo", 5),
        "Moon":    _planet("Taurus", 2, moon_lon % 30),
        "Mars":    _planet("Aries", 1),
        "Mercury": _planet("Virgo", 6),
        "Jupiter": _planet("Cancer", 4),
        "Venus":   _planet("Taurus", 2),
        "Saturn":  _planet("Capricorn", 10),
        "Rahu":    _planet(rahu_rashi, rahu_house),
        "Ketu":    _planet("Sagittarius", 9),
    }
    signs = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
             "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
    houses = {}
    for i in range(12):
        idx = signs.index(lagna)
        sign = signs[(idx + i) % 12]
        hkey = f"H{i+1}"
        pl = [p for p, pd in planets.items() if pd["house"] == i + 1]
        houses[hkey] = {"sign": sign, "lord": _SIGN_LORDS[sign], "planets": pl}
    return planets, houses, moon_lon


BIRTH_DT = datetime(2000, 1, 1, 6, 30)


# ===========================================================================
# Constants
# ===========================================================================

class TestConstants:
    def test_total_cycle_is_108(self):
        assert TOTAL_CYCLE_YEARS == 108

    def test_sequence_sums_to_108(self):
        assert sum(e["years"] for e in ASHTOTTARI_SEQUENCE) == 108

    def test_sequence_length_is_8(self):
        assert len(ASHTOTTARI_SEQUENCE) == 8

    def test_sequence_planet_names(self):
        names = [e["name"] for e in ASHTOTTARI_SEQUENCE]
        assert "Ketu" not in names  # Ketu excluded from Ashtottari
        assert "Sun" in names
        assert "Rahu" in names

    def test_days_per_year_constant(self):
        assert DAYS_PER_YEAR == pytest.approx(365.2425, abs=0.001)


# ===========================================================================
# Applicability check
# ===========================================================================

class TestApplicability:
    def test_rahu_kendra_applicable(self):
        """Rahu in H1 (kendra from lagna lord Mars H1) → applicable."""
        planets, houses, _ = _mk_chart(lagna="Aries", rahu_house=1, rahu_rashi="Aries")
        result = is_ashtottari_applicable(planets, houses)
        assert result["applicable"] is True
        assert "Kendra" in result["reason"] or "Trikona" in result["reason"]

    def test_rahu_trikona_applicable(self):
        """Rahu in H5 (trikona from lagna lord) → applicable."""
        planets, houses, _ = _mk_chart(lagna="Aries", rahu_house=5, rahu_rashi="Leo")
        result = is_ashtottari_applicable(planets, houses)
        assert result["applicable"] is True

    def test_rahu_non_kendra_non_trikona(self):
        """Rahu in H6 from lagna lord → not applicable."""
        planets, houses, _ = _mk_chart(lagna="Aries", rahu_house=6, rahu_rashi="Virgo")
        result = is_ashtottari_applicable(planets, houses)
        assert result["applicable"] is False
        assert "not" in result["reason"].lower()

    def test_result_keys(self):
        planets, houses, _ = _mk_chart()
        result = is_ashtottari_applicable(planets, houses)
        for key in ("applicable", "lagna_sign", "lagna_lord", "rahu_house", "reason"):
            assert key in result


# ===========================================================================
# Dasha generation
# ===========================================================================

class TestDashaGeneration:
    def test_basic_output_keys(self):
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        for key in ("system", "total_cycle_years", "nakshatra_27", "nakshatra_28",
                     "nakshatra_name", "starting_lord", "balance_years", "ashtottari_dasha"):
            assert key in result, f"Missing key: {key}"

    def test_system_name(self):
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        assert result["system"] == "Ashtottari"

    def test_total_cycle_in_output(self):
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        assert result["total_cycle_years"] == 108

    def test_starting_lord_in_sequence(self):
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        valid_lords = {e["name"] for e in ASHTOTTARI_SEQUENCE}
        assert result["starting_lord"] in valid_lords

    def test_mahadashas_not_empty(self):
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        assert len(result["ashtottari_dasha"]) > 0

    def test_first_period_is_balance(self):
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        first = result["ashtottari_dasha"][0]
        assert first["is_balance"] is True
        assert first["lord"] == result["starting_lord"]

    def test_subsequent_periods_not_balance(self):
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        for period in result["ashtottari_dasha"][1:]:
            assert period["is_balance"] is False

    def test_antardashas_present(self):
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        for period in result["ashtottari_dasha"]:
            assert "antardasha" in period
            assert isinstance(period["antardasha"], list)
            assert len(period["antardasha"]) > 0

    def test_all_8_lords_appear(self):
        """Over 108 years all 8 lords should appear."""
        result = generate_ashtottari_dasha(45.0, BIRTH_DT, total_years=108)
        lords = {p["lord"] for p in result["ashtottari_dasha"]}
        expected = {e["name"] for e in ASHTOTTARI_SEQUENCE}
        assert lords == expected

    def test_balance_years_range(self):
        """Balance remaining must be between 0 and the lord's total years."""
        for lon in [0.0, 45.0, 90.0, 180.0, 270.0, 359.9]:
            result = generate_ashtottari_dasha(lon, BIRTH_DT)
            lord = result["starting_lord"]
            lord_years = next(e["years"] for e in ASHTOTTARI_SEQUENCE if e["name"] == lord)
            assert 0 < result["balance_years"] <= lord_years + 0.01

    def test_periods_have_dates(self):
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        for period in result["ashtottari_dasha"]:
            assert "start" in period
            assert "end" in period

    def test_with_chart_data_includes_applicability(self):
        planets, houses, moon_lon = _mk_chart()
        result = generate_ashtottari_dasha(moon_lon, BIRTH_DT, planets=planets, houses=houses)
        assert "applicability" in result
        assert "applicable" in result["applicability"]


# ===========================================================================
# Nakshatra edge cases
# ===========================================================================

class TestNakshatraEdgeCases:
    def test_zero_longitude(self):
        result = generate_ashtottari_dasha(0.0, BIRTH_DT)
        assert result["nakshatra_27"] >= 1
        assert result["nakshatra_28"] >= 1

    def test_max_longitude(self):
        result = generate_ashtottari_dasha(359.99, BIRTH_DT)
        assert result["nakshatra_27"] in range(1, 28)

    @pytest.mark.parametrize("lon", [0.0, 30.0, 60.0, 90.0, 120.0, 150.0,
                                     180.0, 210.0, 240.0, 270.0, 300.0, 330.0])
    def test_sign_boundary_longitudes(self, lon):
        result = generate_ashtottari_dasha(lon, BIRTH_DT)
        assert result["starting_lord"] in {e["name"] for e in ASHTOTTARI_SEQUENCE}


# ===========================================================================
# Convenience wrapper
# ===========================================================================

class TestFromComponents:
    def test_returns_same_system(self):
        result = generate_ashtottari_from_components(45.0, "2000-01-01", "06:30")
        assert result["system"] == "Ashtottari"

    def test_same_as_direct_call(self):
        direct = generate_ashtottari_dasha(120.0, datetime(1990, 6, 15, 12, 0))
        wrapper = generate_ashtottari_from_components(120.0, "1990-06-15", "12:00")
        assert direct["starting_lord"] == wrapper["starting_lord"]
        assert direct["nakshatra_28"] == wrapper["nakshatra_28"]

    def test_with_chart_data(self):
        planets, houses, moon_lon = _mk_chart()
        result = generate_ashtottari_from_components(
            moon_lon, "2000-01-01", "06:30",
            planets=planets, houses=houses,
        )
        assert "applicability" in result


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_very_short_timeline(self):
        """10-year timeline should still produce periods."""
        result = generate_ashtottari_dasha(45.0, BIRTH_DT, total_years=10)
        assert len(result["ashtottari_dasha"]) >= 1
        assert result["ashtottari_dasha"][0]["lord"] == result["starting_lord"]

    def test_antardasha_lords_match_sequence(self):
        """Each antardasha lord should be from the 8-planet sequence."""
        result = generate_ashtottari_dasha(45.0, BIRTH_DT)
        valid = {e["name"] for e in ASHTOTTARI_SEQUENCE}
        for period in result["ashtottari_dasha"]:
            for ad in period["antardasha"]:
                assert ad["lord"] in valid

    def test_no_chart_data_still_works(self):
        """Without planets/houses, applicability should be a default dict."""
        result = generate_ashtottari_dasha(180.0, BIRTH_DT)
        assert result["applicable"] is True  # default when no chart
        assert result["night_birth"] is None
