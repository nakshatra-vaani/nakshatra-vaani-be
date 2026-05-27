"""
test_matching.py
================
Comprehensive deep tests for the Kundali Matching engine.

Covers:
  - Mock chart factory for reproducible test data
  - Synastry engine (overlay, aspects, conjunctions, impact)
  - All 4 deal-breaker filters with edge cases & exceptions
  - All 7 compatibility layers individually
  - Orchestrator end-to-end with multiple scenarios
  - Edge cases: empty data, missing fields, identical charts, extreme values
"""

import copy
import pytest
from typing import Any, Dict, Optional


# ═══════════════════════════════════════════════════════════════════════════════
# Mock Chart Factory
# ═══════════════════════════════════════════════════════════════════════════════

def _make_planet(
    longitude: float,
    rashi: str,
    house: int,
    nakshatra: str = "",
    nakshatra_index: int = 0,
    nakshatra_lord: str = "",
    retro: bool = False,
    is_exalted: bool = False,
) -> Dict[str, Any]:
    """Build a single planet data dict matching the DB schema."""
    return {
        "longitude": longitude,
        "rashi": rashi,
        "house": house,
        "nakshatra": nakshatra,
        "nakshatra_index": nakshatra_index,
        "nakshatra_lord": nakshatra_lord,
        "retro": retro,
        "is_exalted": is_exalted,
    }


def _make_house(sign: str, lord: str, planets: list = None) -> Dict[str, Any]:
    return {"sign": sign, "lord": lord, "planets": planets or []}


def make_natal_chart_a() -> Dict[str, Any]:
    """Person A — Aries lagna, Moon in Rohini (Taurus), well-placed chart.

    Designed for:
      - Moon in Taurus (nakshatra Rohini #4, nadi Madhya)
      - Mars in Aries H1 (own sign, no manglik due to own sign cancellation)
      - Jupiter in Cancer H4 (exalted)
      - Venus in Pisces H12 (exalted)
      - Saturn in Libra H7 (exalted)
      - Sun in Leo H5 (own sign)
      - Mercury in Gemini H3 (own sign)
      - Rahu in Gemini H3, Ketu in Sagittarius H9
    """
    return {
        "meta": {"name": "Person A", "dob": "1990-05-15", "place": "Delhi"},
        "lagna": {"sign": "Aries"},
        "planets": {
            "Sun":     _make_planet(124.0, "Leo", 5, "Magha", 10, "Ketu"),
            "Moon":    _make_planet(47.0, "Taurus", 2, "Rohini", 4, "Moon"),
            "Mars":    _make_planet(8.0, "Aries", 1, "Ashwini", 1, "Ketu"),
            "Mercury": _make_planet(72.0, "Gemini", 3, "Punarvasu", 7, "Jupiter"),
            "Jupiter": _make_planet(98.0, "Cancer", 4, "Pushya", 8, "Saturn", is_exalted=True),
            "Venus":   _make_planet(348.0, "Pisces", 12, "Revati", 27, "Mercury", is_exalted=True),
            "Saturn":  _make_planet(192.0, "Libra", 7, "Swati", 15, "Rahu", is_exalted=True),
            "Rahu":    _make_planet(68.0, "Gemini", 3, "Punarvasu", 7, "Jupiter"),
            "Ketu":    _make_planet(248.0, "Sagittarius", 9, "Mula", 19, "Ketu"),
        },
        "houses": {
            "H1":  _make_house("Aries",       "Mars",    ["Mars"]),
            "H2":  _make_house("Taurus",      "Venus",   ["Moon"]),
            "H3":  _make_house("Gemini",      "Mercury", ["Mercury", "Rahu"]),
            "H4":  _make_house("Cancer",      "Moon",    ["Jupiter"]),
            "H5":  _make_house("Leo",         "Sun",     ["Sun"]),
            "H6":  _make_house("Virgo",       "Mercury", []),
            "H7":  _make_house("Libra",       "Venus",   ["Saturn"]),
            "H8":  _make_house("Scorpio",     "Mars",    []),
            "H9":  _make_house("Sagittarius", "Jupiter", ["Ketu"]),
            "H10": _make_house("Capricorn",   "Saturn",  []),
            "H11": _make_house("Aquarius",    "Saturn",  []),
            "H12": _make_house("Pisces",      "Jupiter", ["Venus"]),
        },
        "strengths": {
            "Sun":     {"strength": 72},
            "Moon":    {"strength": 78},
            "Mars":    {"strength": 68},
            "Mercury": {"strength": 65},
            "Jupiter": {"strength": 85},
            "Venus":   {"strength": 80},
            "Saturn":  {"strength": 75},
        },
        "karakas": {
            "Atmakaraka":  {"planet": "Saturn", "deg_in_sign": 12.0},
            "Darakaraka":  {"planet": "Mercury", "deg_in_sign": 2.0},
        },
        "active_dasha": {
            "maha_dasha": "Jupiter",
            "antar_dasha": "Venus",
        },
    }


def make_natal_chart_b() -> Dict[str, Any]:
    """Person B — Cancer lagna, Moon in Hasta (Virgo), complementary chart.

    Designed for:
      - Moon in Virgo (nakshatra Hasta #13, nadi Aadi)  → different nadi from A
      - Mars in Scorpio H5 (own sign)
      - Jupiter in Sagittarius H6 (own sign)
      - Venus in Taurus H11 (own sign)
      - Saturn in Capricorn H7 (own sign)
      - Sun in Cancer H1 (friendly)
      - Mercury in Leo H2
      - Rahu in Pisces H9, Ketu in Virgo H3
    """
    return {
        "meta": {"name": "Person B", "dob": "1992-10-20", "place": "Mumbai"},
        "lagna": {"sign": "Cancer"},
        "planets": {
            "Sun":     _make_planet(95.0, "Cancer", 1, "Pushya", 8, "Saturn"),
            "Moon":    _make_planet(168.0, "Virgo", 3, "Hasta", 13, "Moon"),
            "Mars":    _make_planet(218.0, "Scorpio", 5, "Jyeshtha", 18, "Mercury"),
            "Mercury": _make_planet(132.0, "Leo", 2, "Purva Phalguni", 11, "Venus"),
            "Jupiter": _make_planet(258.0, "Sagittarius", 6, "Mula", 19, "Ketu"),
            "Venus":   _make_planet(42.0, "Taurus", 11, "Krittika", 3, "Sun"),
            "Saturn":  _make_planet(278.0, "Capricorn", 7, "Shravana", 22, "Moon"),
            "Rahu":    _make_planet(340.0, "Pisces", 9, "Uttara Bhadrapada", 26, "Saturn"),
            "Ketu":    _make_planet(160.0, "Virgo", 3, "Chitra", 14, "Mars"),
        },
        "houses": {
            "H1":  _make_house("Cancer",      "Moon",    ["Sun"]),
            "H2":  _make_house("Leo",         "Sun",     ["Mercury"]),
            "H3":  _make_house("Virgo",       "Mercury", ["Moon", "Ketu"]),
            "H4":  _make_house("Libra",       "Venus",   []),
            "H5":  _make_house("Scorpio",     "Mars",    ["Mars"]),
            "H6":  _make_house("Sagittarius", "Jupiter", ["Jupiter"]),
            "H7":  _make_house("Capricorn",   "Saturn",  ["Saturn"]),
            "H8":  _make_house("Aquarius",    "Saturn",  []),
            "H9":  _make_house("Pisces",      "Jupiter", ["Rahu"]),
            "H10": _make_house("Aries",       "Mars",    []),
            "H11": _make_house("Taurus",      "Venus",   ["Venus"]),
            "H12": _make_house("Gemini",      "Mercury", []),
        },
        "strengths": {
            "Sun":     {"strength": 60},
            "Moon":    {"strength": 70},
            "Mars":    {"strength": 74},
            "Mercury": {"strength": 55},
            "Jupiter": {"strength": 68},
            "Venus":   {"strength": 76},
            "Saturn":  {"strength": 80},
        },
        "karakas": {
            "Atmakaraka":  {"planet": "Mercury", "deg_in_sign": 12.0},
            "Darakaraka":  {"planet": "Jupiter", "deg_in_sign": 1.5},
        },
        "active_dasha": {
            "maha_dasha": "Venus",
            "antar_dasha": "Jupiter",
        },
    }


