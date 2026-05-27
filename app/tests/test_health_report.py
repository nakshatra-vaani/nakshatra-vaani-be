"""
test_health_report.py
=====================
Unit tests for app/core/reports/health.py.

Covers:
  - Output structure validation (10 modules, score, label, vulnerable areas, yogas)
  - Score range (0-100)
  - Label thresholds
  - Module names and structure
  - D-chart integration (D6, D27, D30)
  - Vulnerable areas detection
  - Health yoga detection
  - Narrative generation
  - Edge cases: empty chart, debilitated planets, malefics in 6/8/12

Run:
    pytest app/tests/test_health_report.py -v
"""
from __future__ import annotations

import sys, os
from typing import Any, Dict, List, Optional

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.reports.health import generate_health_report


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


def _lon(sign: str, offset: float = 15.0) -> float:
    return _ZODIAC.index(sign) * 30.0 + offset

def _planet(rashi: str, house: int, *, strength: float = 60.0,
            is_exalted: bool = False, is_debilitated: bool = False,
            combust: bool = False) -> Dict[str, Any]:
    return {
        "longitude": _lon(rashi), "rashi": rashi, "house": house,
        "is_exalted": is_exalted, "is_debilitated": is_debilitated,
        "retro": False, "is_combust": combust,
        "nakshatra": "", "nakshatra_index": 0, "nakshatra_lord": "",
    }

def _house(sign: str, planets: Optional[List[str]] = None) -> Dict[str, Any]:
    return {"sign": sign, "lord": _SIGN_LORDS[sign], "planets": planets or []}

def _strength(s: float) -> Dict[str, Any]:
    return {"strength": s, "score": s}


def _mk_natal(
    *,
    lagna: str = "Aries",
    sun_rashi: str = "Leo", sun_house: int = 5, sun_str: float = 65.0,
    moon_rashi: str = "Taurus", moon_house: int = 2, moon_str: float = 70.0,
    mars_rashi: str = "Aries", mars_house: int = 1, mars_str: float = 60.0,
    mer_rashi: str = "Virgo", mer_house: int = 6, mer_str: float = 65.0,
    jup_rashi: str = "Cancer", jup_house: int = 4, jup_str: float = 72.0,
    ven_rashi: str = "Taurus", ven_house: int = 2, ven_str: float = 65.0,
    sat_rashi: str = "Capricorn", sat_house: int = 10, sat_str: float = 70.0,
    rahu_rashi: str = "Gemini", rahu_house: int = 3,
    ketu_rashi: str = "Sagittarius", ketu_house: int = 9,
) -> Dict[str, Any]:
    planets = {
        "Sun": _planet(sun_rashi, sun_house, strength=sun_str),
        "Moon": _planet(moon_rashi, moon_house, strength=moon_str),
        "Mars": _planet(mars_rashi, mars_house, strength=mars_str),
        "Mercury": _planet(mer_rashi, mer_house, strength=mer_str),
        "Jupiter": _planet(jup_rashi, jup_house, strength=jup_str),
        "Venus": _planet(ven_rashi, ven_house, strength=ven_str),
        "Saturn": _planet(sat_rashi, sat_house, strength=sat_str),
        "Rahu": _planet(rahu_rashi, rahu_house, strength=40.0),
        "Ketu": _planet(ketu_rashi, ketu_house, strength=40.0),
    }

    def _planets_in(hno):
        return [p for p, pd in planets.items() if pd.get("house") == hno]

    signs = _ZODIAC
    lagna_idx = signs.index(lagna)
    houses = {}
    for i in range(12):
        sign = signs[(lagna_idx + i) % 12]
        houses[f"H{i+1}"] = {"sign": sign, "lord": _SIGN_LORDS[sign], "planets": _planets_in(i+1)}

    strengths = {
        "Sun": _strength(sun_str), "Moon": _strength(moon_str), "Mars": _strength(mars_str),
        "Mercury": _strength(mer_str), "Jupiter": _strength(jup_str), "Venus": _strength(ven_str),
        "Saturn": _strength(sat_str), "Rahu": _strength(40.0), "Ketu": _strength(40.0),
    }

    return {"lagna": {"sign": lagna}, "planets": planets, "houses": houses, "strengths": strengths}


def _mk_d_chart(has_planets: bool = True) -> Dict[str, Any]:
    """Minimal D-chart stub."""
    if not has_planets:
        return {}
    return {
        "planets": {
            "Sun": {"rashi": "Leo", "house": 1},
            "Moon": {"rashi": "Taurus", "house": 10},
            "Jupiter": {"rashi": "Cancer", "house": 12},
        },
        "houses": {f"H{i}": {"sign": _ZODIAC[(i - 1) % 12]} for i in range(1, 13)},
    }


# ===========================================================================
# Output structure
# ===========================================================================

