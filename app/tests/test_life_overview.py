"""
test_life_overview.py
=====================
Unit tests for app/core/reports/life_overview.py.

Covers:
  - Output structure (composite score, domain scores, themes, sub-reports)
  - Composite score range and weighting
  - Theme detection
  - Narrative generation
  - Sub-report availability tracking
  - Edge cases: minimal natal, no D-charts, empty strengths

Run:
    pytest app/tests/test_life_overview.py -v
"""
from __future__ import annotations

import sys, os
from typing import Any, Dict, List, Optional

import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.reports.life_overview import generate_life_overview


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


def _mk_natal(lagna: str = "Aries") -> Dict[str, Any]:
    planets = {
        "Sun": _planet("Leo", 5),
        "Moon": _planet("Taurus", 2, strength=70.0),
        "Mars": _planet("Aries", 1, strength=62.0),
        "Mercury": _planet("Virgo", 6, strength=65.0),
        "Jupiter": _planet("Cancer", 4, strength=72.0),
        "Venus": _planet("Taurus", 2, strength=65.0),
        "Saturn": _planet("Capricorn", 10, strength=70.0),
        "Rahu": _planet("Gemini", 3, strength=40.0),
        "Ketu": _planet("Sagittarius", 9, strength=40.0),
    }

    def _pl(h):
        return [p for p, d in planets.items() if d["house"] == h]

    idx = _ZODIAC.index(lagna)
    houses = {f"H{i+1}": {"sign": _ZODIAC[(idx+i)%12],
              "lord": _SIGN_LORDS[_ZODIAC[(idx+i)%12]], "planets": _pl(i+1)} for i in range(12)}

    strengths = {}
    for p, pd in planets.items():
        s = pd.get("strength", 60.0) if isinstance(pd, dict) else 60.0
        strengths[p] = {"strength": s, "score": s}

    return {
        "lagna": {"sign": lagna},
        "planets": planets,
        "houses": houses,
        "strengths": strengths,
        "yogas": [],
        "karakas": {
            "Amatyakaraka": {"planet": "Jupiter"},
            "Atmakaraka": {"planet": "Sun"},
            "Darakaraka": {"planet": "Venus"},
        },
        "arudha_padas": {"A10": {"sign": "Capricorn", "rashi": "Capricorn"}},
        "vimshottari": {
            "mahadasha": "Jupiter",
            "antardasha": "Venus",
            "dasha_periods": [{
                "planet": "Jupiter", "start": "2020-01-01", "end": "2030-01-01",
                "is_current": True,
                "antardashas": [{
                    "planet": "Venus", "start": "2024-01-01", "end": "2025-06-01",
                    "is_current": True
                }],
            }],
        },
    }


# ===========================================================================
# Structure
# ===========================================================================

class TestOutputStructure:
    def test_top_level_keys(self):
        r = generate_life_overview(_mk_natal())
        for key in ("report_type", "composite_score", "composite_label",
                     "domain_scores", "themes", "narrative",
                     "sub_reports_available", "sub_reports", "llm_context"):
            assert key in r, f"Missing: {key}"

    def test_report_type(self):
        assert generate_life_overview(_mk_natal())["report_type"] == "life_overview"

    def test_composite_score_range(self):
        r = generate_life_overview(_mk_natal())
        assert 0 <= r["composite_score"] <= 100

    def test_composite_label_is_string(self):
        r = generate_life_overview(_mk_natal())
        assert isinstance(r["composite_label"], str)


# ===========================================================================
# Domain scores
# ===========================================================================

class TestDomainScores:
    def test_is_dict(self):
        r = generate_life_overview(_mk_natal())
        assert isinstance(r["domain_scores"], dict)

    def test_at_least_some_domains_present(self):
        """At minimum health, wealth, children, education, spirituality should run."""
        r = generate_life_overview(_mk_natal())
        # At least 5 domains should be available
        assert len(r["domain_scores"]) >= 5

    def test_domain_score_structure(self):
        r = generate_life_overview(_mk_natal())
        for domain, info in r["domain_scores"].items():
            assert "score" in info or "percentage" in info, f"{domain} missing score"