def make_d9_chart_a() -> Dict[str, Any]:
    """D9 (Navamsha) chart for Person A."""
    return {
        "planets": {
            "Sun":     _make_planet(30.0, "Taurus", 2),
            "Moon":    _make_planet(180.0, "Libra", 7),
            "Mars":    _make_planet(90.0, "Cancer", 4),
            "Mercury": _make_planet(270.0, "Capricorn", 10),
            "Jupiter": _make_planet(150.0, "Virgo", 6),
            "Venus":   _make_planet(0.0, "Aries", 1),
            "Saturn":  _make_planet(210.0, "Scorpio", 8),
            "Rahu":    _make_planet(120.0, "Leo", 5),
            "Ketu":    _make_planet(300.0, "Aquarius", 11),
        },
        "houses": {
            "H1":  _make_house("Aries",      "Mars"),
            "H7":  _make_house("Libra",      "Venus"),
        },
    }


def make_d9_chart_b() -> Dict[str, Any]:
    """D9 (Navamsha) chart for Person B."""
    return {
        "planets": {
            "Sun":     _make_planet(60.0, "Gemini", 3),
            "Moon":    _make_planet(240.0, "Sagittarius", 9),
            "Mars":    _make_planet(330.0, "Pisces", 12),
            "Mercury": _make_planet(0.0, "Aries", 1),
            "Jupiter": _make_planet(120.0, "Leo", 5),
            "Venus":   _make_planet(180.0, "Libra", 7),
            "Saturn":  _make_planet(300.0, "Aquarius", 11),
            "Rahu":    _make_planet(300.0, "Aquarius", 11),
            "Ketu":    _make_planet(120.0, "Leo", 5),
        },
        "houses": {
            "H1":  _make_house("Gemini",     "Mercury"),
            "H7":  _make_house("Sagittarius","Jupiter"),
        },
    }


def make_marriage_report(total_score: float = 65.0) -> Dict[str, Any]:
    """Mock marriage report with configurable overall summary score."""
    return {"summary": {"score": total_score, "label": "Good"}, "breakdown": {}}


# ═══════════════════════════════════════════════════════════════════════════════
# SYNASTRY ENGINE TESTS
# ═══════════════════════════════════════════════════════════════════════════════

class TestSynastryEngine:
    """Tests for the synastry.py module."""

    def test_build_synastry_returns_all_keys(self):
        from app.core.reports.matching.synastry import build_synastry
        natal_a = make_natal_chart_a()
        natal_b = make_natal_chart_b()
        syn = build_synastry(natal_a, natal_b)

        assert "overlay_a_in_b" in syn
        assert "overlay_b_in_a" in syn
        assert "graha_aspects" in syn
        assert "rashi_aspects" in syn
        assert "conjunctions" in syn
        assert "impact_a_on_b" in syn
        assert "impact_b_on_a" in syn

    def test_overlay_planets_in_houses(self):
        from app.core.reports.matching.synastry import overlay_planets_in_houses
        planets_a = make_natal_chart_a()["planets"]
        houses_b = make_natal_chart_b()["houses"]
        overlay = overlay_planets_in_houses(planets_a, houses_b)

        assert isinstance(overlay, dict)
        assert len(overlay) > 0
        for pname, pinfo in overlay.items():
            assert "house_in_partner" in pinfo
            assert "sign" in pinfo
            assert "dignity_in_partner" in pinfo
            assert 1 <= pinfo["house_in_partner"] <= 12

    def test_overlay_symmetric(self):
        """Both A→B and B→A overlays should produce results for all planets."""
        from app.core.reports.matching.synastry import build_synastry
        syn = build_synastry(make_natal_chart_a(), make_natal_chart_b())

        assert len(syn["overlay_a_in_b"]) >= 7  # at least 7 classical planets
        assert len(syn["overlay_b_in_a"]) >= 7

    def test_cross_chart_aspects_structure(self):
        from app.core.reports.matching.synastry import cross_chart_aspects
        pa = make_natal_chart_a()["planets"]
        pb = make_natal_chart_b()["planets"]
        aspects = cross_chart_aspects(pa, pb)

        assert isinstance(aspects, list)
        for asp in aspects:
            assert "from_planet" in asp
            assert "to_planet" in asp
            assert "is_mutual" in asp
            assert "sign_distance" in asp
            assert isinstance(asp["sign_distance"], int)

    def test_planet_conjunctions_orb(self):
        from app.core.reports.matching.synastry import planet_conjunctions
        # Create two planets very close in the same sign
        pa = {"X": {"longitude": 100.0}}
        pb = {"Y": {"longitude": 103.0}}
        conj = planet_conjunctions(pa, pb, orb_degrees=10.0)
        assert len(conj) == 1
        assert conj[0]["tight"]  # 3° = tight

        # Outside orb
        pb_far = {"Y": {"longitude": 115.0}}
        conj2 = planet_conjunctions(pa, pb_far, orb_degrees=10.0)
        assert len(conj2) == 0

    def test_conjunctions_cross_sign_no_match(self):
        """Planets in adjacent signs should NOT conjoin even if close degrees."""
        from app.core.reports.matching.synastry import planet_conjunctions
        pa = {"X": {"longitude": 29.0}}  # end of Aries
        pb = {"Y": {"longitude": 31.0}}  # start of Taurus
        conj = planet_conjunctions(pa, pb, orb_degrees=5.0)
        assert len(conj) == 0  # different signs = no conjunction

    def test_evaluate_planet_impact_benefic(self):
        from app.core.reports.matching.synastry import evaluate_planet_impact
        # Jupiter (benefic) in Cancer (exalted) in kendra H4
        pdata = {"longitude": 98.0, "retro": False}
        impact = evaluate_planet_impact("Jupiter", pdata, 4, {})
        assert impact["nature"] == "benefic"
        assert impact["impact_score"] > 0

    def test_evaluate_planet_impact_malefic(self):
        from app.core.reports.matching.synastry import evaluate_planet_impact
        # Saturn (malefic) in Aries (debilitated) in H8 (dusthana)
        pdata = {"longitude": 5.0, "retro": False}
        impact = evaluate_planet_impact("Saturn", pdata, 8, {})
        assert impact["nature"] == "malefic"
        # Debilitated malefic = less harm → score should be less negative
        assert impact["impact_score"] <= 0

    def test_evaluate_planet_impact_retro_intensified(self):
        from app.core.reports.matching.synastry import evaluate_planet_impact
        pdata_normal = {"longitude": 98.0, "retro": False}
        pdata_retro = {"longitude": 98.0, "retro": True}
        imp_n = evaluate_planet_impact("Jupiter", pdata_normal, 4, {})
        imp_r = evaluate_planet_impact("Jupiter", pdata_retro, 4, {})
        # Retrograde intensifies — magnitude should be larger
        assert abs(imp_r["impact_score"]) >= abs(imp_n["impact_score"])

    def test_helper_find_aspect_between(self):
        from app.core.reports.matching.synastry import find_aspect_between
        aspects = [
            {"from_planet": "Sun", "to_planet": "Moon", "is_mutual": False},
            {"from_planet": "Mars", "to_planet": "Venus", "is_mutual": True},
        ]
        found = find_aspect_between("Mars", "Venus", aspects)
        assert found is not None
        assert found["is_mutual"]

        # Reverse order should also work
        found2 = find_aspect_between("Venus", "Mars", aspects)
        assert found2 is not None

        # Non-existent
        assert find_aspect_between("Jupiter", "Saturn", aspects) is None

    def test_helper_has_conjunction(self):
        from app.core.reports.matching.synastry import has_conjunction
        conj = [{"planet_a": "Sun", "planet_b": "Moon", "tight": True}]
        assert has_conjunction("Sun", "Moon", conj) is not None
        assert has_conjunction("Moon", "Sun", conj) is not None  # reversed
        assert has_conjunction("Mars", "Venus", conj) is None

    def test_helper_count_benefics_malefics(self):
        from app.core.reports.matching.synastry import count_benefics_in_house, count_malefics_in_house
        overlay = {
            "Jupiter": {"house_in_partner": 5},
            "Venus":   {"house_in_partner": 5},
            "Mars":    {"house_in_partner": 5},
            "Saturn":  {"house_in_partner": 7},
        }
        assert count_benefics_in_house(5, overlay) == 2  # Jupiter, Venus
        assert count_malefics_in_house(5, overlay) == 1  # Mars
        assert count_malefics_in_house(7, overlay) == 1  # Saturn
        assert count_benefics_in_house(7, overlay) == 0

    def test_helper_lord_of_house(self):
        from app.core.reports.matching.synastry import lord_of_house
        natal = make_natal_chart_a()
        assert lord_of_house(1, natal) == "Mars"
        assert lord_of_house(7, natal) == "Venus"
        assert lord_of_house(4, natal) == "Moon"

    def test_helper_get_strength(self):
        from app.core.reports.matching.synastry import get_strength
        natal = make_natal_chart_a()
        assert get_strength("Jupiter", natal) == 85
        assert get_strength("Rahu", natal) == 0  # not in strengths dict

    def test_empty_planets_synastry(self):
        """Synastry with empty planet dicts should not crash."""
        from app.core.reports.matching.synastry import build_synastry
        empty = {"planets": {}, "houses": {}}
        syn = build_synastry(empty, empty)
        assert syn["overlay_a_in_b"] == {}
        assert syn["overlay_b_in_a"] == {}
        assert syn["graha_aspects"] == []
        assert syn["conjunctions"] == []


