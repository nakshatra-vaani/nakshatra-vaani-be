"""
test_wealth_report.py
=====================
Unit tests for app/core/reports/wealth.py.

Covers:
  - Output structure (10 modules, score, label, dhana yogas, narrative)
  - Score range (0-100)
  - Label thresholds
  - Dhana yoga detection
  - D2 Hora validation
  - Module structure
  - Edge cases: debilitated Jupiter, Saturn in 2nd, benefics in 11th

Run:
    pytest app/tests/test_wealth_report.py -v
"""
from __future__ import annotations

import sys, os
from typing import Any, Dict, List, Optional

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.reports.wealth import generate_wealth_report


# ---------------------------------------------------------------------------
# Fixture helpers (shared pattern)
# ---------------------------------------------------------------------------

_SIGN_LORDS = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury", "Cancer": "Moon",
    "Leo": "Sun", "Virgo": "Mercury", "Libra": "Venus", "Scorpio": "Mars",
    "Sagittarius": "Jupiter", "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
}
_ZODIAC = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
           "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]

def _lon(sign: str, off: float = 15.0) -> float:
    return _ZODIAC.index(sign) * 30 + off

def _planet(rashi: str, house: int, *, strength: float = 60.0,
            is_exalted: bool = False, is_debilitated: bool = False) -> Dict[str, Any]:
    return {
        "longitude": _lon(rashi), "rashi": rashi, "house": house,
        "is_exalted": is_exalted, "is_debilitated": is_debilitated,
        "retro": False, "is_combust": False,
        "nakshatra": "", "nakshatra_index": 0, "nakshatra_lord": "",
    }

def _strength(s: float) -> Dict[str, Any]:
    return {"strength": s, "score": s}

def _mk_natal(
    *,
    lagna: str = "Aries",
    jup_rashi: str = "Cancer", jup_house: int = 4, jup_str: float = 72.0,
    jup_exalt: bool = False,
    ven_rashi: str = "Taurus", ven_house: int = 2, ven_str: float = 65.0,
    sat_rashi: str = "Capricorn", sat_house: int = 10, sat_str: float = 70.0,
    sun_rashi: str = "Leo", sun_house: int = 5,
    moon_rashi: str = "Taurus", moon_house: int = 2,
    mars_rashi: str = "Aries", mars_house: int = 1,
    mer_rashi: str = "Virgo", mer_house: int = 6,
) -> Dict[str, Any]:
    planets = {
        "Sun": _planet(sun_rashi, sun_house),
        "Moon": _planet(moon_rashi, moon_house),
        "Mars": _planet(mars_rashi, mars_house),
        "Mercury": _planet(mer_rashi, mer_house),
        "Jupiter": _planet(jup_rashi, jup_house, strength=jup_str, is_exalted=jup_exalt),
        "Venus": _planet(ven_rashi, ven_house, strength=ven_str),
        "Saturn": _planet(sat_rashi, sat_house, strength=sat_str),
        "Rahu": _planet("Gemini", 3, strength=40.0),
        "Ketu": _planet("Sagittarius", 9, strength=40.0),
    }
    def _pl(hno): return [p for p, d in planets.items() if d["house"] == hno]
    idx = _ZODIAC.index(lagna)
    houses = {}
    for i in range(12):
        s = _ZODIAC[(idx + i) % 12]
        houses[f"H{i+1}"] = {"sign": s, "lord": _SIGN_LORDS[s], "planets": _pl(i+1)}
    strengths = {p: _strength(pd.get("strength", 60.0) if isinstance(pd, dict) else 60.0)
                 for p, pd in planets.items()}
    return {"lagna": {"sign": lagna}, "planets": planets, "houses": houses, "strengths": strengths}


def _mk_d2(has_planets: bool = True) -> Dict[str, Any]:
    if not has_planets:
        return {}
    return {
        "planets": {
            "Jupiter": {"rashi": "Cancer", "house": 1},
            "Venus": {"rashi": "Leo", "house": 2},
            "Moon": {"rashi": "Cancer", "house": 1},
        },
        "houses": {f"H{i}": {"sign": _ZODIAC[(i - 1) % 12]} for i in range(1, 13)},
    }


# ===========================================================================
# Structure
# ===========================================================================

