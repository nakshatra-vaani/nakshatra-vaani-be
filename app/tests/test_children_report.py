"""
test_children_report.py
=======================
Unit tests for app/core/reports/children.py.

Covers:
  - Output structure (10 modules, score, label, putra yogas)
  - Score range (0-100)
  - Label thresholds
  - Putra yoga detection
  - D7 Saptamsha integration
  - Fertile/barren sign considerations
  - Edge cases

Run:
    pytest app/tests/test_children_report.py -v
"""
from __future__ import annotations

import sys, os
from typing import Any, Dict, List, Optional

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.reports.children import generate_children_report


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
    jup_rashi: str = "Cancer", jup_house: int = 4, jup_str: float = 72.0,
    moon_rashi: str = "Cancer", moon_house: int = 4, moon_str: float = 70.0,
    sun_house: int = 5, sun_rashi: str = "Leo",
    mars_house: int = 1, mars_rashi: str = "Aries",
    ven_house: int = 2, ven_rashi: str = "Taurus",
    sat_house: int = 10, sat_rashi: str = "Capricorn",
    mer_house: int = 6, mer_rashi: str = "Virgo",
) -> Dict[str, Any]:
    planets = {
        "Sun": _planet(sun_rashi, sun_house),
        "Moon": _planet(moon_rashi, moon_house, strength=moon_str),
        "Mars": _planet(mars_rashi, mars_house),
        "Mercury": _planet(mer_rashi, mer_house),
        "Jupiter": _planet(jup_rashi, jup_house, strength=jup_str),
        "Venus": _planet(ven_rashi, ven_house),
        "Saturn": _planet(sat_rashi, sat_house),
        "Rahu": _planet("Gemini", 3),
        "Ketu": _planet("Sagittarius", 9),
    }
    def _pl(h): return [p for p, d in planets.items() if d["house"] == h]
    idx = _ZODIAC.index(lagna)
    houses = {f"H{i+1}": {"sign": _ZODIAC[(idx+i)%12],
              "lord": _SIGN_LORDS[_ZODIAC[(idx+i)%12]], "planets": _pl(i+1)} for i in range(12)}
    strengths = {p: _strength(pd.get("strength", 60.0) if isinstance(pd, dict) else 60.0)
                 for p, pd in planets.items()}
    return {"lagna": {"sign": lagna}, "planets": planets, "houses": houses, "strengths": strengths}


def _mk_d7(has_planets: bool = True) -> Dict[str, Any]:
    if not has_planets:
        return {}
    return {
        "planets": {
            "Jupiter": {"rashi": "Sagittarius", "house": 5},
            "Moon": {"rashi": "Cancer", "house": 12},
        },
        "houses": {f"H{i}": {"sign": _ZODIAC[(i-1)%12]} for i in range(1, 13)},
    }


# ===========================================================================
# Structure
# ===========================================================================

class TestOutputStructure:
    def test_top_level_keys(self):
        r = generate_children_report(_mk_natal())
        for key in ("report_type", "score", "max_score", "label", "modules",
                     "putra_yogas", "narrative", "d_charts_used", "llm_context"):
            assert key in r, f"Missing: {key}"

    def test_report_type(self):
        assert generate_children_report(_mk_natal())["report_type"] == "children"

    def test_max_score_100(self):
        assert generate_children_report(_mk_natal())["max_score"] == 100

    def test_score_range(self):
        r = generate_children_report(_mk_natal())
        assert 0 <= r["score"] <= 100

    def test_10_modules(self):
        assert len(generate_children_report(_mk_natal())["modules"]) == 10


# ===========================================================================
# Modules
# ===========================================================================

class TestModules:
    def test_module_structure(self):
        for m in generate_children_report(_mk_natal())["modules"]:
            assert "name" in m and "score" in m and "max" in m and "notes" in m

    def test_module_score_clamped(self):
        for m in generate_children_report(_mk_natal())["modules"]:
            assert 0 <= m["score"] <= m["max"]

    def test_score_equals_sum(self):
        r = generate_children_report(_mk_natal())
        assert r["score"] == sum(m["score"] for m in r["modules"])


# ===========================================================================
# Labels
# ===========================================================================

class TestLabels:
    def test_valid_label(self):
        valid = {"Excellent Children Prospects", "Good Children Prospects",
                 "Moderate Children Prospects", "Below Average Children Prospects",
                 "Challenging Children Outlook"}
        assert generate_children_report(_mk_natal())["label"] in valid


# ===========================================================================
# Putra yogas
# ===========================================================================

class TestPutraYogas:
    def test_is_list(self):
        assert isinstance(generate_children_report(_mk_natal())["putra_yogas"], list)

    def test_yoga_has_name(self):
        for y in generate_children_report(_mk_natal())["putra_yogas"]:
            assert "name" in y


# ===========================================================================
# D7
# ===========================================================================

class TestD7:
    def test_without_d7(self):
        r = generate_children_report(_mk_natal())
        assert r["d_charts_used"]["D7"] is False

    def test_with_d7(self):
        r = generate_children_report(_mk_natal(), d7=_mk_d7())
        assert r["d_charts_used"]["D7"] is True


# ===========================================================================
# Narrative
# ===========================================================================

class TestNarrative:
    def test_narrative_string(self):
        r = generate_children_report(_mk_natal())
        assert isinstance(r["narrative"], str) and len(r["narrative"]) > 10


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_jupiter_in_5th(self):
        """Jupiter in 5th = strong putra karaka placement."""
        natal = _mk_natal(jup_rashi="Leo", jup_house=5, jup_str=80.0)
        r = generate_children_report(natal)
        assert 0 <= r["score"] <= 100

    def test_malefic_5th_house(self):
        """Saturn in 5th with Rahu → affliction to progeny."""
        natal = _mk_natal(sat_rashi="Leo", sat_house=5)
        r = generate_children_report(natal)
        assert 0 <= r["score"] <= 100

    def test_fertile_sign_5th(self):
        """5th house in Cancer (fertile sign)."""
        natal = _mk_natal(lagna="Pisces")  # H5 = Cancer
        r = generate_children_report(natal)
        assert 0 <= r["score"] <= 100

    def test_empty_strengths(self):
        natal = _mk_natal()
        natal["strengths"] = {}
        r = generate_children_report(natal)
        assert 0 <= r["score"] <= 100

    def test_minimal_natal(self):
        natal = {
            "planets": {"Sun": {"longitude": 130, "rashi": "Leo", "house": 5},
                        "Moon": {"longitude": 105, "rashi": "Cancer", "house": 4}},
            "houses": {f"H{i}": {"sign": _ZODIAC[(i-1)%12], "lord": _SIGN_LORDS[_ZODIAC[(i-1)%12]], "planets": []}
                       for i in range(1, 13)},
        }
        r = generate_children_report(natal)
        assert "score" in r