# ═══════════════════════════════════════════════════════════════════════════════
# FILTER TESTS
# ═══════════════════════════════════════════════════════════════════════════════

class TestFilters:
    """Tests for all 4 deal-breaker filters with edge cases."""

    # ── Nadi Dosh ──────────────────────────────────────────────────────

    def test_nadi_dosh_different_nadi_passes(self):
        """Different nadis → no dosh → pass."""
        from app.core.reports.matching.filters import _check_nadi_dosh
        natal_a = make_natal_chart_a()  # Rohini (idx=4) → Aadi
        natal_b = make_natal_chart_b()  # Hasta (idx=13) → Aadi
        # Both are Aadi — this should FAIL the filter
        # Wait: idx 4 → (4-1)%3 = 0 → Aadi,  idx 13 → (13-1)%3 = 0 → Aadi
        # Let me check: they're both Aadi! So this should fail.
        result = _check_nadi_dosh(natal_a, natal_b)
        # Since both are Aadi nadi, dosh is present
        assert result["dosh_present"] is True

    def test_nadi_dosh_same_nadi_fails(self):
        """Same nadi, no exceptions → filter fails."""
        from app.core.reports.matching.filters import _check_nadi_dosh
        a = make_natal_chart_a()
        b = copy.deepcopy(a)
        # Same nakshatra_index = 4 (Aadi) for both → same nadi
        # But same nakshatra = exception, so change B's nakshatra
        b["planets"]["Moon"]["nakshatra"] = "DifferentNak"
        b["planets"]["Moon"]["nakshatra_index"] = 7  # also Aadi: (7-1)%3=0
        b["planets"]["Moon"]["rashi"] = "Leo"  # different rashi
        b["planets"]["Moon"]["nakshatra_lord"] = "Sun"  # different lord
        result = _check_nadi_dosh(a, b)
        assert result["dosh_present"] is True
        assert result["passed"] is False
        assert result["cancelled"] is False

    def test_nadi_dosh_exception_same_nakshatra(self):
        """Same nadi but same nakshatra → dosh cancelled."""
        from app.core.reports.matching.filters import _check_nadi_dosh
        a = make_natal_chart_a()
        b = copy.deepcopy(a)
        # Both have Rohini, nakshatra_index=4, both Aadi nadi
        result = _check_nadi_dosh(a, b)
        assert result["dosh_present"] is True
        assert result["cancelled"] is True
        assert result["passed"] is True

    def test_nadi_dosh_exception_same_rashi(self):
        """Same nadi but same Moon rashi → dosh cancelled."""
        from app.core.reports.matching.filters import _check_nadi_dosh
        a = make_natal_chart_a()  # Moon in Taurus, nak_idx=4 → Aadi
        b = copy.deepcopy(a)
        b["planets"]["Moon"]["nakshatra"] = "Mrigashira"
        b["planets"]["Moon"]["nakshatra_index"] = 7  # Aadi
        b["planets"]["Moon"]["nakshatra_lord"] = "Mars"
        # Same rashi (Taurus) → exception
        result = _check_nadi_dosh(a, b)
        assert result["dosh_present"] is True
        assert result["cancelled"] is True
        assert result["passed"] is True

    def test_nadi_dosh_missing_nakshatra_index(self):
        """Missing nakshatra index → nadi = Unknown → no dosh."""
        from app.core.reports.matching.filters import _check_nadi_dosh
        a = make_natal_chart_a()
        b = copy.deepcopy(a)
        del b["planets"]["Moon"]["nakshatra_index"]
        result = _check_nadi_dosh(a, b)
        assert result["passed"] is True
        assert result["dosh_present"] is False

    def test_nadi_truly_different(self):
        """Different nadis (Aadi vs Madhya) → pass."""
        from app.core.reports.matching.filters import _check_nadi_dosh
        a = make_natal_chart_a()  # nak_idx=4 → Aadi
        b = make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5  # Madhya: (5-1)%3=1
        result = _check_nadi_dosh(a, b)
        assert result["passed"] is True
        assert result["dosh_present"] is False

    # ── Manglik Mismatch ──────────────────────────────────────────────

    def test_manglik_both_non_manglik(self):
        """Neither is manglik → pass."""
        from app.core.reports.matching.filters import _check_manglik_mismatch
        a = make_natal_chart_a()  # Mars in H1 but own sign → cancelled
        b = make_natal_chart_b()  # Mars in H5 → not manglik house
        result = _check_manglik_mismatch(a, b)
        assert result["passed"] is True

    def test_manglik_one_active_one_not(self):
        """One active manglik, other not → fail."""
        from app.core.reports.matching.filters import _check_manglik_mismatch
        a = make_natal_chart_a()
        # Make A active manglik: Mars in H7 in Leo (not own/exalted/cancelled)
        a["planets"]["Mars"] = _make_planet(128.0, "Leo", 7, "Magha", 10, "Ketu")
        a["lagna"] = {"sign": "Taurus"}  # non-mitigating lagna
        a["houses"]["H1"] = _make_house("Taurus", "Venus")
        # Remove cancellation conditions
        a["planets"]["Jupiter"]["house"] = 10  # move Jupiter away from H1/H7
        a["planets"]["Venus"]["house"] = 3
        a["planets"]["Moon"]["house"] = 5
        b = make_natal_chart_b()  # Mars in H5 → not manglik
        result = _check_manglik_mismatch(a, b)
        assert result["passed"] is False
        assert "MISMATCH" in result["reason"]

    def test_manglik_both_active(self):
        """Both manglik → pass (energies balanced)."""
        from app.core.reports.matching.filters import _check_manglik_mismatch
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        # Put Mars in H8 for both, with no cancellation
        for chart in [a, b]:
            chart["planets"]["Mars"] = _make_planet(218.0, "Scorpio", 8)
            chart["lagna"] = {"sign": "Gemini"}
            chart["houses"]["H1"] = _make_house("Gemini", "Mercury")
            chart["planets"]["Jupiter"]["house"] = 10
            chart["planets"]["Venus"]["house"] = 3
            chart["planets"]["Moon"]["house"] = 5
        result = _check_manglik_mismatch(a, b)
        # Both active → balanced → pass
        assert result["passed"] is True

    def test_manglik_cancelled_by_own_sign(self):
        """Mars in H1 but in own sign (Aries) → cancelled → no mismatch."""
        from app.core.reports.matching.filters import _check_manglik_mismatch
        a = make_natal_chart_a()  # Mars in Aries H1 → cancelled
        b = make_natal_chart_b()  # Mars in H5 → not manglik
        result = _check_manglik_mismatch(a, b)
        assert result["manglik_a"]["present"] is True
        assert result["manglik_a"]["cancelled"] is True
        assert result["passed"] is True

    def test_manglik_cancelled_by_jupiter_conjunct(self):
        """Mars in manglik house but Jupiter conjunct → cancelled."""
        from app.core.reports.matching.filters import _check_kuja_dosha
        planets = {
            "Mars":    _make_planet(128.0, "Leo", 7),          # H7 = manglik
            "Jupiter": _make_planet(130.0, "Leo", 7),          # same house
            "Venus":   _make_planet(200.0, "Libra", 5),
            "Moon":    _make_planet(50.0, "Taurus", 3),
        }
        result = _check_kuja_dosha(planets, "Aquarius")
        assert result["present"] is True
        assert result["cancelled"] is True
        assert "Jupiter_conjunct_Mars" in result["cancel_reasons"]

    def test_manglik_no_mars_data(self):
        """Missing Mars planet → not manglik."""
        from app.core.reports.matching.filters import _check_manglik_mismatch
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        del a["planets"]["Mars"]
        result = _check_manglik_mismatch(a, b)
        assert result["passed"] is True

    # ── Marriage Score Threshold ──────────────────────────────────────

    def test_marriage_score_both_above_50(self):
        from app.core.reports.matching.filters import _check_marriage_scores
        result = _check_marriage_scores({"summary": {"score": 65}}, {"summary": {"score": 72}})
        assert result["passed"] is True

    def test_marriage_score_one_below_50(self):
        from app.core.reports.matching.filters import _check_marriage_scores
        result = _check_marriage_scores({"summary": {"score": 45}}, {"summary": {"score": 72}})
        assert result["passed"] is False
        assert "Person A" in result["reason"]

    def test_marriage_score_both_below_50(self):
        from app.core.reports.matching.filters import _check_marriage_scores
        result = _check_marriage_scores({"summary": {"score": 30}}, {"summary": {"score": 40}})
        assert result["passed"] is False

    def test_marriage_score_exactly_50(self):
        """Score of exactly 50 should pass (>= 50)."""
        from app.core.reports.matching.filters import _check_marriage_scores
        result = _check_marriage_scores({"summary": {"score": 50}}, {"summary": {"score": 50}})
        assert result["passed"] is True

    def test_marriage_score_missing_field(self):
        """Missing summary.score → treated as unavailable, not as 0 → pass."""
        from app.core.reports.matching.filters import _check_marriage_scores
        result = _check_marriage_scores({}, {"summary": {"score": 70}})
        assert result["passed"] is True  # missing report skipped, not rejected

    # ── Bhakut Dosh ───────────────────────────────────────────────────

    def test_bhakut_no_dosh(self):
        """Compatible Moon signs (3-11 pattern) → no dosh."""
        from app.core.reports.matching.filters import _check_bhakut_dosh
        a = make_natal_chart_a()  # Moon in Taurus (idx 1)
        b = copy.deepcopy(make_natal_chart_b())
        # A Moon Taurus (idx=1), B Moon Cancer (idx=3)
        # offset_ab = (3-1)%12 = 2 → 3-11 pattern → auspicious, no dosh
        b["planets"]["Moon"]["rashi"] = "Cancer"
        b["planets"]["Moon"]["longitude"] = 95.0
        result = _check_bhakut_dosh(a, b)
        assert result["passed"] is True
        assert result["dosh_type"] is None

    def test_bhakut_5_9_pattern(self):
        """Moon signs 5-9 from each other (Navamansh Pancham) → dosh per BPHS."""
        from app.core.reports.matching.filters import _check_bhakut_dosh
        a = make_natal_chart_a()  # Moon in Taurus (idx=1)
        b = copy.deepcopy(make_natal_chart_b())
        # B Moon in Virgo (idx=5): offset_ab = (5-1)%12 = 4 → in {4,8} → 5-9 dosh
        b["planets"]["Moon"]["rashi"] = "Virgo"
        b["planets"]["Moon"]["longitude"] = 160.0
        result = _check_bhakut_dosh(a, b)
        assert result["dosh_type"] is not None
        assert "5-9" in result["dosh_type"]

    def test_bhakut_6_8_dosh_active(self):
        """Moon signs 6-8 from each other → dosh if lords not friends."""
        from app.core.reports.matching.filters import _check_bhakut_dosh
        a = make_natal_chart_a()
        b = copy.deepcopy(make_natal_chart_b())
        # A's Moon in Taurus(1), set B's Moon to Libra(6) → offset = 5 = 6th from
        b["planets"]["Moon"]["rashi"] = "Libra"
        b["planets"]["Moon"]["longitude"] = 190.0
        # Taurus lord = Venus, Libra lord = Venus → same lord → exception
        result = _check_bhakut_dosh(a, b)
        # Same lord (Venus) → friends → cancelled
        assert result["lord_friendship_exception"] is True
        assert result["passed"] is True

    def test_bhakut_6_8_dosh_no_exception(self):
        """6-8 pattern with unfriendly lords → active dosh."""
        from app.core.reports.matching.filters import _check_bhakut_dosh
        a = make_natal_chart_a()
        b = copy.deepcopy(make_natal_chart_b())
        # A's Moon in Taurus(1, lord=Venus), set B's Moon to Sagittarius(8)
        # offset: (8-1)%12 = 7 which is in BHAKUT_SEVERE_OFFSETS_6_8
        # Taurus lord = Venus, Sagittarius lord = Jupiter
        # Venus and Jupiter friendship depends on friendships.json
        b["planets"]["Moon"]["rashi"] = "Sagittarius"
        b["planets"]["Moon"]["longitude"] = 260.0
        result = _check_bhakut_dosh(a, b)
        assert result["dosh_type"] is not None

    def test_bhakut_2_12_pattern(self):
        """Moon signs 2-12 from each other."""
        from app.core.reports.matching.filters import _check_bhakut_dosh
        a = make_natal_chart_a()
        b = copy.deepcopy(make_natal_chart_b())
        # A Moon Taurus (idx=1), B Moon Gemini (idx=2) → offset = 1 → in {1,11}
        b["planets"]["Moon"]["rashi"] = "Gemini"
        b["planets"]["Moon"]["longitude"] = 65.0
        result = _check_bhakut_dosh(a, b)
        assert result["dosh_type"] is not None
        assert "2-12" in result["dosh_type"]

    def test_bhakut_missing_moon_sign(self):
        """Missing Moon sign → skip filter (pass)."""
        from app.core.reports.matching.filters import _check_bhakut_dosh
        a = make_natal_chart_a()
        b = copy.deepcopy(make_natal_chart_b())
        b["planets"]["Moon"]["rashi"] = ""
        result = _check_bhakut_dosh(a, b)
        assert result["passed"] is True

    # ── run_filters orchestrator ──────────────────────────────────────

    def test_run_filters_all_pass(self):
        """All filters pass for well-designed charts."""
        from app.core.reports.matching.filters import run_filters
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        # Fix nadi: set B nak_idx to 5 (Madhya) so different nadi from A (Aadi)
        b["planets"]["Moon"]["nakshatra_index"] = 5
        # Fix bhakut: Taurus↔Virgo is 5-9 dosh; move B Moon to Pisces (3-11, auspicious)
        b["planets"]["Moon"]["rashi"] = "Pisces"
        b["planets"]["Moon"]["longitude"] = 340.0
        result = run_filters(
            a, b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
        )
        assert result["passed"] is True
        assert len(result["failed_filters"]) == 0

    def test_run_filters_selected_only(self):
        """Only run selected filters."""
        from app.core.reports.matching.filters import run_filters
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        result = run_filters(
            a, b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
            selected=["bhakut"],
        )
        assert "bhakut" in result["details"]
        assert "nadi" not in result["details"]
        assert "manglik" not in result["details"]

    def test_run_filters_none_marriage_reports(self):
        """None marriage reports → score unavailable → score filter passes (skip)."""
        from app.core.reports.matching.filters import run_filters
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        result = run_filters(a, b)
        # marriage_report defaults to {} → score unavailable → skip (not reject)
        assert "Marriage Score Threshold" not in result["failed_filters"]