class TestOutputStructure:
    def test_top_level_keys(self):
        natal = _mk_natal()
        result = generate_health_report(natal)
        for key in ("report_type", "score", "max_score", "label", "modules",
                     "vulnerable_areas", "health_yogas", "narrative", "d_charts_used",
                     "llm_context"):
            assert key in result, f"Missing key: {key}"

    def test_report_type(self):
        result = generate_health_report(_mk_natal())
        assert result["report_type"] == "health"

    def test_max_score_is_100(self):
        result = generate_health_report(_mk_natal())
        assert result["max_score"] == 100

    def test_score_range(self):
        result = generate_health_report(_mk_natal())
        assert 0 <= result["score"] <= 100

    def test_10_modules(self):
        result = generate_health_report(_mk_natal())
        assert len(result["modules"]) == 10

    def test_module_structure(self):
        result = generate_health_report(_mk_natal())
        for m in result["modules"]:
            assert "module" in m
            assert "score" in m
            assert "max" in m
            assert "analysis" in m
            assert 0 <= m["score"] <= m["max"]


# ===========================================================================
# Labels
# ===========================================================================

class TestLabels:
    def test_label_is_string(self):
        result = generate_health_report(_mk_natal())
        assert isinstance(result["label"], str)

    def test_valid_labels(self):
        valid = {"Excellent Health", "Good Health", "Moderate Health",
                 "Below Average Health", "Health Challenges Indicated"}
        result = generate_health_report(_mk_natal())
        assert result["label"] in valid


# ===========================================================================
# D-chart integration
# ===========================================================================

class TestDChartIntegration:
    def test_without_d_charts(self):
        result = generate_health_report(_mk_natal())
        assert result["d_charts_used"]["D6"] is False
        assert result["d_charts_used"]["D27"] is False
        assert result["d_charts_used"]["D30"] is False

    def test_with_d_charts(self):
        d = _mk_d_chart(True)
        result = generate_health_report(_mk_natal(), d6=d, d27=d, d30=d)
        assert result["d_charts_used"]["D6"] is True
        assert result["d_charts_used"]["D27"] is True
        assert result["d_charts_used"]["D30"] is True

    def test_partial_d_charts(self):
        d = _mk_d_chart(True)
        result = generate_health_report(_mk_natal(), d6=d)
        assert result["d_charts_used"]["D6"] is True
        assert result["d_charts_used"]["D27"] is False


# ===========================================================================
# Vulnerable areas
# ===========================================================================

class TestVulnerableAreas:
    def test_is_list(self):
        result = generate_health_report(_mk_natal())
        assert isinstance(result["vulnerable_areas"], list)

    def test_vulnerable_area_structure(self):
        result = generate_health_report(_mk_natal())
        for v in result["vulnerable_areas"]:
            assert "body_area" in v or "area" in v


# ===========================================================================
# Health yogas
# ===========================================================================

class TestHealthYogas:
    def test_is_list(self):
        result = generate_health_report(_mk_natal())
        assert isinstance(result["health_yogas"], list)


# ===========================================================================
# Narrative
# ===========================================================================

class TestNarrative:
    def test_is_dict_or_string(self):
        result = generate_health_report(_mk_natal())
        narr = result["narrative"]
        # Health report returns a dict with strengths/challenges/yogas
        assert isinstance(narr, (str, dict))
        if isinstance(narr, dict):
            assert "strengths" in narr or "challenges" in narr


# ===========================================================================
# LLM context
# ===========================================================================

class TestLLMContext:
    def test_llm_context_structure(self):
        result = generate_health_report(_mk_natal())
        ctx = result["llm_context"]
        assert "score" in ctx
        assert "label" in ctx


# ===========================================================================
# Score totals
# ===========================================================================

class TestScoreTotals:
    def test_score_equals_sum_of_modules(self):
        result = generate_health_report(_mk_natal())
        assert result["score"] == sum(m["score"] for m in result["modules"])

    def test_max_equals_sum_of_module_maxes(self):
        result = generate_health_report(_mk_natal())
        assert result["max_score"] == sum(m["max"] for m in result["modules"])


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_debilitated_lagna_lord(self):
        """Lagna lord (Mars for Aries) debilitated in Cancer → lower score expected."""
        natal = _mk_natal(mars_rashi="Cancer", mars_house=4)
        result = generate_health_report(natal)
        assert 0 <= result["score"] <= 100

    def test_malefics_in_6th_house(self):
        """Saturn in 6th → health affliction."""
        natal = _mk_natal(sat_rashi="Virgo", sat_house=6)
        result = generate_health_report(natal)
        assert 0 <= result["score"] <= 100

    def test_benefics_in_lagna(self):
        """Jupiter in lagna → good constitution."""
        natal = _mk_natal(jup_rashi="Aries", jup_house=1)
        result = generate_health_report(natal)
        assert 0 <= result["score"] <= 100

    def test_empty_strengths(self):
        """Report should still work without strengths."""
        natal = _mk_natal()
        natal["strengths"] = {}
        result = generate_health_report(natal)
        assert 0 <= result["score"] <= 100

    def test_minimal_natal(self):
        """Minimal chart with just planets and houses."""
        natal = {
            "planets": {
                "Sun": {"longitude": 130, "rashi": "Leo", "house": 5},
                "Moon": {"longitude": 45, "rashi": "Taurus", "house": 2},
            },
            "houses": {f"H{i}": {"sign": _ZODIAC[(i-1) % 12], "lord": _SIGN_LORDS[_ZODIAC[(i-1)%12]], "planets": []} for i in range(1, 13)},
        }
        result = generate_health_report(natal)
        assert "score" in result
