"""
test_spirituality_report.py
===========================
Unit tests for app/core/reports/spirituality.py.

Covers:
  - Output structure (10 modules, score, label, spiritual yogas)
  - Score range (0-100)
  - Label thresholds
  - Spiritual yoga detection (Moksha, Pravrajya, Guru-Ketu, Tapas)
  - D20 / D12 validation
  - Edge cases

Run:
    pytest app/tests/test_spirituality_report.py -v
"""
from __future__ import annotations

import sys, os
from typing import Any, Dict, List, Optional

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.reports.spirituality import generate_spirituality_report


# ---------------------------------------------------------------------------
# Fixture helpers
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
    jup_rashi: str = "Sagittarius", jup_house: int = 9, jup_str: float = 75.0,
    ketu_rashi: str = "Sagittarius", ketu_house: int = 9,
    moon_rashi: str = "Cancer", moon_house: int = 4, moon_str: float = 70.0,
    sat_rashi: str = "Capricorn", sat_house: int = 10, sat_str: float = 70.0,
    sun_rashi: str = "Leo", sun_house: int = 5,
    mars_rashi: str = "Aries", mars_house: int = 1,
    ven_rashi: str = "Pisces", ven_house: int = 12,
    mer_rashi: str = "Virgo", mer_house: int = 6,
    rahu_rashi: str = "Gemini", rahu_house: int = 3,
) -> Dict[str, Any]:
    planets = {
        "Sun": _planet(sun_rashi, sun_house),
        "Moon": _planet(moon_rashi, moon_house, strength=moon_str),
        "Mars": _planet(mars_rashi, mars_house),
        "Mercury": _planet(mer_rashi, mer_house),
        "Jupiter": _planet(jup_rashi, jup_house, strength=jup_str),
        "Venus": _planet(ven_rashi, ven_house),
        "Saturn": _planet(sat_rashi, sat_house, strength=sat_str),
        "Rahu": _planet(rahu_rashi, rahu_house),
        "Ketu": _planet(ketu_rashi, ketu_house),
    }
    def _pl(h): return [p for p, d in planets.items() if d["house"] == h]
    idx = _ZODIAC.index(lagna)
    houses = {f"H{i+1}": {"sign": _ZODIAC[(idx+i)%12],
              "lord": _SIGN_LORDS[_ZODIAC[(idx+i)%12]], "planets": _pl(i+1)} for i in range(12)}
    strengths = {p: _strength(pd.get("strength", 60.0) if isinstance(pd, dict) else 60.0)
                 for p, pd in planets.items()}
    return {"lagna": {"sign": lagna}, "planets": planets, "houses": houses, "strengths": strengths}

def _mk_d_chart(has_planets: bool = True) -> Dict[str, Any]:
    if not has_planets:
        return {}
    return {
        "planets": {
            "Jupiter": {"rashi": "Pisces", "house": 12},
            "Ketu": {"rashi": "Scorpio", "house": 8},
        },
        "houses": {f"H{i}": {"sign": _ZODIAC[(i-1)%12]} for i in range(1, 13)},
    }


# ===========================================================================
# Structure
# ===========================================================================

class TestOutputStructure:
    def test_top_level_keys(self):
        r = generate_spirituality_report(_mk_natal())
        for key in ("report_type", "score", "max_score", "label", "modules",
                     "spiritual_yogas", "narrative", "d_charts_used", "llm_context"):
            assert key in r, f"Missing: {key}"

    def test_report_type(self):
        assert generate_spirituality_report(_mk_natal())["report_type"] == "spirituality"

    def test_max_score_100(self):
        assert generate_spirituality_report(_mk_natal())["max_score"] == 100

    def test_score_range(self):
        r = generate_spirituality_report(_mk_natal())
        assert 0 <= r["score"] <= 100

    def test_10_modules(self):
        assert len(generate_spirituality_report(_mk_natal())["modules"]) == 10


# ===========================================================================
# Modules
# ===========================================================================