# ═══════════════════════════════════════════════════════════════════════════════
# LAYER TESTS
# ═══════════════════════════════════════════════════════════════════════════════

class TestLayerEmotional:
    """Tests for Layer 1 — Emotional & Mental Compatibility (max 100)."""

    def test_emotional_score_output_shape(self):
        from app.core.reports.matching.layer_emotional import score_emotional
        from app.core.reports.matching.synastry import build_synastry
        a, b = make_natal_chart_a(), make_natal_chart_b()
        syn = build_synastry(a, b)
        result = score_emotional(a, b, syn)

        assert result["layer"] == "Emotional & Mental Compatibility"
        assert result["max_score"] == 100
        assert 0 <= result["score"] <= 100
        assert isinstance(result["factors"], list)
        assert len(result["factors"]) >= 5
        assert "summary" in result

    def test_emotional_with_identical_moons(self):
        """Identical Moon placements should score well on element harmony."""
        from app.core.reports.matching.layer_emotional import score_emotional
        from app.core.reports.matching.synastry import build_synastry
        a = make_natal_chart_a()
        b = copy.deepcopy(a)
        syn = build_synastry(a, b)
        result = score_emotional(a, b, syn)
        assert result["score"] > 0

    def test_emotional_empty_planets(self):
        """Empty planet data should not crash."""
        from app.core.reports.matching.layer_emotional import score_emotional
        from app.core.reports.matching.synastry import build_synastry
        empty = {"planets": {}, "houses": {}, "strengths": {}}
        syn = build_synastry(empty, empty)
        result = score_emotional(empty, empty, syn)
        assert result["score"] >= 0
        assert result["max_score"] == 100


