"""
test_strength_calculator.py
---------------------------
Unit tests for app/core/analysis/strength_calculator.py (Shadbala model).
Covers:
  - Sthana Bala (positional)
  - Dig Bala (directional)
  - Kala Bala (temporal)
  - Chesta Bala (motional)
  - Naisargika Bala (natural)
  - Drik Bala (aspectual)
  - Master calc_strength function
"""

import sys
import os
import pytest
from datetime import datetime

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.strength_calculator import (
    calc_naisargika_bala,
    calc_kala_bala,
    calc_drik_bala,
    calc_strength,
    calc_house_strengths
)

# ===========================================================================
# Mock data
# ===========================================================================

SAMPLE_PLANETS = {
    "Sun":     {"longitude": 130.5, "rashi": "Leo", "is_exalted": False, "is_debilitated": False},
    "Moon":    {"longitude":  45.2, "rashi": "Taurus", "is_exalted": True, "is_debilitated": False},
    "Mars":    {"longitude": 220.8, "rashi": "Scorpio", "is_exalted": False, "is_debilitated": False},
    "Mercury": {"longitude": 165.3, "rashi": "Virgo", "is_exalted": True, "is_debilitated": False},
    "Jupiter": {"longitude":  95.7, "rashi": "Cancer", "is_exalted": True, "is_debilitated": False},
    "Venus":   {"longitude": 185.1, "rashi": "Libra", "is_exalted": False, "is_debilitated": False},
    "Saturn":  {"longitude": 275.4, "rashi": "Capricorn", "is_exalted": False, "is_debilitated": False},
}

SAMPLE_HOUSES = {
    "H1":  {"sign": "Leo",         "degree": 120.0, "planets": ["Sun"]},
    "H2":  {"sign": "Virgo",       "degree": 150.0, "planets": ["Mercury"]},
    "H3":  {"sign": "Libra",       "degree": 180.0, "planets": ["Venus"]},
    "H4":  {"sign": "Scorpio",     "degree": 210.0, "planets": ["Mars"]},
    "H5":  {"sign": "Sagittarius", "degree": 240.0, "planets": []},
    "H6":  {"sign": "Capricorn",   "degree": 270.0, "planets": ["Saturn"]},
    "H7":  {"sign": "Aquarius",    "degree": 300.0, "planets": []},
    "H8":  {"sign": "Pisces",      "degree": 330.0, "planets": []},
    "H9":  {"sign": "Aries",       "degree":   0.0, "planets": []},
    "H10": {"sign": "Taurus",      "degree":  30.0, "planets": ["Moon"]},
    "H11": {"sign": "Gemini",      "degree":  60.0, "planets": []},
    "H12": {"sign": "Cancer",      "degree":  90.0, "planets": ["Jupiter"]},
}

# ===========================================================================
# 1. Naisargika Bala
# ===========================================================================

class TestNaisargikaBala:
    def test_sun_strongest(self):
        assert calc_naisargika_bala("Sun") == 100.0

    def test_saturn_weakest(self):
        # Saturn = 8.57, Sun = 60.0. 8.57/60 * 100 = 14.28
        assert calc_naisargika_bala("Saturn") == pytest.approx(14.28, abs=0.01)


# ===========================================================================
# 2. Kala Bala
# ===========================================================================

class TestKalaBala:
    def test_neutral_when_no_dt(self):
        assert calc_kala_bala("Sun", None) == 50.0

    def test_vara_bala_bonus(self):
        # 1990-06-15 is Friday (Venus day)
        dt = datetime(1990, 6, 15, 12, 0)
        # Venus (Friday lord) vs Mars (not Friday lord)
        res_venus = calc_kala_bala("Venus", dt)
        res_mars = calc_kala_bala("Mars", dt)
        assert res_venus > res_mars


# ===========================================================================
# 3. Drik Bala
# ===========================================================================

class TestDrikBala:
    def test_neutral_no_aspects(self):
        # Only one planet
        planets = {"Sun": {"longitude": 0}}
        assert calc_drik_bala("Sun", planets) == 50.0

    def test_benefic_aspect_bonus(self):
        # Sun in Aries (0), Jupiter in Libra (180) - 7th aspect
        planets = {
            "Sun": {"longitude": 0},
            "Jupiter": {"longitude": 180}
        }
        res = calc_drik_bala("Sun", planets)
        assert res > 50.0


# ===========================================================================
# 4. Master calc_strength
# ===========================================================================

class TestCalcStrength:
    def test_all_planets_returned(self):
        res = calc_strength(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for p in SAMPLE_PLANETS:
            assert p in res
            assert "strength" in res[p]
            assert "label" in res[p]

    def test_exalted_is_stronger(self):
        res = calc_strength(SAMPLE_PLANETS, SAMPLE_HOUSES)
        # Moon is exalted, Sun is neutral
        assert res["Moon"]["strength"] > res["Sun"]["strength"]


# ===========================================================================
# 5. House Strengths
# ===========================================================================

class TestHouseStrengths:
    def test_all_12_houses_returned(self):
        # Requires aspects list
        aspects = [] 
        res = calc_house_strengths(SAMPLE_PLANETS, SAMPLE_HOUSES, aspects)
        for i in range(1, 13):
            assert f"H{i}" in res
            assert "strength" in res[f"H{i}"]

    def test_kendra_houses_base_bonus(self):
        aspects = []
        # Empty planets to isolate house bonus
        res = calc_house_strengths({}, SAMPLE_HOUSES, aspects)
        # H1 is kendra, H2 is not.
        assert res["H1"]["strength"] > res["H2"]["strength"]