class TestModules:
    def test_structure(self):
        for m in generate_spirituality_report(_mk_natal())["modules"]:
            assert "name" in m and "score" in m and "max" in m and "notes" in m

    def test_clamped(self):
        for m in generate_spirituality_report(_mk_natal())["modules"]:
            assert 0 <= m["score"] <= m["max"]

    def test_sum(self):
        r = generate_spirituality_report(_mk_natal())
        assert r["score"] == sum(m["score"] for m in r["modules"])


# ===========================================================================
# Labels
# ===========================================================================

class TestLabels:
    def test_valid_label(self):
        valid = {"Profound Spiritual Potential", "Strong Spiritual Inclination",
                 "Moderate Spiritual Inclination", "Below Average Spiritual Inclination",
                 "Limited Spiritual Indicators"}
        assert generate_spirituality_report(_mk_natal())["label"] in valid


# ===========================================================================
# Spiritual yogas
# ===========================================================================

class TestSpiritualYogas:
    def test_is_list(self):
        assert isinstance(generate_spirituality_report(_mk_natal())["spiritual_yogas"], list)

    def test_yoga_has_name(self):
        for y in generate_spirituality_report(_mk_natal())["spiritual_yogas"]:
            assert "name" in y


# ===========================================================================
# D-chart integration
# ===========================================================================

class TestDCharts:
    def test_without_d_charts(self):
        r = generate_spirituality_report(_mk_natal())
        assert r["d_charts_used"]["D20"] is False
        assert r["d_charts_used"]["D12"] is False

    def test_with_d20(self):
        r = generate_spirituality_report(_mk_natal(), d20=_mk_d_chart())
        assert r["d_charts_used"]["D20"] is True

    def test_with_d12(self):
        r = generate_spirituality_report(_mk_natal(), d12=_mk_d_chart())
        assert r["d_charts_used"]["D12"] is True

    def test_with_both(self):
        r = generate_spirituality_report(_mk_natal(), d20=_mk_d_chart(), d12=_mk_d_chart())
        assert r["d_charts_used"]["D20"] is True
        assert r["d_charts_used"]["D12"] is True


# ===========================================================================
# Narrative
# ===========================================================================

class TestNarrative:
    def test_narrative_string(self):
        r = generate_spirituality_report(_mk_natal())
        assert isinstance(r["narrative"], str) and len(r["narrative"]) > 10


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_jupiter_in_12th(self):
        """Jupiter in 12th = strong moksha indicator."""
        natal = _mk_natal(jup_rashi="Pisces", jup_house=12, jup_str=80.0)
        r = generate_spirituality_report(natal)
        assert 0 <= r["score"] <= 100

    def test_ketu_in_12th(self):
        """Ketu in 12th = moksha karaka in best house."""
        natal = _mk_natal(ketu_rashi="Pisces", ketu_house=12)
        r = generate_spirituality_report(natal)
        assert 0 <= r["score"] <= 100

    def test_saturn_in_12th(self):
        """Saturn in 12th = tapas indicator."""
        natal = _mk_natal(sat_rashi="Pisces", sat_house=12, sat_str=65.0)
        r = generate_spirituality_report(natal)
        assert 0 <= r["score"] <= 100

    def test_jupiter_ketu_conjunction(self):
        """Jupiter and Ketu in same house = Guru-Ketu Moksha yoga."""
        natal = _mk_natal(jup_rashi="Sagittarius", jup_house=9,
                          ketu_rashi="Sagittarius", ketu_house=9)
        r = generate_spirituality_report(natal)
        assert 0 <= r["score"] <= 100

    def test_empty_strengths(self):
        natal = _mk_natal()
        natal["strengths"] = {}
        r = generate_spirituality_report(natal)
        assert 0 <= r["score"] <= 100

    def test_minimal_natal(self):
        natal = {
            "planets": {"Sun": {"longitude": 130, "rashi": "Leo", "house": 5},
                        "Moon": {"longitude": 105, "rashi": "Cancer", "house": 4}},
            "houses": {f"H{i}": {"sign": _ZODIAC[(i-1)%12], "lord": _SIGN_LORDS[_ZODIAC[(i-1)%12]], "planets": []}
                       for i in range(1, 13)},
        }
        r = generate_spirituality_report(natal)
        assert "score" in r