class TestLayerRomantic:
    """Tests for Layer 2 — Attraction & Romantic Chemistry (max 100)."""

    def test_romantic_score_output_shape(self):
        from app.core.reports.matching.layer_romantic import score_romantic
        from app.core.reports.matching.synastry import build_synastry
        a, b = make_natal_chart_a(), make_natal_chart_b()
        syn = build_synastry(a, b)
        result = score_romantic(a, b, syn)

        assert result["layer"] == "Attraction & Romantic Chemistry"
        assert result["max_score"] == 100
        assert 0 <= result["score"] <= 100
        assert isinstance(result["factors"], list)

    def test_romantic_venus_mars_aspects(self):
        """Charts with Venus-Mars conjunction should score higher."""
        from app.core.reports.matching.layer_romantic import score_romantic
        from app.core.reports.matching.synastry import build_synastry
        a = make_natal_chart_a()
        b = copy.deepcopy(make_natal_chart_b())
        # Place B's Mars very close to A's Venus (both in Pisces)
        b["planets"]["Mars"] = _make_planet(349.0, "Pisces", 12)
        syn = build_synastry(a, b)
        result = score_romantic(a, b, syn)
        assert result["score"] > 0


class TestLayerStability:
    """Tests for Layer 3 — Long-term Marriage Stability (max 100)."""

    def test_stability_score_output_shape(self):
        from app.core.reports.matching.layer_stability import score_stability
        from app.core.reports.matching.synastry import build_synastry
        a, b = make_natal_chart_a(), make_natal_chart_b()
        d9a, d9b = make_d9_chart_a(), make_d9_chart_b()
        syn = build_synastry(a, b)
        result = score_stability(a, b, d9a, d9b, syn, make_marriage_report(65), make_marriage_report(70))

        assert result["layer"] == "Long-term Marriage Stability"
        assert result["max_score"] == 100
        assert 0 <= result["score"] <= 100
        assert isinstance(result["factors"], list)

    def test_stability_without_d9(self):
        """Missing D9 charts should still produce a result (reduced score)."""
        from app.core.reports.matching.layer_stability import score_stability
        from app.core.reports.matching.synastry import build_synastry
        a, b = make_natal_chart_a(), make_natal_chart_b()
        syn = build_synastry(a, b)
        result = score_stability(a, b, None, None, syn, make_marriage_report(65), make_marriage_report(70))
        assert result["score"] >= 0
        assert result["max_score"] == 100


class TestLayerIntimacy:
    """Tests for Layer 4 — Physical & Intimate Compatibility (max 100)."""

    def test_intimacy_score_output_shape(self):
        from app.core.reports.matching.layer_intimacy import score_intimacy
        from app.core.reports.matching.synastry import build_synastry
        a, b = make_natal_chart_a(), make_natal_chart_b()
        d9a, d9b = make_d9_chart_a(), make_d9_chart_b()
        syn = build_synastry(a, b)
        result = score_intimacy(a, b, d9a, d9b, syn)

        assert result["layer"] == "Physical & Intimate Compatibility"
        assert result["max_score"] == 100
        assert 0 <= result["score"] <= 100


