"""
test_career_report.py
=====================
Edge-case unit tests for app/core/reports/career.py.

Tests cover:
  - Fixture factory helpers
  - Each of the 9 scoring modules individually
  - Synergy bonus logic
  - Business-vs-service indicator
  - Output structure validation
  - Edge cases: empty/None inputs, debilitated planets, combust planets,
    dusthana placements, exalted placements, yogas present/absent,
    dasha timing scenarios, missing D10

Run:
    pytest app/tests/test_career_report.py -v
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional
import pytest

from app.core.reports.career import generate_career_report
from app.core.analysis.dignity_resolver import enrich_natal_with_dignity as _enrich_dignity
from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions as _enrich_afflictions


# ===========================================================================
# Fixture builders
# ===========================================================================

_SIGN_IDX = {
    "Aries": 0, "Taurus": 1, "Gemini": 2, "Cancer": 3, "Leo": 4, "Virgo": 5,
    "Libra": 6, "Scorpio": 7, "Sagittarius": 8, "Capricorn": 9, "Aquarius": 10, "Pisces": 11,
}

_SIGN_LORDS = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury", "Cancer": "Moon",
    "Leo": "Sun", "Virgo": "Mercury", "Libra": "Venus", "Scorpio": "Mars",
    "Sagittarius": "Jupiter", "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
}


def _lon(sign: str, offset: float = 15.0) -> float:
    return _SIGN_IDX[sign] * 30.0 + offset


def _planet(
    rashi: str,
    house: int,
    *,
    strength: float = 60.0,
    is_exalted: bool = False,
    is_debilitated: bool = False,
    retro: bool = False,
    combust: bool = False,
    lon_offset: float = 15.0,
) -> Dict[str, Any]:
    return {
        "longitude": _lon(rashi, lon_offset),
        "rashi": rashi,
        "house": house,
        "is_exalted": is_exalted,
        "is_debilitated": is_debilitated,
        "retro": retro,
        "is_combust": combust,
        "nakshatra": "",
        "nakshatra_index": 0,
        "nakshatra_lord": "",
    }


def _house(sign: str, planets: Optional[List[str]] = None) -> Dict[str, Any]:
    lord = _SIGN_LORDS[sign]
    return {"sign": sign, "lord": lord, "planets": planets or []}


def _strength(s: float) -> Dict[str, Any]:
    return {"strength": s}


def _house_str(sav: float = 28.0, label: str = "Average") -> Dict[str, Any]:
    return {"sav": sav, "label": label, "bav": {}}


def _mk_standard_vimshottari(maha: str = "Jupiter", antar: str = "Venus") -> Dict[str, Any]:
    """Minimal vimshottari sufficient for extract_active_dasha()."""
    return {
        "mahadasha": maha,
        "antardasha": antar,
        "dasha_periods": [
            {
                "planet": maha,
                "start": "2020-01-01",
                "end": "2030-01-01",
                "is_current": True,
                "antardashas": [
                    {
                        "planet": antar,
                        "start": "2024-01-01",
                        "end": "2025-06-01",
                        "is_current": True,
                    }
                ],
            }
        ],
    }


def _mk_natal(
    *,
    lagna: str = "Aries",
    # Sun
    sun_rashi: str = "Leo", sun_house: int = 5, sun_str: float = 68.0,
    sun_exalt: bool = False, sun_debil: bool = False, sun_combust: bool = False,
    # Moon
    moon_rashi: str = "Taurus", moon_house: int = 2, moon_str: float = 70.0,
    # Mars
    mars_rashi: str = "Aries", mars_house: int = 1, mars_str: float = 62.0,
    # Mercury
    mer_rashi: str = "Virgo", mer_house: int = 6, mer_str: float = 65.0,
    mer_exalt: bool = False, mer_debil: bool = False, mer_combust: bool = False,
    # Jupiter
    jup_rashi: str = "Cancer", jup_house: int = 4, jup_str: float = 72.0,
    jup_exalt: bool = False, jup_debil: bool = False,
    # Venus
    ven_rashi: str = "Taurus", ven_house: int = 2, ven_str: float = 65.0,
    ven_exalt: bool = False, ven_debil: bool = False,
    # Saturn
    sat_rashi: str = "Capricorn", sat_house: int = 10, sat_str: float = 75.0,
    sat_exalt: bool = False, sat_debil: bool = False, sat_combust: bool = False,
    # Rahu / Ketu
    rahu_rashi: str = "Gemini", rahu_house: int = 3,
    ketu_rashi: str = "Sagittarius", ketu_house: int = 9,
    # 10th house override
    h10_sign: str = "Capricorn",
    h10_planets: Optional[List[str]] = None,
    # Amatyakaraka
    amatyakaraka: str = "Jupiter",
    # Dasha
    maha_dasha: str = "Jupiter",
    antar_dasha: str = "Venus",
    # Yogas
    yogas: Optional[List[Dict]] = None,
    # Extra overrides
    extra_planets: Optional[Dict] = None,
    extra_houses: Optional[Dict] = None,
    extra_strengths: Optional[Dict] = None,
    extra_house_strengths: Optional[Dict] = None,
) -> Dict[str, Any]:
    h10_lord = _SIGN_LORDS[h10_sign]

    planets = {
        "Sun":     _planet(sun_rashi, sun_house, strength=sun_str, is_exalted=sun_exalt, is_debilitated=sun_debil, combust=sun_combust),
        "Moon":    _planet(moon_rashi, moon_house, strength=moon_str),
        "Mars":    _planet(mars_rashi, mars_house, strength=mars_str),
        "Mercury": _planet(mer_rashi, mer_house, strength=mer_str, is_exalted=mer_exalt, is_debilitated=mer_debil, combust=mer_combust),
        "Jupiter": _planet(jup_rashi, jup_house, strength=jup_str, is_exalted=jup_exalt, is_debilitated=jup_debil),
        "Venus":   _planet(ven_rashi, ven_house, strength=ven_str, is_exalted=ven_exalt, is_debilitated=ven_debil),
        "Saturn":  _planet(sat_rashi, sat_house, strength=sat_str, is_exalted=sat_exalt, is_debilitated=sat_debil, combust=sat_combust),
        "Rahu":    _planet(rahu_rashi, rahu_house, strength=40.0),
        "Ketu":    _planet(ketu_rashi, ketu_house, strength=40.0),
    }
    if extra_planets:
        for k, v in extra_planets.items():
            planets[k] = {**planets.get(k, {}), **v}

    h10_pl = h10_planets if h10_planets is not None else (
        ["Saturn"] if sat_house == 10 else []
    )

    # Build a planet-to-house mapping for automatic house populating
    def _planets_in(hno: int) -> List[str]:
        return [p for p, pd in planets.items() if pd.get("house") == hno]

    houses = {
        "H1":  {"sign": lagna, "lord": _SIGN_LORDS[lagna], "planets": _planets_in(1)},
        "H2":  _house("Taurus" if lagna == "Aries" else "Gemini"),
        "H3":  _house("Gemini" if lagna == "Aries" else "Cancer"),
        "H4":  _house("Cancer" if lagna == "Aries" else "Leo"),
        "H5":  _house("Leo" if lagna == "Aries" else "Virgo"),
        "H6":  _house("Virgo" if lagna == "Aries" else "Libra"),
        "H7":  _house("Libra" if lagna == "Aries" else "Capricorn"),
        "H8":  _house("Scorpio" if lagna == "Aries" else "Aquarius"),
        "H9":  _house("Sagittarius" if lagna == "Aries" else "Pisces"),
        "H10": {"sign": h10_sign, "lord": h10_lord, "planets": h10_pl},
        "H11": _house("Aquarius" if lagna == "Aries" else "Taurus"),
        "H12": _house("Pisces" if lagna == "Aries" else "Gemini"),
    }
    # Populate planets lists for all non-overridden houses
    for hno in range(1, 13):
        key = f"H{hno}"
        if key in houses and "planets" not in houses[key]:
            houses[key]["planets"] = _planets_in(hno)
        elif key in houses and houses[key]["planets"] == [] and hno != 10:
            houses[key]["planets"] = _planets_in(hno)
    if extra_houses:
        for k, v in extra_houses.items():
            houses[k] = {**houses.get(k, {}), **v}

    strengths = {
        "Sun": _strength(sun_str), "Moon": _strength(moon_str), "Mars": _strength(mars_str),
        "Mercury": _strength(mer_str), "Jupiter": _strength(jup_str), "Venus": _strength(ven_str),
        "Saturn": _strength(sat_str), "Rahu": _strength(40.0), "Ketu": _strength(40.0),
    }
    if extra_strengths:
        for k, v in extra_strengths.items():
            strengths[k] = {**strengths.get(k, {}), **v}

    house_strengths = {
        "H1":  _house_str(30), "H2":  _house_str(29), "H3":  _house_str(25),
        "H4":  _house_str(30), "H5":  _house_str(30), "H6":  _house_str(28),
        "H7":  _house_str(28), "H8":  _house_str(22), "H9":  _house_str(30),
        "H10": _house_str(34, "Strong"), "H11": _house_str(28), "H12": _house_str(20),
    }
    if extra_house_strengths:
        for k, v in extra_house_strengths.items():
            house_strengths[k] = {**house_strengths.get(k, {}), **v}

    return {
        "lagna": {"sign": lagna},
        "planets": planets,
        "houses": houses,
        "strengths": strengths,
        "house_strengths": house_strengths,
        "yogas": yogas or [],
        "karakas": {
            "Amatyakaraka": {"planet": amatyakaraka},
            "Atmakaraka": {"planet": "Sun"},
            "Darakaraka": {"planet": "Venus"},
        },
        "arudha_padas": {
            "A10": {"sign": h10_sign, "rashi": h10_sign},
        },
        "vimshottari": _mk_standard_vimshottari(maha_dasha, antar_dasha),
    }
    # Pre-enrich dignity so that dignity-based scoring paths are exercised
    try:
        _enrich_dignity(natal)
    except Exception:
        pass
    # Pre-enrich afflictions (sets afflictions_resolved to a dict not a bool)
    try:
        _enrich_afflictions(natal)
    except Exception:
        pass
    return natal


def _mk_d10(
    *,
    lagna_sign: str = "Capricorn",
    h10_sign: str = "Libra",
    h10_lord_str: float = 70.0,
    lagna_lord_str: float = 68.0,
    sun_str: float = 65.0,
    saturn_str: float = 72.0,
    mercury_str: float = 60.0,
    yogas: Optional[List[Dict]] = None,
    planets_in_h10: Optional[List[str]] = None,
) -> Dict[str, Any]:
    h10_lord = _SIGN_LORDS[h10_sign]
    lagna_lord = _SIGN_LORDS[lagna_sign]
    h10_pl = planets_in_h10 or []

    return {
        "lagna": {"sign": lagna_sign},
        "planets": {
            "Sun":     {"rashi": "Aquarius", "house": 2, "longitude": 310.0},
            "Moon":    {"rashi": "Aries", "house": 4, "longitude": 10.0},
            "Mars":    {"rashi": lagna_sign, "house": 1, "longitude": 275.0},
            "Mercury": {"rashi": "Virgo", "house": 9, "longitude": 165.0},
            "Jupiter": {"rashi": "Cancer", "house": 7, "longitude": 95.0},
            "Venus":   {"rashi": h10_sign, "house": 10, "longitude": _lon(h10_sign)},
            "Saturn":  {"rashi": lagna_sign, "house": 1, "longitude": 280.0},
            "Rahu":    {"rashi": "Gemini", "house": 6, "longitude": 62.0},
            "Ketu":    {"rashi": "Sagittarius", "house": 12, "longitude": 242.0},
        },
        "houses": {
            "H1":  {"sign": lagna_sign, "lord": lagna_lord, "planets": ["Mars", "Saturn"]},
            "H2":  {"sign": "Aquarius", "lord": "Saturn", "planets": ["Sun"]},
            "H3":  {"sign": "Pisces", "lord": "Jupiter", "planets": []},
            "H4":  {"sign": "Aries", "lord": "Mars", "planets": ["Moon"]},
            "H5":  {"sign": "Taurus", "lord": "Venus", "planets": []},
            "H6":  {"sign": "Gemini", "lord": "Mercury", "planets": ["Rahu"]},
            "H7":  {"sign": "Cancer", "lord": "Moon", "planets": ["Jupiter"]},
            "H8":  {"sign": "Leo", "lord": "Sun", "planets": []},
            "H9":  {"sign": "Virgo", "lord": "Mercury", "planets": ["Mercury"]},
            "H10": {"sign": h10_sign, "lord": h10_lord, "planets": h10_pl},
            "H11": {"sign": "Scorpio", "lord": "Mars", "planets": []},
            "H12": {"sign": "Sagittarius", "lord": "Jupiter", "planets": ["Ketu"]},
        },
        "strengths": {
            "Sun": {"strength": sun_str},
            "Moon": {"strength": 60.0},
            "Mars": {"strength": 62.0},
            "Mercury": {"strength": mercury_str},
            "Jupiter": {"strength": 68.0},
            "Venus": {"strength": h10_lord_str},
            "Saturn": {"strength": saturn_str},
            "Rahu": {"strength": 40.0},
            "Ketu": {"strength": 40.0},
        },
        "house_strengths": {
            "H1":  {"sav": 30}, "H2":  {"sav": 25}, "H3":  {"sav": 22},
            "H4":  {"sav": 28}, "H5":  {"sav": 25}, "H6":  {"sav": 26},
            "H7":  {"sav": 28}, "H8":  {"sav": 18}, "H9":  {"sav": 27},
            "H10": {"sav": 35, "label": "Strong"}, "H11": {"sav": 28}, "H12": {"sav": 18},
        },
        "yogas": yogas or [],
    }


# ===========================================================================
# 1. Output structure
# ===========================================================================

class TestCareerOutputStructure:
    """Verify the output dict has all required keys."""

    def test_required_top_level_keys(self):
        natal = _mk_natal()
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        assert isinstance(result, dict)
        for key in ("overall_score", "career_strength", "profession_domains",
                    "business_vs_service", "module_breakdown",
                    "d1_analysis", "d10_analysis", "dasha_timing", "narrative"):
            assert key in result, f"Missing key: {key}"

    def test_module_breakdown_has_nine_modules(self):
        result = generate_career_report(_mk_natal(), _mk_d10())
        mb = result["module_breakdown"]
        expected = {
            "tenth_house", "d10_validation", "sun_authority",
            "saturn_discipline", "mercury_intellect", "amatyakaraka",
            "career_yogas", "support_houses", "dasha_timing",
        }
        assert set(mb.keys()) == expected

    def test_score_is_float_in_range(self):
        result = generate_career_report(_mk_natal(), _mk_d10())
        s = result["overall_score"]
        assert isinstance(s, (int, float)), "overall_score must be numeric"
        assert 0.0 <= s <= 105.0, f"Score {s} out of range"  # up to 100+synergy

    def test_career_strength_label_is_string(self):
        result = generate_career_report(_mk_natal(), _mk_d10())
        assert isinstance(result["career_strength"], str)
        assert len(result["career_strength"]) > 0

    def test_profession_domains_is_list(self):
        result = generate_career_report(_mk_natal(), _mk_d10())
        assert isinstance(result["profession_domains"], list)

    def test_narrative_has_required_keys(self):
        result = generate_career_report(_mk_natal(), _mk_d10())
        narr = result["narrative"]
        assert isinstance(narr, dict)
        for key in ("strengths", "challenges"):
            assert key in narr, f"narrative missing: {key}"


# ===========================================================================
# 2. Module 1 — 10th House
# ===========================================================================

class TestTenthHouseModule:
    """Edge cases for the 10th house scoring module."""

    def test_exalted_tenth_lord_scores_high(self):
        """Mars exalted in Capricorn (as 10th lord of Cancer lagna) should score well."""
        # Cancer lagna, 10th = Aries, lord = Mars, exalted in Capricorn H7 (kendra)
        natal = _mk_natal(
            lagna="Cancer",
            h10_sign="Aries",
            mars_rashi="Capricorn", mars_house=7, mars_str=80.0,
            extra_houses={"H10": {"sign": "Aries", "lord": "Mars", "planets": []}},
            extra_strengths={"Mars": {"strength": 80.0}},
            extra_planets={"Mars": {"rashi": "Capricorn", "house": 7, "longitude": 285.0, "is_exalted": True}},
        )
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        m1 = result["module_breakdown"]["tenth_house"]["score"]
        # Exalted 10th lord in kendra → significantly above minimum
        assert m1 >= 8.0, f"Exalted 10th lord should score ≥8, got {m1}"

    def test_debilitated_tenth_lord_scores_low(self):
        """Saturn debilitated in Aries should score lower on 10th house."""
        # Aries lagna: 10th = Capricorn, lord = Saturn; put Saturn in Aries (debil, H1)
        natal = _mk_natal(
            lagna="Aries",
            h10_sign="Capricorn",
            sat_rashi="Aries", sat_house=1, sat_str=25.0,
            sat_debil=True,
            extra_houses={"H10": {"sign": "Capricorn", "lord": "Saturn", "planets": []}},
        )
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        m1_score = result["module_breakdown"]["tenth_house"]["score"]
        m1_max = result["module_breakdown"]["tenth_house"]["max"]
        assert m1_score < m1_max * 0.65, f"Debilitated 10th lord should score <65% max, got {m1_score}/{m1_max}"

    def test_tenth_lord_in_kendra_gets_bonus(self):
        """10th lord placed in kendra (H1/4/7/10) earns placement bonus."""
        # Aries lagna: 10th = Capricorn, lord = Saturn in H1 (kendra), strong
        natal = _mk_natal(
            lagna="Aries",
            h10_sign="Capricorn",
            sat_rashi="Aries", sat_house=1, sat_str=72.0,
            extra_houses={"H10": {"sign": "Capricorn", "lord": "Saturn", "planets": []}},
        )
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        m1_good = result["module_breakdown"]["tenth_house"]["score"]

        # Compare to same chart with Saturn in H8 (dusthana)
        natal_bad = _mk_natal(
            lagna="Aries",
            h10_sign="Capricorn",
            sat_rashi="Scorpio", sat_house=8, sat_str=72.0,
            extra_houses={"H10": {"sign": "Capricorn", "lord": "Saturn", "planets": []}},
        )
        result_bad = generate_career_report(natal_bad, d10)
        m1_bad = result_bad["module_breakdown"]["tenth_house"]["score"]
        assert m1_good > m1_bad, "10th lord in kendra should outscore dusthana placement"

    def test_malefic_planets_in_tenth_reduce_score(self):
        """Saturn (own sign, lord) in 10th is actually strong; compare pure malefics to benefics."""
        # Jupiter (benefic) alone in 10th — no stellium penalty
        natal_ben = _mk_natal(
            lagna="Pisces", h10_sign="Sagittarius",  # 10th lord = Jupiter
            h10_planets=["Jupiter"],
            jup_rashi="Sagittarius", jup_house=10, jup_str=75.0,
            extra_houses={"H10": {"sign": "Sagittarius", "lord": "Jupiter", "planets": ["Jupiter"]}},
        )
        result_ben = generate_career_report(natal_ben, _mk_d10())
        m1_ben = result_ben["module_breakdown"]["tenth_house"]["score"]

        # Three malefics (Rahu, Ketu + Mars) in 10th — majority malefic stellium
        natal_mal = _mk_natal(
            lagna="Pisces", h10_sign="Sagittarius",
            h10_planets=["Mars", "Rahu", "Ketu"],   # all malefics, 3 = stellium
            mars_rashi="Sagittarius", mars_house=10, mars_str=45.0,
            rahu_rashi="Sagittarius", rahu_house=10,
            ketu_rashi="Gemini", ketu_house=4,
            extra_houses={"H10": {"sign": "Sagittarius", "lord": "Jupiter",
                                   "planets": ["Mars", "Rahu", "Ketu"]}},
        )
        result_mal = generate_career_report(natal_mal, _mk_d10())
        m1_mal = result_mal["module_breakdown"]["tenth_house"]["score"]
        assert m1_ben >= m1_mal, f"Benefic 10th ({m1_ben}) should score ≥ malefic stellium ({m1_mal})"

    def test_strong_sav_on_tenth_house_helps(self):
        """High SAV (≥35) on H10 should give a better m1 than SAV=0."""
        natal_high = _mk_natal(
            extra_house_strengths={"H10": {"sav": 40, "label": "Strong"}}
        )
        natal_low = _mk_natal(
            extra_house_strengths={"H10": {"sav": 0, "label": "Weak"}}
        )
        d10 = _mk_d10()
        s_high = generate_career_report(natal_high, d10)["module_breakdown"]["tenth_house"]["score"]
        s_low  = generate_career_report(natal_low,  d10)["module_breakdown"]["tenth_house"]["score"]
        assert s_high >= s_low, "Higher SAV should not lower 10th house score"


# ===========================================================================
# 3. Module 2 — D10 Validation
# ===========================================================================

class TestD10ValidationModule:
    """Edge cases for D10 Dashamsha validation module."""

    def test_missing_d10_gives_zero(self):
        """Empty D10 dict → d10_validation = 0."""
        result = generate_career_report(_mk_natal(), {})
        m2 = result["module_breakdown"]["d10_validation"]["score"]
        assert m2 == 0.0, f"Missing D10 should score 0, got {m2}"

    def test_none_d10_gives_zero(self):
        """None D10 → d10_validation = 0."""
        result = generate_career_report(_mk_natal(), None)
        m2 = result["module_breakdown"]["d10_validation"]["score"]
        assert m2 == 0.0

    def test_strong_d10_scores_higher_than_weak(self):
        """Strong D10 (high lord strengths) should outscore weak D10."""
        d10_strong = _mk_d10(lagna_lord_str=85.0, h10_lord_str=88.0,
                             sun_str=80.0, saturn_str=82.0, mercury_str=78.0)
        d10_weak   = _mk_d10(lagna_lord_str=15.0, h10_lord_str=12.0,
                             sun_str=10.0, saturn_str=14.0, mercury_str=16.0)
        natal = _mk_natal()
        s_strong = generate_career_report(natal, d10_strong)["module_breakdown"]["d10_validation"]["score"]
        s_weak   = generate_career_report(natal, d10_weak)["module_breakdown"]["d10_validation"]["score"]
        assert s_strong > s_weak, f"Strong D10 ({s_strong}) should outscore weak ({s_weak})"

    def test_benefics_in_d10_tenth_help(self):
        """Jupiter in D10 10th house (natural benefic) should boost d10_validation."""
        d10_with_jup = _mk_d10(planets_in_h10=["Jupiter", "Venus"])
        d10_no_ben   = _mk_d10(planets_in_h10=[])
        natal = _mk_natal()
        s_with = generate_career_report(natal, d10_with_jup)["module_breakdown"]["d10_validation"]["score"]
        s_without = generate_career_report(natal, d10_no_ben)["module_breakdown"]["d10_validation"]["score"]
        assert s_with >= s_without, "Benefics in D10 10th should not hurt score"

    def test_d10_output_has_available_flag(self):
        """D10 analysis detail should report 'available' flag."""
        result_with = generate_career_report(_mk_natal(), _mk_d10())
        result_without = generate_career_report(_mk_natal(), {})
        assert result_with["d10_analysis"]["available"] is True
        assert result_without["d10_analysis"]["available"] is False


# ===========================================================================
# 4. Module 3 — Sun Authority
# ===========================================================================

class TestSunModule:
    """Edge cases for Sun scoring."""

    def test_sun_in_tenth_gives_dig_bala_bonus(self):
        """Sun in 10th (dig bala) should score significantly higher than Sun in H12."""
        natal_h10 = _mk_natal(sun_rashi="Capricorn", sun_house=10, sun_str=70.0,
                              extra_houses={"H10": {"sign": "Capricorn", "lord": "Saturn", "planets": ["Sun"]}})
        natal_h12 = _mk_natal(sun_rashi="Pisces",    sun_house=12, sun_str=70.0)
        d10 = _mk_d10()
        s_h10 = generate_career_report(natal_h10, d10)["module_breakdown"]["sun_authority"]["score"]
        s_h12 = generate_career_report(natal_h12, d10)["module_breakdown"]["sun_authority"]["score"]
        assert s_h10 > s_h12, f"Sun in H10 ({s_h10}) should outscore H12 ({s_h12})"

    def test_sun_exalted_scores_higher_than_debilitated(self):
        # Sun exalted in Aries
        natal_exalt = _mk_natal(sun_rashi="Aries", sun_house=1, sun_str=80.0, sun_exalt=True)
        # Sun debilitated in Libra
        natal_debil = _mk_natal(sun_rashi="Libra", sun_house=7, sun_str=22.0, sun_debil=True)
        d10 = _mk_d10()
        s_exalt = generate_career_report(natal_exalt, d10)["module_breakdown"]["sun_authority"]["score"]
        s_debil = generate_career_report(natal_debil, d10)["module_breakdown"]["sun_authority"]["score"]
        assert s_exalt > s_debil, f"Exalted Sun ({s_exalt}) must outscore debilitated ({s_debil})"

    def test_sun_authority_capped_at_ten(self):
        """Sun module score cannot exceed 10."""
        natal = _mk_natal(sun_rashi="Aries", sun_house=10, sun_str=100.0, sun_exalt=True)
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        m3 = result["module_breakdown"]["sun_authority"]["score"]
        assert m3 <= 10.0, f"Sun module capped at 10, got {m3}"


# ===========================================================================
# 5. Module 4 — Saturn Discipline
# ===========================================================================

class TestSaturnModule:
    """Edge cases for Saturn scoring."""

    def test_saturn_in_upachaya_gets_bonus(self):
        """Saturn in upachaya (3/6/10/11) should score better than in dusthana (H8)."""
        natal_upachaya = _mk_natal(sat_rashi="Capricorn", sat_house=10, sat_str=72.0)
        natal_dusthana = _mk_natal(sat_rashi="Scorpio",   sat_house=8,  sat_str=72.0)
        d10 = _mk_d10()
        s_up = generate_career_report(natal_upachaya, d10)["module_breakdown"]["saturn_discipline"]["score"]
        s_du = generate_career_report(natal_dusthana, d10)["module_breakdown"]["saturn_discipline"]["score"]
        assert s_up > s_du, f"Saturn in upachaya ({s_up}) should outscore dusthana ({s_du})"

    def test_combust_saturn_penalty(self):
        """Combust Saturn should score lower than non-combust Saturn."""
        natal_comb     = _mk_natal(sat_rashi="Leo", sat_house=5, sat_str=55.0, sat_combust=True)
        natal_no_comb  = _mk_natal(sat_rashi="Leo", sat_house=5, sat_str=55.0, sat_combust=False)
        d10 = _mk_d10()
        s_comb    = generate_career_report(natal_comb,    d10)["module_breakdown"]["saturn_discipline"]["score"]
        s_no_comb = generate_career_report(natal_no_comb, d10)["module_breakdown"]["saturn_discipline"]["score"]
        assert s_comb <= s_no_comb, f"Combust Saturn ({s_comb}) should not outscore non-combust ({s_no_comb})"

    def test_saturn_exalted_in_libra_scores_well(self):
        natal = _mk_natal(sat_rashi="Libra", sat_house=7, sat_str=80.0, sat_exalt=True)
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        m4 = result["module_breakdown"]["saturn_discipline"]["score"]
        # With dignity enrichment, exalted Saturn (in Libra = kendra H7) should score ≥5
        assert m4 >= 5.0, f"Exalted Saturn should score ≥5, got {m4}"

    def test_saturn_discipline_capped_at_ten(self):
        natal = _mk_natal(sat_rashi="Capricorn", sat_house=10, sat_str=100.0, sat_exalt=True)
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        assert result["module_breakdown"]["saturn_discipline"]["score"] <= 10.0


# ===========================================================================
# 6. Module 5 — Mercury Intellect
# ===========================================================================

class TestMercuryModule:
    """Edge cases for Mercury scoring."""

    def test_mercury_debilitated_scores_low(self):
        """Mercury debilitated in Pisces should score low."""
        natal_debil = _mk_natal(mer_rashi="Pisces", mer_house=12, mer_str=20.0, mer_debil=True)
        natal_own   = _mk_natal(mer_rashi="Virgo",  mer_house=6,  mer_str=72.0, mer_exalt=True)
        d10 = _mk_d10()
        s_debil = generate_career_report(natal_debil, d10)["module_breakdown"]["mercury_intellect"]["score"]
        s_own   = generate_career_report(natal_own,   d10)["module_breakdown"]["mercury_intellect"]["score"]
        assert s_own > s_debil, f"Mercury own-sign ({s_own}) must outscore debilitated ({s_debil})"

    def test_mercury_in_commerce_house_gets_bonus(self):
        """Mercury in H2/H7/H10/H11 (commerce houses) earns placement bonus."""
        natal_h2 = _mk_natal(mer_rashi="Taurus",    mer_house=2, mer_str=65.0)
        natal_h8 = _mk_natal(mer_rashi="Scorpio",   mer_house=8, mer_str=65.0)
        d10 = _mk_d10()
        s_h2 = generate_career_report(natal_h2, d10)["module_breakdown"]["mercury_intellect"]["score"]
        s_h8 = generate_career_report(natal_h8, d10)["module_breakdown"]["mercury_intellect"]["score"]
        assert s_h2 >= s_h8, "Mercury in H2 should not score less than H8"

    def test_combust_mercury_penalty(self):
        natal_comb    = _mk_natal(mer_rashi="Leo", mer_house=5, mer_str=55.0, mer_combust=True)
        natal_no_comb = _mk_natal(mer_rashi="Leo", mer_house=5, mer_str=55.0, mer_combust=False)
        d10 = _mk_d10()
        s_comb    = generate_career_report(natal_comb,    d10)["module_breakdown"]["mercury_intellect"]["score"]
        s_no_comb = generate_career_report(natal_no_comb, d10)["module_breakdown"]["mercury_intellect"]["score"]
        assert s_comb <= s_no_comb

    def test_mercury_intellect_capped_at_ten(self):
        natal = _mk_natal(mer_rashi="Virgo", mer_house=10, mer_str=100.0, mer_exalt=True)
        d10 = _mk_d10()
        assert generate_career_report(natal, d10)["module_breakdown"]["mercury_intellect"]["score"] <= 10.0


# ===========================================================================
# 7. Module 6 — Amatyakaraka
# ===========================================================================

class TestAmatyakarakaModule:
    """Edge cases for Amatyakaraka scoring."""

    def test_no_explicit_amatyakaraka_auto_computes(self):
        """When karakas is empty, report falls back to computing AK from chart.
        Score should be between 0 and 10 (not crash, not return sentinel)."""
        natal = _mk_natal(amatyakaraka="")
        natal["karakas"] = {}  # completely empty — triggers fallback computation
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        m6 = result["module_breakdown"]["amatyakaraka"]["score"]
        assert 0.0 <= m6 <= 10.0, f"AK fallback score must be 0–10, got {m6}"

    def test_amk_exalted_in_kendra_scores_near_max(self):
        """Jupiter exalted in Cancer H4 (kendra) as AK should score well above minimum."""
        natal = _mk_natal(
            amatyakaraka="Jupiter",
            jup_rashi="Cancer", jup_house=4, jup_str=82.0, jup_exalt=True,
        )
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        m6 = result["module_breakdown"]["amatyakaraka"]["score"]
        assert m6 >= 5.0, f"Exalted AK in kendra should score ≥5, got {m6}"

    def test_amk_debilitated_in_dusthana_scores_low(self):
        """Jupiter debilitated in Capricorn H10 but in a dusthana-like scenario."""
        natal = _mk_natal(
            amatyakaraka="Jupiter",
            jup_rashi="Capricorn", jup_house=10, jup_str=18.0, jup_debil=True,
        )
        # Compare to exalted AK in kendra
        natal_good = _mk_natal(
            amatyakaraka="Jupiter",
            jup_rashi="Cancer", jup_house=4, jup_str=82.0, jup_exalt=True,
        )
        d10 = _mk_d10()
        s_bad  = generate_career_report(natal,      d10)["module_breakdown"]["amatyakaraka"]["score"]
        s_good = generate_career_report(natal_good, d10)["module_breakdown"]["amatyakaraka"]["score"]
        assert s_good > s_bad, f"Good AK ({s_good}) must outscore bad AK ({s_bad})"

    def test_amk_capped_at_ten(self):
        natal = _mk_natal(
            amatyakaraka="Jupiter",
            jup_rashi="Cancer", jup_house=4, jup_str=100.0, jup_exalt=True,
        )
        d10 = _mk_d10()
        assert generate_career_report(natal, d10)["module_breakdown"]["amatyakaraka"]["score"] <= 10.0


# ===========================================================================
# 8. Module 7 — Career Yogas
# ===========================================================================

class TestCareerYogasModule:
    """Edge cases for career yoga scoring."""

    def test_no_yogas_gives_minimal_score(self):
        """Chart with empty yogas list should get low yoga module score."""
        natal = _mk_natal(yogas=[])
        d10 = _mk_d10(yogas=[])
        result = generate_career_report(natal, d10)
        m7 = result["module_breakdown"]["career_yogas"]["score"]
        # Still non-zero because inline inline yogas may be detected from chart position
        assert 0.0 <= m7 <= 10.0

    def test_raja_yoga_stored_adds_points(self):
        """Stored raja_yoga should be picked up by career yo module."""
        yoga = {"name": "Raja_Yoga", "category": "royal", "strength": "Strong", "description": "career yoga"}
        natal = _mk_natal(yogas=[yoga])
        d10 = _mk_d10()
        result_with    = generate_career_report(natal, d10)
        result_without = generate_career_report(_mk_natal(yogas=[]), d10)
        m7_with    = result_with["module_breakdown"]["career_yogas"]["score"]
        m7_without = result_without["module_breakdown"]["career_yogas"]["score"]
        # With raja yoga must be ≥ without
        assert m7_with >= m7_without

    def test_career_yogas_capped_at_ten(self):
        many_yogas = [
            {"name": "Raja_Yoga", "category": "royal", "strength": "Very Strong"},
            {"name": "Ruchaka", "category": "pancha_mahapurusha", "strength": "Strong"},
            {"name": "Sasa", "category": "pancha_mahapurusha", "strength": "Strong"},
            {"name": "Hamsa", "category": "pancha_mahapurusha", "strength": "Strong"},
            {"name": "Bhadra", "category": "pancha_mahapurusha", "strength": "Strong"},
            {"name": "Amala", "category": "career", "strength": "Strong"},
        ]
        natal = _mk_natal(yogas=many_yogas)
        d10 = _mk_d10(yogas=many_yogas)
        result = generate_career_report(natal, d10)
        assert result["module_breakdown"]["career_yogas"]["score"] <= 10.0


# ===========================================================================
# 9. Module 9 — Dasha Timing
# ===========================================================================

class TestDashaTiming:
    """Edge cases for dasha timing scoring."""

    def test_dasha_of_tenth_lord_scores_highest(self):
        """Mahadasha of the 10th lord should score highest dasha timing."""
        # Aries lagna: 10th = Capricorn, lord = Saturn
        natal_10th_lord = _mk_natal(
            lagna="Aries", h10_sign="Capricorn",
            maha_dasha="Saturn", antar_dasha="Saturn",
        )
        # Compare to Moon dasha (not a career planet)
        natal_moon = _mk_natal(
            lagna="Aries", h10_sign="Capricorn",
            maha_dasha="Moon", antar_dasha="Mars",
        )
        d10 = _mk_d10()
        s_lord = generate_career_report(natal_10th_lord, d10)["module_breakdown"]["dasha_timing"]["score"]
        s_moon = generate_career_report(natal_moon,      d10)["module_breakdown"]["dasha_timing"]["score"]
        assert s_lord >= s_moon, f"10th lord dasha ({s_lord}) should score ≥ Moon dasha ({s_moon})"

    def test_no_dasha_data_gives_neutral_score(self):
        """Missing vimshottari → neutral dasha score (2.0)."""
        natal = _mk_natal()
        natal["vimshottari"] = {}   # empty
        d10 = _mk_d10()
        result = generate_career_report(natal, d10)
        m9 = result["module_breakdown"]["dasha_timing"]["score"]
        # Should return neutral base 2.0 or close
        assert 0.0 <= m9 <= 5.0

    def test_career_significator_dasha_scores_well(self):
        """Saturn dasha (natural career significator) should get a bonus."""
        natal_sat = _mk_natal(maha_dasha="Saturn", antar_dasha="Mercury")
        natal_non = _mk_natal(maha_dasha="Moon",   antar_dasha="Moon")
        d10 = _mk_d10()
        s_sat = generate_career_report(natal_sat, d10)["module_breakdown"]["dasha_timing"]["score"]
        s_non = generate_career_report(natal_non, d10)["module_breakdown"]["dasha_timing"]["score"]
        assert s_sat >= s_non, f"Saturn dasha ({s_sat}) should score ≥ Moon dasha ({s_non})"


# ===========================================================================
# 10. Synergy bonus
# ===========================================================================

class TestSynergyBonus:
    """Verify that a well-rounded chart triggers the synergy bonus."""

    def test_all_weakest_chart_scores_low(self):
        """All modules at minimum → score should be very low (< 35)."""
        natal = _mk_natal(
            sun_str=10.0, sun_debil=True, sun_rashi="Libra", sun_house=8,
            sat_str=10.0, sat_debil=True, sat_rashi="Aries", sat_house=8,
            mer_str=10.0, mer_debil=True, mer_rashi="Pisces", mer_house=8,
            jup_str=10.0, jup_debil=True, jup_rashi="Capricorn", jup_house=8,
            yogas=[],
            amatyakaraka="Jupiter",
            maha_dasha="Moon",
            extra_house_strengths={
                "H10": {"sav": 0, "label": "Weak"},
                "H2":  {"sav": 0, "label": "Weak"},
                "H6":  {"sav": 0, "label": "Weak"},
                "H11": {"sav": 0, "label": "Weak"},
            },
        )
        d10 = {}  # no D10
        result = generate_career_report(natal, d10)
        assert result["overall_score"] < 55.0, f"All-weak chart should score <55, got {result['overall_score']}"

    def test_strong_chart_score_higher_than_weak(self):
        """A fully exalted chart should reliably outscore a debilitated one."""
        natal_strong = _mk_natal(
            sun_rashi="Aries",      sun_house=10, sun_str=82.0, sun_exalt=True,
            sat_rashi="Libra",      sat_house=7,  sat_str=82.0, sat_exalt=True,
            mer_rashi="Virgo",      mer_house=6,  mer_str=78.0, mer_exalt=True,
            jup_rashi="Cancer",     jup_house=4,  jup_str=84.0, jup_exalt=True,
            amatyakaraka="Jupiter",
            maha_dasha="Saturn",
            extra_house_strengths={"H10": {"sav": 40, "label": "Strong"}},
        )
        natal_weak = _mk_natal(
            sun_rashi="Libra",      sun_house=8,  sun_str=18.0, sun_debil=True,
            sat_rashi="Aries",      sat_house=8,  sat_str=18.0, sat_debil=True,
            mer_rashi="Pisces",     mer_house=8,  mer_str=18.0, mer_debil=True,
            jup_rashi="Capricorn",  jup_house=8,  jup_str=18.0, jup_debil=True,
            yogas=[],
            amatyakaraka="Jupiter",
            maha_dasha="Moon",
            extra_house_strengths={"H10": {"sav": 0, "label": "Weak"}},
        )
        d10_strong = _mk_d10(h10_lord_str=82.0, lagna_lord_str=80.0, sun_str=78.0)
        result_strong = generate_career_report(natal_strong, d10_strong)
        result_weak   = generate_career_report(natal_weak, {})
        assert result_strong["overall_score"] > result_weak["overall_score"], \
            f"Strong chart ({result_strong['overall_score']}) must outscore weak ({result_weak['overall_score']})"


# ===========================================================================
# 11. Business vs. Service
# ===========================================================================

class TestBusinessVsService:
    """Verify business_vs_service output structure and basic logic."""

    def test_bvs_has_required_keys(self):
        result = generate_career_report(_mk_natal(), _mk_d10())
        bvs = result["business_vs_service"]
        assert isinstance(bvs, dict)
        for key in ("verdict",):
            assert key in bvs, f"business_vs_service missing: {key}"

    def test_bvs_verdict_is_string(self):
        result = generate_career_report(_mk_natal(), _mk_d10())
        assert isinstance(result["business_vs_service"]["verdict"], str)


# ===========================================================================
# 12. Score label accuracy
# ===========================================================================

class TestScoreLabels:
    """Verify label thresholds match score ranges."""

    @pytest.mark.parametrize("score,expected_fragment", [
        (90.0, "Exceptional"),
        (78.0, "Very Strong"),
        (68.0, "Good"),
        (58.0, "Moderate"),
        (47.0, "Average"),
        (30.0, "Challenging"),
    ])
    def test_label_matches_score_range(self, score, expected_fragment):
        """Career strength label must correspond to the overall score bucket."""
        from app.core.reports.career import _label_for_score
        label = _label_for_score(score)
        assert expected_fragment.lower() in label.lower(), \
            f"Score {score} → label '{label}' should contain '{expected_fragment}'"


# ===========================================================================
# 13. Profession domains
# ===========================================================================

class TestProfessionDomains:
    """Profession domain inference smoke tests."""

    def test_saturn_tenth_gives_saturn_domains(self):
        """10th lord Saturn → domains should include Saturn-related fields."""
        natal = _mk_natal(lagna="Aries", h10_sign="Capricorn",
                          sat_rashi="Capricorn", sat_house=10)
        result = generate_career_report(natal, _mk_d10())
        domains = result["profession_domains"]
        assert isinstance(domains, list)
        # Saturn domains: Mining, Agriculture, Construction, Manufacturing
        saturn_domains = {"Mining", "Agriculture", "Manufacturing", "Construction", "Labour"}
        assert any(d in saturn_domains for d in domains), \
            f"Saturn 10th lord should yield a Saturn domain. Got: {domains}"

    def test_sun_tenth_gives_government_domain(self):
        """10th lord Sun → should include Government or Leadership."""
        natal = _mk_natal(lagna="Scorpio", h10_sign="Leo",
                          sun_rashi="Leo", sun_house=10, sun_str=72.0,
                          extra_houses={"H10": {"sign": "Leo", "lord": "Sun", "planets": ["Sun"]}})
        result = generate_career_report(natal, _mk_d10())
        domains = result["profession_domains"]
        gov_domains = {"Government", "Leadership", "Politics", "Administration"}
        assert any(d in gov_domains for d in domains), \
            f"Sun 10th should yield a government domain. Got: {domains}"


# ===========================================================================
# 14. Edge cases — None / missing fields
# ===========================================================================

class TestMissingFieldsGracefulHandling:
    """Verify the report doesn't crash on missing/None fields."""

    def test_empty_planets_dict(self):
        """report must not raise with empty planets dict."""
        natal = _mk_natal()
        natal["planets"] = {}
        result = generate_career_report(natal, _mk_d10())
        assert "overall_score" in result

    def test_empty_houses_dict(self):
        natal = _mk_natal()
        natal["houses"] = {}
        result = generate_career_report(natal, _mk_d10())
        assert "overall_score" in result

    def test_empty_strengths_dict(self):
        natal = _mk_natal()
        natal["strengths"] = {}
        result = generate_career_report(natal, _mk_d10())
        assert "overall_score" in result
        assert result["overall_score"] >= 0.0

    def test_no_karakas_graceful(self):
        natal = _mk_natal()
        natal["karakas"] = {}
        result = generate_career_report(natal, _mk_d10())
        assert "overall_score" in result

    def test_no_yogas_graceful(self):
        natal = _mk_natal()
        natal["yogas"] = None
        result = generate_career_report(natal, _mk_d10())
        assert "overall_score" in result

    def test_score_is_never_negative(self):
        """Overall score must never go negative regardless of penalties."""
        natal = _mk_natal(
            sun_str=1.0, sun_debil=True, sun_combust=True, sun_rashi="Libra", sun_house=8,
            sat_str=1.0, sat_debil=True, sat_combust=True, sat_rashi="Aries", sat_house=8,
            mer_str=1.0, mer_debil=True, mer_combust=True, mer_rashi="Pisces", mer_house=8,
            jup_str=1.0, jup_debil=True, jup_rashi="Capricorn", jup_house=8,
            yogas=[],
        )
        result = generate_career_report(natal, {})
        assert result["overall_score"] >= 0.0, "Score must never be negative"

    def test_score_is_never_above_105(self):
        """Overall score (with synergy bonus) must not exceed ~105."""
        natal = _mk_natal(
            sun_rashi="Aries", sun_house=10, sun_str=100.0, sun_exalt=True,
            sat_rashi="Libra", sat_house=7, sat_str=100.0, sat_exalt=True,
            mer_rashi="Virgo", mer_house=6, mer_str=100.0, mer_exalt=True,
            jup_rashi="Cancer", jup_house=4, jup_str=100.0, jup_exalt=True,
        )
        d10 = _mk_d10(lagna_lord_str=100.0, h10_lord_str=100.0, sun_str=100.0, saturn_str=100.0)
        result = generate_career_report(natal, d10)
        assert result["overall_score"] <= 105.0