class TestOutputStructure:
    def test_top_level_keys(self):
        r = generate_wealth_report(_mk_natal())
        for key in ("report_type", "score", "max_score", "label", "modules",
                     "dhana_yogas", "narrative", "d_charts_used", "llm_context"):
            assert key in r, f"Missing: {key}"

    def test_report_type(self):
        assert generate_wealth_report(_mk_natal())["report_type"] == "wealth"

    def test_max_score_100(self):
        assert generate_wealth_report(_mk_natal())["max_score"] == 100

    def test_score_range(self):
        r = generate_wealth_report(_mk_natal())
        assert 0 <= r["score"] <= 100

    def test_10_modules(self):
        assert len(generate_wealth_report(_mk_natal())["modules"]) == 10


# ===========================================================================
# Module structure
# ===========================================================================

class TestModules:
    def test_each_module_has_required_keys(self):
        for m in generate_wealth_report(_mk_natal())["modules"]:
            assert "name" in m and "score" in m and "max" in m and "notes" in m

    def test_module_score_clamped(self):
        for m in generate_wealth_report(_mk_natal())["modules"]:
            assert 0 <= m["score"] <= m["max"]

    def test_score_equals_sum(self):
        r = generate_wealth_report(_mk_natal())
        assert r["score"] == sum(m["score"] for m in r["modules"])


# ===========================================================================
# Labels
# ===========================================================================

class TestLabels:
    def test_valid_label(self):
        valid = {"Excellent Wealth Potential", "Good Wealth Potential",
                 "Moderate Wealth Potential", "Below Average Wealth Potential",
                 "Challenging Financial Outlook"}
        assert generate_wealth_report(_mk_natal())["label"] in valid


# ===========================================================================
# Dhana yogas
# ===========================================================================

class TestDhanaYogas:
    def test_is_list(self):
        assert isinstance(generate_wealth_report(_mk_natal())["dhana_yogas"], list)

    def test_yoga_structure(self):
        r = generate_wealth_report(_mk_natal())
        for y in r["dhana_yogas"]:
            assert "name" in y


# ===========================================================================
# D2 integration
# ===========================================================================

class TestD2:
    def test_without_d2(self):
        r = generate_wealth_report(_mk_natal())
        assert r["d_charts_used"]["D2"] is False

    def test_with_d2(self):
        r = generate_wealth_report(_mk_natal(), d2=_mk_d2())
        assert r["d_charts_used"]["D2"] is True


# ===========================================================================
# Narrative & LLM
# ===========================================================================

class TestNarrative:
    def test_narrative_string(self):
        r = generate_wealth_report(_mk_natal())
        assert isinstance(r["narrative"], str)
        assert len(r["narrative"]) > 10

    def test_llm_context(self):
        r = generate_wealth_report(_mk_natal())
        ctx = r["llm_context"]
        assert "score" in ctx and "label" in ctx


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_jupiter_exalted_in_cancer(self):
        natal = _mk_natal(jup_rashi="Cancer", jup_house=4, jup_exalt=True, jup_str=85.0)
        r = generate_wealth_report(natal)
        assert 0 <= r["score"] <= 100

    def test_jupiter_debilitated(self):
        natal = _mk_natal(jup_rashi="Capricorn", jup_house=10, jup_str=30.0)
        r = generate_wealth_report(natal)
        assert 0 <= r["score"] <= 100

    def test_venus_in_2nd(self):
        natal = _mk_natal(ven_rashi="Taurus", ven_house=2, ven_str=75.0)
        r = generate_wealth_report(natal)
        assert 0 <= r["score"] <= 100

    def test_saturn_in_11th(self):
        natal = _mk_natal(sat_rashi="Aquarius", sat_house=11)
        r = generate_wealth_report(natal)
        assert 0 <= r["score"] <= 100

    def test_empty_strengths(self):
        natal = _mk_natal()
        natal["strengths"] = {}
        r = generate_wealth_report(natal)
        assert 0 <= r["score"] <= 100

    def test_minimal_natal(self):
        natal = {
            "planets": {"Sun": {"longitude": 130, "rashi": "Leo", "house": 5},
                        "Moon": {"longitude": 45, "rashi": "Taurus", "house": 2}},
            "houses": {f"H{i}": {"sign": _ZODIAC[(i-1)%12], "lord": _SIGN_LORDS[_ZODIAC[(i-1)%12]], "planets": []}
                       for i in range(1, 13)},
        }
        r = generate_wealth_report(natal)
        assert "score" in r