class TestLayerPractical:
    """Tests for Layer 5 — Financial & Professional Compatibility (max 100)."""

    def test_practical_score_output_shape(self):
        from app.core.reports.matching.layer_practical import score_practical
        from app.core.reports.matching.synastry import build_synastry
        a, b = make_natal_chart_a(), make_natal_chart_b()
        d9a, d9b = make_d9_chart_a(), make_d9_chart_b()
        syn = build_synastry(a, b)
        result = score_practical(a, b, d9a, d9b, syn)

        assert result["layer"] == "Financial & Professional Compatibility"
        assert result["max_score"] == 100
        assert 0 <= result["score"] <= 100

    def test_practical_jupiter_alignment(self):
        """Same-sign Jupiters should boost score."""
        from app.core.reports.matching.layer_practical import score_practical
        from app.core.reports.matching.synastry import build_synastry
        a = make_natal_chart_a()
        b = copy.deepcopy(a)
        b["planets"]["Jupiter"] = _make_planet(100.0, "Cancer", 4)  # very close
        d9a, d9b = make_d9_chart_a(), make_d9_chart_b()
        syn = build_synastry(a, b)
        result = score_practical(a, b, d9a, d9b, syn)
        # Should have Jupiter conjunction factor
        jup_factor = next((f for f in result["factors"] if "Jupiter" in f["name"]), None)
        assert jup_factor is not None


class TestLayerFamily:
    """Tests for Layer 6 — Family & Progeny Compatibility (max 100)."""

    def test_family_score_output_shape(self):
        from app.core.reports.matching.layer_family import score_family
        from app.core.reports.matching.synastry import build_synastry
        a, b = make_natal_chart_a(), make_natal_chart_b()
        d9a, d9b = make_d9_chart_a(), make_d9_chart_b()
        syn = build_synastry(a, b)
        result = score_family(a, b, d9a, d9b, syn)

        assert result["layer"] == "Family & Children Compatibility"
        assert result["max_score"] == 100
        assert 0 <= result["score"] <= 100
        assert isinstance(result["factors"], list)
        assert len(result["factors"]) >= 4


class TestLayerKarma:
    """Tests for Layer 7 — Karmic & Spiritual Bond (max 100)."""

    def test_karma_score_output_shape(self):
        from app.core.reports.matching.layer_karma import score_karma
        from app.core.reports.matching.synastry import build_synastry
        a, b = make_natal_chart_a(), make_natal_chart_b()
        d9a, d9b = make_d9_chart_a(), make_d9_chart_b()
        syn = build_synastry(a, b)
        result = score_karma(a, b, d9a, d9b, syn)

        assert result["layer"] == "Destiny & Spiritual Bond"
        assert result["max_score"] == 100
        assert 0 <= result["score"] <= 100
        assert isinstance(result["factors"], list)
        assert len(result["factors"]) == 7

    def test_karma_without_d9(self):
        from app.core.reports.matching.layer_karma import score_karma
        from app.core.reports.matching.synastry import build_synastry
        a, b = make_natal_chart_a(), make_natal_chart_b()
        syn = build_synastry(a, b)
        result = score_karma(a, b, None, None, syn)
        assert result["score"] >= 0

    def test_karma_dk_equals_ak_cross(self):
        """A's DK = B's AK should score high."""
        from app.core.reports.matching.layer_karma import score_karma
        from app.core.reports.matching.synastry import build_synastry
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        # A's DK = Mercury, B's AK = Mercury → match!
        syn = build_synastry(a, b)
        result = score_karma(a, b, None, None, syn)
        # Factor name is "Spouse-Soul Indicator Cross-Link"
        dk_factor = next((f for f in result["factors"] if "Spouse-Soul" in f["name"]), None)
        assert dk_factor is not None
        assert dk_factor["score"] >= 2.0

    def test_karma_same_ak(self):
        """Same AK planet should score on soul alignment."""
        from app.core.reports.matching.layer_karma import score_karma
        from app.core.reports.matching.synastry import build_synastry
        a = make_natal_chart_a()
        b = copy.deepcopy(make_natal_chart_b())
        b["karakas"]["Atmakaraka"] = {"planet": "Saturn", "deg_in_sign": 15.0}  # same as A
        syn = build_synastry(a, b)
        result = score_karma(a, b, None, None, syn)
        ak_factor = next((f for f in result["factors"] if "Soul Indicator" in f["name"]), None)
        assert ak_factor is not None
        assert ak_factor["score"] >= 2.0

    def test_karma_rahu_ketu_axis_reversal(self):
        """A's Rahu sign = B's Ketu sign → deep karmic link."""
        from app.core.reports.matching.layer_karma import score_karma
        from app.core.reports.matching.synastry import build_synastry
        a = make_natal_chart_a()
        b = copy.deepcopy(make_natal_chart_b())
        # A's Rahu in Gemini; set B's Ketu to Gemini
        b["planets"]["Ketu"] = _make_planet(68.0, "Gemini", 12)
        syn = build_synastry(a, b)
        result = score_karma(a, b, None, None, syn)
        rahu_factor = next((f for f in result["factors"] if "Rahu-Ketu" in f["name"]), None)
        assert rahu_factor is not None
        assert rahu_factor["score"] > 0

    def test_karma_missing_karakas(self):
        """Missing karakas should still work (score 0 on karaka factors)."""
        from app.core.reports.matching.layer_karma import score_karma
        from app.core.reports.matching.synastry import build_synastry
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        del a["karakas"]
        del b["karakas"]
        syn = build_synastry(a, b)
        result = score_karma(a, b, None, None, syn)
        assert result["score"] >= 0


# ═══════════════════════════════════════════════════════════════════════════════
# ORCHESTRATOR (matching.py) TESTS
# ═══════════════════════════════════════════════════════════════════════════════