# ===========================================================================
# Themes
# ===========================================================================

class TestThemes:
    def test_is_list(self):
        r = generate_life_overview(_mk_natal())
        assert isinstance(r["themes"], list)

    def test_theme_structure(self):
        r = generate_life_overview(_mk_natal())
        for t in r["themes"]:
            assert "theme" in t


# ===========================================================================
# Sub-reports
# ===========================================================================

class TestSubReports:
    def test_sub_reports_available(self):
        r = generate_life_overview(_mk_natal())
        assert isinstance(r["sub_reports_available"], list)
        assert len(r["sub_reports_available"]) >= 5

    def test_sub_reports_dict(self):
        r = generate_life_overview(_mk_natal())
        assert isinstance(r["sub_reports"], dict)

    def test_each_sub_report_present(self):
        r = generate_life_overview(_mk_natal())
        # Some reports (career, marriage) don't have a top-level 'score',
        # but domain_scores should have percentage for each computed report
        for name in r["sub_reports_available"]:
            assert name in r["sub_reports"] or name in r["domain_scores"]


# ===========================================================================
# Narrative
# ===========================================================================

class TestNarrative:
    def test_narrative_is_string(self):
        r = generate_life_overview(_mk_natal())
        assert isinstance(r["narrative"], str)


# ===========================================================================
# LLM context
# ===========================================================================

class TestLLMContext:
    def test_llm_context_structure(self):
        r = generate_life_overview(_mk_natal())
        ctx = r["llm_context"]
        assert "composite_score" in ctx
        assert "composite_label" in ctx


# ===========================================================================
# With D-charts
# ===========================================================================

class TestDChartIntegration:
    def test_with_d_charts_dict(self):
        """Passing D-chart stubs should enhance at least some sub-reports."""
        d_charts = {
            "D2": {"planets": {"Jupiter": {"rashi": "Cancer"}}, "houses": {}},
            "D7": {"planets": {"Jupiter": {"rashi": "Sagittarius"}}, "houses": {}},
            "D24": {"planets": {"Mercury": {"rashi": "Virgo"}}, "houses": {}},
        }
        r = generate_life_overview(_mk_natal(), d_charts=d_charts)
        assert "composite_score" in r

    def test_empty_d_charts(self):
        r = generate_life_overview(_mk_natal(), d_charts={})
        assert "composite_score" in r


# ===========================================================================
# Edge cases
# ===========================================================================

class TestEdgeCases:
    def test_minimal_natal(self):
        natal = {
            "planets": {
                "Sun": {"longitude": 130, "rashi": "Leo", "house": 5},
                "Moon": {"longitude": 45, "rashi": "Taurus", "house": 2},
            },
            "houses": {f"H{i}": {"sign": _ZODIAC[(i-1)%12],
                       "lord": _SIGN_LORDS[_ZODIAC[(i-1)%12]], "planets": []}
                       for i in range(1, 13)},
        }
        r = generate_life_overview(natal)
        assert "composite_score" in r

    def test_empty_strengths(self):
        natal = _mk_natal()
        natal["strengths"] = {}
        r = generate_life_overview(natal)
        assert 0 <= r["composite_score"] <= 100

    def test_no_karakas(self):
        """Life overview should tolerate missing karakas (career sub-report may degrade)."""
        natal = _mk_natal()
        natal.pop("karakas", None)
        r = generate_life_overview(natal)
        assert "composite_score" in r

    def test_no_vimshottari(self):
        """Missing vimshottari should not crash the overview."""
        natal = _mk_natal()
        natal.pop("vimshottari", None)
        r = generate_life_overview(natal)
        assert "composite_score" in r