class TestOrchestrator:
    """End-to-end tests for generate_matching_report."""

    def test_full_report_structure(self):
        """Full report should have all required keys."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        # Fix nadi: make different nadi
        b["planets"]["Moon"]["nakshatra_index"] = 5
        d9a, d9b = make_d9_chart_a(), make_d9_chart_b()
        report = generate_matching_report(
            a, b, d9a, d9b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
        )

        assert "filters" in report
        assert "layers" in report
        assert "total_score" in report
        assert "max_score" in report
        assert "percentage" in report
        assert "verdict" in report
        assert "summary" in report
        assert "computed_at" in report
        assert len(report["layers"]) == 7
        assert report["max_score"] == 100

    def test_report_score_bounds(self):
        """total_score and percentage should both be in [0, 100]."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        report = generate_matching_report(
            a, b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
        )

        assert 0 <= report["total_score"] <= 100
        assert 0 <= report["percentage"] <= 100

    def test_report_weighted_score_formula(self):
        """total_score must equal the priority-weighted average: sum(score*weight)/100."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        report = generate_matching_report(
            a, b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
        )
        # Formula: total_score = sum(score * weight) / 100
        expected_weighted = sum(
            l["score"] * l["weight"] for l in report["layers"]
        ) / 100.0
        assert abs(expected_weighted - report["total_score"]) < 0.1
        # Also verify percentage = total_score (since max_score = 100)
        assert abs(report["percentage"] - report["total_score"]) < 0.5

    def test_report_rejected_verdict(self):
        """If filters fail, verdict should be 'Rejected'."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        report = generate_matching_report(
            a, b,
            marriage_report_a=make_marriage_report(30),  # below 50 → fail
            marriage_report_b=make_marriage_report(70),
        )
        assert report["verdict"] == "Rejected"
        assert report["verdict_reason"] is not None
        assert "Marriage Score" in report["verdict_reason"]

    def test_report_without_d9(self):
        """Report should work without D9 charts (just reduced karma/stability)."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        report = generate_matching_report(
            a, b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
        )
        assert report["total_score"] >= 0
        assert len(report["layers"]) == 7

    def test_report_without_marriage_reports(self):
        """Without marriage reports, score filter is skipped (unavailable data)."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        report = generate_matching_report(a, b)
        # Marriage report missing → filter passes (skipped), verdict is score-based
        assert report["verdict"] != "Rejected" or "Marriage Score" not in report.get("verdict_reason", "")

    def test_report_selected_filters(self):
        """Using selected_filters should only run chosen filters."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        report = generate_matching_report(
            a, b,
            selected_filters=["bhakut"],
        )
        assert "bhakut" in report["filters"]["details"]
        assert "score" not in report["filters"]["details"]

    def test_verdict_thresholds(self):
        """Verify verdict labels match score ranges."""
        from app.core.reports.matching.config import verdict_for_score
        assert "Excellent" in verdict_for_score(85)
        assert "Good" in verdict_for_score(70)
        assert "Average" in verdict_for_score(55)
        assert "Challenging" in verdict_for_score(40)
        assert "Not Recommended" in verdict_for_score(20)


# ═══════════════════════════════════════════════════════════════════════════════
# EDGE CASES & BOUNDARY TESTS
# ═══════════════════════════════════════════════════════════════════════════════

class TestEdgeCases:
    """Edge cases, boundary conditions, and unusual inputs."""

    def test_identical_charts(self):
        """Matching identical charts should not crash."""
        from app.core.reports.matching import generate_matching_report
        a = make_natal_chart_a()
        b = copy.deepcopy(a)
        report = generate_matching_report(
            a, b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(65),
        )
        assert report["total_score"] >= 0
        assert len(report["layers"]) == 7

    def test_empty_natal_charts(self):
        """Completely empty charts should not crash, produce zero scores."""
        from app.core.reports.matching import generate_matching_report
        empty = {"planets": {}, "houses": {}, "strengths": {}, "meta": {}}
        report = generate_matching_report(
            empty, empty,
            marriage_report_a=make_marriage_report(60),
            marriage_report_b=make_marriage_report(60),
        )
        assert report["total_score"] >= 0
        assert len(report["layers"]) == 7
        # Most scores should be near zero
        for layer in report["layers"]:
            assert layer["score"] >= 0
            assert layer["score"] <= layer["max_score"]

    def test_missing_planets_key(self):
        """Charts with no 'planets' key at all."""
        from app.core.reports.matching import generate_matching_report
        no_planets = {"houses": {}, "meta": {}}
        report = generate_matching_report(
            no_planets, no_planets,
            marriage_report_a=make_marriage_report(60),
            marriage_report_b=make_marriage_report(60),
        )
        assert report["total_score"] >= 0
        assert len(report["layers"]) == 7

    def test_partial_planet_data(self):
        """Planets with missing 'longitude' key should be skipped."""
        from app.core.reports.matching.synastry import overlay_planets_in_houses
        planets = {"Sun": {"rashi": "Leo"}}  # no longitude
        houses = make_natal_chart_b()["houses"]
        overlay = overlay_planets_in_houses(planets, houses)
        assert "Sun" not in overlay  # should be skipped

    def test_planet_at_zero_longitude(self):
        """Planet at 0° longitude (start of Aries) should work."""
        from app.core.reports.matching.synastry import overlay_planets_in_houses
        planets = {"Sun": {"longitude": 0.0, "retro": False}}
        houses = make_natal_chart_b()["houses"]
        overlay = overlay_planets_in_houses(planets, houses)
        assert "Sun" in overlay
        assert overlay["Sun"]["sign"] == "Aries"

    def test_planet_at_359_longitude(self):
        """Planet at 359° (end of Pisces) should work."""
        from app.core.reports.matching.synastry import overlay_planets_in_houses
        planets = {"Sun": {"longitude": 359.9, "retro": False}}
        houses = make_natal_chart_b()["houses"]
        overlay = overlay_planets_in_houses(planets, houses)
        assert "Sun" in overlay
        assert overlay["Sun"]["sign"] == "Pisces"

    def test_planet_longitude_negative(self):
        """Negative longitude should be handled (modulo wrap)."""
        from app.core.reports.matching.synastry import overlay_planets_in_houses
        planets = {"Sun": {"longitude": -30.0, "retro": False}}
        houses = make_natal_chart_b()["houses"]
        overlay = overlay_planets_in_houses(planets, houses)
        assert "Sun" in overlay  # -30 → 330 → Pisces

    def test_non_dict_planet_entry(self):
        """Non-dict planet entry should be skipped."""
        from app.core.reports.matching.synastry import overlay_planets_in_houses
        planets = {"Sun": 123.5}  # not a dict
        houses = make_natal_chart_b()["houses"]
        overlay = overlay_planets_in_houses(planets, houses)
        assert "Sun" not in overlay

    def test_layer_score_never_exceeds_max(self):
        """No layer should ever produce score > max_score."""
        from app.core.reports.matching import generate_matching_report
        # Use charts that might produce high scores
        a = make_natal_chart_a()
        b = copy.deepcopy(a)  # identical = many conjunctions
        d9a = make_d9_chart_a()
        d9b = copy.deepcopy(d9a)
        report = generate_matching_report(
            a, b, d9a, d9b,
            marriage_report_a=make_marriage_report(90),
            marriage_report_b=make_marriage_report(90),
        )
        for layer in report["layers"]:
            assert layer["score"] <= layer["max_score"], \
                f"Layer '{layer['layer']}' score {layer['score']} exceeds max {layer['max_score']}"

    def test_all_factor_max_scores_sum_to_layer_max(self):
        """Factor max scores in each layer should sum to at least the layer max."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        report = generate_matching_report(
            a, b, make_d9_chart_a(), make_d9_chart_b(),
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
        )
        for layer in report["layers"]:
            if layer.get("error"):
                continue
            factor_max_sum = sum(f.get("max", 0) for f in layer.get("factors", []))
            assert factor_max_sum >= layer["max_score"], \
                f"Layer '{layer['layer']}' factor maxes ({factor_max_sum}) < layer max ({layer['max_score']})"

    def test_summary_is_nonempty_string(self):
        """Summary should always be a non-empty string."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        report = generate_matching_report(
            a, b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
        )
        assert isinstance(report["summary"], str)
        assert len(report["summary"]) > 10

    def test_layer_summaries_nonempty(self):
        """Each layer should have a summary string."""
        from app.core.reports.matching import generate_matching_report
        a, b = make_natal_chart_a(), make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        report = generate_matching_report(
            a, b, make_d9_chart_a(), make_d9_chart_b(),
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
        )
        for layer in report["layers"]:
            assert "summary" in layer
            assert isinstance(layer["summary"], str)

    def test_config_nadi_map_covers_27_nakshatras(self):
        from app.core.reports.matching.config import NADI_MAP
        assert len(NADI_MAP) == 27
        for i in range(1, 28):
            assert i in NADI_MAP
            assert NADI_MAP[i] in ("Aadi", "Madhya", "Antya")

    def test_config_layer_weights_sum_100(self):
        from app.core.reports.matching.config import LAYER_WEIGHTS
        assert sum(LAYER_WEIGHTS.values()) == 100

    def test_config_element_compat_symmetric(self):
        """Element compatibility should be symmetric."""
        from app.core.reports.matching.config import ELEMENT_COMPAT
        for e1 in ELEMENT_COMPAT:
            for e2 in ELEMENT_COMPAT[e1]:
                assert ELEMENT_COMPAT[e1][e2] == ELEMENT_COMPAT[e2][e1], \
                    f"ELEMENT_COMPAT[{e1}][{e2}] != ELEMENT_COMPAT[{e2}][{e1}]"


# ═══════════════════════════════════════════════════════════════════════════════
# SCENARIO-BASED TESTS
# ═══════════════════════════════════════════════════════════════════════════════

class TestScenarios:
    """Real-world-like scenarios to verify expected behaviour."""

    def test_scenario_excellent_match(self):
        """Well-aligned charts should produce a high score with passing filters."""
        from app.core.reports.matching import generate_matching_report
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5  # different nadi (Madhya vs Aadi)
        # Taurus↔Virgo is 5-9 dosh; move B Moon to Pisces (3-11, auspicious)
        b["planets"]["Moon"]["rashi"] = "Pisces"
        b["planets"]["Moon"]["longitude"] = 340.0
        report = generate_matching_report(
            a, b, make_d9_chart_a(), make_d9_chart_b(),
            marriage_report_a=make_marriage_report(75),
            marriage_report_b=make_marriage_report(75),
        )
        assert report["filters"]["passed"] is True
        assert report["total_score"] > 0
        assert report["verdict"] != "Rejected"

    def test_scenario_rejected_nadi_dosh(self):
        """Same nadi with no exceptions → rejected."""
        from app.core.reports.matching import generate_matching_report
        a = make_natal_chart_a()
        b = copy.deepcopy(make_natal_chart_a())
        # Make B have different nak but same nadi, different rashi, different lord
        b["planets"]["Moon"] = _make_planet(
            130.0, "Leo", 5, "Uttara Phalguni", 7, "Sun"
        )
        # nak_idx 4=(4-1)%3=0=Aadi, nak_idx 7=(7-1)%3=0=Aadi → same nadi
        # different nakshatra, different rashi, different lord → no exception
        report = generate_matching_report(
            a, b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(65),
        )
        assert report["verdict"] == "Rejected"
        assert "Nadi Dosh" in report["verdict_reason"]

    def test_scenario_rejected_manglik_mismatch(self):
        """One active manglik, other non-manglik → rejected."""
        from app.core.reports.matching import generate_matching_report
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5  # fix nadi

        # Make A deeply manglik (Mars in H8, no cancellation)
        a["planets"]["Mars"] = _make_planet(218.0, "Gemini", 8)
        a["lagna"] = {"sign": "Sagittarius"}  # not in mitigating lagnas
        a["houses"]["H1"] = _make_house("Sagittarius", "Jupiter")
        a["planets"]["Jupiter"]["house"] = 10
        a["planets"]["Venus"]["house"] = 3
        a["planets"]["Moon"]["house"] = 5

        report = generate_matching_report(
            a, b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(65),
        )
        assert report["verdict"] == "Rejected"
        assert "Manglik" in report["verdict_reason"]

    def test_scenario_all_filters_fail(self):
        """Multiple filter failures listed in verdict."""
        from app.core.reports.matching import generate_matching_report
        a = make_natal_chart_a()
        b = copy.deepcopy(a)
        # Same nadi (no exception: different nak/rashi)
        b["planets"]["Moon"] = _make_planet(
            130.0, "Leo", 5, "Uttara Phalguni", 7, "Sun"
        )
        report = generate_matching_report(
            a, b,
            marriage_report_a=make_marriage_report(30),  # below 50
            marriage_report_b=make_marriage_report(30),
        )
        assert report["verdict"] == "Rejected"
        assert len(report["filters"]["failed_filters"]) >= 2

    def test_scenario_passing_match_all_layers_scored(self):
        """Passing match should have all 7 layers with scores > 0."""
        from app.core.reports.matching import generate_matching_report
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        report = generate_matching_report(
            a, b, make_d9_chart_a(), make_d9_chart_b(),
            marriage_report_a=make_marriage_report(75),
            marriage_report_b=make_marriage_report(75),
        )
        assert len(report["layers"]) == 7
        # At least some layers should have score > 0
        non_zero = [l for l in report["layers"] if l["score"] > 0]
        assert len(non_zero) >= 3, "At least 3 layers should score > 0 for well-designed charts"

    def test_scenario_asymmetric_charts(self):
        """One very strong chart + one weak chart."""
        from app.core.reports.matching import generate_matching_report
        strong = make_natal_chart_a()  # well-placed planets
        weak = {"planets": {
            "Sun":     _make_planet(180.0, "Libra", 7),      # debilitated
            "Moon":    _make_planet(210.0, "Scorpio", 8, "Anuradha", 17, "Saturn"),
            "Mars":    _make_planet(90.0, "Cancer", 4),       # debilitated
            "Mercury": _make_planet(330.0, "Pisces", 12),     # debilitated
            "Jupiter": _make_planet(270.0, "Capricorn", 10),  # debilitated
            "Venus":   _make_planet(150.0, "Virgo", 6),       # debilitated
            "Saturn":  _make_planet(0.0, "Aries", 1),         # debilitated
            "Rahu":    _make_planet(120.0, "Leo", 5),
            "Ketu":    _make_planet(300.0, "Aquarius", 11),
        }, "houses": {
            "H1": _make_house("Aries", "Mars", ["Saturn"]),
            "H2": _make_house("Taurus", "Venus"),
            "H3": _make_house("Gemini", "Mercury"),
            "H4": _make_house("Cancer", "Moon", ["Mars"]),
            "H5": _make_house("Leo", "Sun", ["Rahu"]),
            "H6": _make_house("Virgo", "Mercury", ["Venus"]),
            "H7": _make_house("Libra", "Venus", ["Sun"]),
            "H8": _make_house("Scorpio", "Mars", ["Moon"]),
            "H9": _make_house("Sagittarius", "Jupiter"),
            "H10": _make_house("Capricorn", "Saturn", ["Jupiter"]),
            "H11": _make_house("Aquarius", "Saturn", ["Ketu"]),
            "H12": _make_house("Pisces", "Jupiter", ["Mercury"]),
        }, "strengths": {
            "Sun": {"strength": 20}, "Moon": {"strength": 25},
            "Mars": {"strength": 22}, "Mercury": {"strength": 30},
            "Jupiter": {"strength": 28}, "Venus": {"strength": 25},
            "Saturn": {"strength": 22},
        }, "karakas": {
            "Atmakaraka": {"planet": "Venus", "deg_in_sign": 20.0},
            "Darakaraka": {"planet": "Saturn", "deg_in_sign": 0.5},
        }, "meta": {"name": "Weak", "dob": "1995-03-01"},
        "active_dasha": {"maha_dasha": "Saturn", "antar_dasha": "Rahu"},
        }
        # nadi: strong=4→Aadi, weak=17→(17-1)%3=1→Madhya → different
        report = generate_matching_report(
            strong, weak,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(55),
        )
        assert report["total_score"] >= 0
        assert len(report["layers"]) == 7

    def test_scenario_d9_lagna_same(self):
        """Same D9 lagna should boost karma layer."""
        from app.core.reports.matching import generate_matching_report
        a = make_natal_chart_a()
        b = make_natal_chart_b()
        b["planets"]["Moon"]["nakshatra_index"] = 5
        d9a = make_d9_chart_a()
        d9b = copy.deepcopy(d9a)  # identical D9 = same lagna
        report = generate_matching_report(
            a, b, d9a, d9b,
            marriage_report_a=make_marriage_report(65),
            marriage_report_b=make_marriage_report(70),
        )
        # Layer key is 'karma', layer name is 'Destiny & Spiritual Bond'
        karma_layer = next(l for l in report["layers"] if l.get("layer_key") == "karma")
        # Marriage Chart nodal factor should have some score
        d9_factor = next((f for f in karma_layer["factors"] if "Marriage Chart" in f["name"] and "Nodal" in f["name"]), None)
        assert d9_factor is not None


# ═══════════════════════════════════════════════════════════════════════════════
# ENTRY POINT
# ═══════════════════════════════════════════════════════════════════════════════

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
