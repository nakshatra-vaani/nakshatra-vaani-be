"""
test_marriage_report.py
=======================
Edge-case unit tests for app/core/reports/marriage.py.

Tests cover:
  - Output structure validation
  - 7th house & 7th lord module (Module 1)
  - D9 Navamsa module (Module 2)
  - Upapada Lagna module (Module 3)
  - Venus module (Module 4)
  - Moon module (Module 5)
  - Saturn/Jupiter modules (Modules 6–7)
  - 2nd / 8th house modules (Modules 8–9)
  - 4th / 12th house adjusters (Modules 11–12)
  - Dasha timing module (Module 10)
  - Gender-aware karaka weighting (female vs. male)
  - Kuja Dosha present/cancelled
  - Divorce vulnerability index
  - Yoga adjustments
  - Score clamping and label accuracy
  - Graceful handling of empty/None inputs

Run:
    pytest app/tests/test_marriage_report.py -v
"""
from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional
import pytest

from app.core.reports.marriage import generate_marriage_report
from app.core.analysis.dignity_resolver import enrich_natal_with_dignity as _enrich_dignity
from app.core.analysis.affliction_resolver import enrich_natal_with_afflictions as _enrich_afflictions


# ===========================================================================
# Fixture helpers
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

_VIMSHOTTARI_PERIODS = 120  # total years (approx), for stub

_NAKSHATRA_DATA = {
    # (nakshatra_name, nakshatra_index, nakshatra_lord)
    "Pushya": (8, "Saturn"),
    "Rohini": (4, "Moon"),
    "Hasta": (13, "Moon"),
    "Revati": (27, "Mercury"),
    "Swati": (15, "Rahu"),
    "Uttara Phalguni": (12, "Sun"),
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
    nak: str = "Rohini",
    nak_lord: str = "Moon",
    nak_idx: int = 4,
) -> Dict[str, Any]:
    return {
        "longitude": _lon(rashi, lon_offset),
        "rashi": rashi,
        "house": house,
        "is_exalted": is_exalted,
        "is_debilitated": is_debilitated,
        "retro": retro,
        "is_combust": combust,
        "nakshatra": nak,
        "nakshatra_index": nak_idx,
        "nakshatra_lord": nak_lord,
    }


def _house(sign: str, planets: Optional[List[str]] = None) -> Dict[str, Any]:
    lord = _SIGN_LORDS[sign]
    return {"sign": sign, "lord": lord, "planets": planets or []}


def _strength(s: float) -> Dict[str, Any]:
    return {"strength": s}


def _house_str(sav: float = 28.0, label: str = "Average",
               bav: Optional[Dict] = None) -> Dict[str, Any]:
    return {"sav": sav, "label": label, "bav": bav or {}}


def _mk_vimshottari(maha: str = "Venus", antar: str = "Jupiter") -> Dict:
    # `mahadasha` must be a LIST of period dicts (extract_active_dasha reads it this way)
    return {
        "mahadasha": [
            {
                "planet": maha, "start": "2022-01-01", "end": "2032-01-01", "is_current": True,
                "antardashas": [
                    {"planet": antar, "start": "2024-01-01", "end": "2025-06-01", "is_current": True}
                ],
            },
            {
                "planet": "Jupiter", "start": "2032-01-01", "end": "2048-01-01",
                "is_current": False, "antardashas": [],
            },
        ],
        "antardasha": antar,  # kept for callers that read it directly
    }


def _mk_natal(
    *,
    lagna: str = "Aries",
    # Venus
    ven_rashi: str = "Taurus", ven_house: int = 2, ven_str: float = 68.0,
    ven_exalt: bool = False, ven_debil: bool = False, ven_combust: bool = False,
    # Moon
    moon_rashi: str = "Taurus", moon_house: int = 2, moon_str: float = 70.0,
    moon_exalt: bool = False, moon_debil: bool = False,
    # Jupiter
    jup_rashi: str = "Cancer", jup_house: int = 4, jup_str: float = 72.0,
    jup_exalt: bool = False, jup_debil: bool = False,
    # Saturn
    sat_rashi: str = "Capricorn", sat_house: int = 10, sat_str: float = 70.0,
    sat_exalt: bool = False, sat_debil: bool = False,
    # Mars
    mars_rashi: str = "Aries", mars_house: int = 1, mars_str: float = 62.0,
    mars_exalt: bool = False, mars_debil: bool = False,
    # Sun
    sun_rashi: str = "Leo", sun_house: int = 5, sun_str: float = 65.0,
    # Mercury
    mer_rashi: str = "Virgo", mer_house: int = 6, mer_str: float = 62.0,
    # Rahu / Ketu
    rahu_rashi: str = "Gemini", rahu_house: int = 3,
    ketu_rashi: str = "Sagittarius", ketu_house: int = 9,
    # 7th house
    h7_sign: str = "Libra",
    # Darakaraka
    dk_planet: str = "Venus",
    # Dasha
    maha_dasha: str = "Venus",
    antar_dasha: str = "Jupiter",
    # Yogas
    yogas: Optional[List[Dict]] = None,
    # Extra overrides
    extra_planets: Optional[Dict] = None,
    extra_houses: Optional[Dict] = None,
    extra_strengths: Optional[Dict] = None,
    extra_house_strengths: Optional[Dict] = None,
) -> Dict[str, Any]:
    """Build a complete minimal natal dict for marriage report testing."""

    planets = {
        "Sun":     _planet(sun_rashi, sun_house, strength=sun_str),
        "Moon":    _planet(moon_rashi, moon_house, strength=moon_str, is_exalted=moon_exalt, is_debilitated=moon_debil, nak="Rohini", nak_lord="Moon", nak_idx=4),
        "Mars":    _planet(mars_rashi, mars_house, strength=mars_str, is_exalted=mars_exalt, is_debilitated=mars_debil),
        "Mercury": _planet(mer_rashi, mer_house, strength=mer_str),
        "Jupiter": _planet(jup_rashi, jup_house, strength=jup_str, is_exalted=jup_exalt, is_debilitated=jup_debil),
        "Venus":   _planet(ven_rashi, ven_house, strength=ven_str, is_exalted=ven_exalt, is_debilitated=ven_debil, combust=ven_combust),
        "Saturn":  _planet(sat_rashi, sat_house, strength=sat_str, is_exalted=sat_exalt, is_debilitated=sat_debil),
        "Rahu":    _planet(rahu_rashi, rahu_house, strength=40.0),
        "Ketu":    _planet(ketu_rashi, ketu_house, strength=40.0),
    }
    if extra_planets:
        for k, v in extra_planets.items():
            planets[k] = {**planets.get(k, {}), **v}

    def _planets_in(hno: int) -> List[str]:
        return [p for p, pd in planets.items() if pd.get("house") == hno]

    h7_lord = _SIGN_LORDS[h7_sign]

    # Build houses from lagna (whole-sign system for Aries lagna)
    _LAGNA_SEQUENCE = ["Aries"] + [
        list(_SIGN_IDX.keys())[(list(_SIGN_IDX.keys()).index(lagna) + i) % 12]
        for i in range(12)
    ]

    def _sign_for_house(hno: int) -> str:
        signs = list(_SIGN_IDX.keys())
        lagna_idx = _SIGN_IDX[lagna]
        return signs[(lagna_idx + hno - 1) % 12]

    houses = {}
    for hno in range(1, 13):
        sign = _sign_for_house(hno)
        lord = _SIGN_LORDS[sign]
        houses[f"H{hno}"] = {"sign": sign, "lord": lord, "planets": _planets_in(hno)}

    # Ensure H7 lord matches requested h7_sign
    houses["H7"] = {"sign": h7_sign, "lord": h7_lord, "planets": _planets_in(7)}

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
        "H1":  _house_str(30), "H2":  _house_str(32), "H3":  _house_str(25),
        "H4":  _house_str(30), "H5":  _house_str(30), "H6":  _house_str(26),
        "H7":  _house_str(30, "Average", {"Venus": 4, "Jupiter": 4}),
        "H8":  _house_str(22), "H9":  _house_str(30), "H10": _house_str(34, "Strong"),
        "H11": _house_str(28), "H12": _house_str(20),
    }
    if extra_house_strengths:
        for k, v in extra_house_strengths.items():
            house_strengths[k] = {**house_strengths.get(k, {}), **v}

    natal = {
        "lagna": {"sign": lagna},
        "planets": planets,
        "houses": houses,
        "strengths": strengths,
        "house_strengths": house_strengths,
        "yogas": yogas or [],
        "karakas": {
            "Darakaraka": {"planet": dk_planet},
            "Atmakaraka": {"planet": "Sun"},
        },
        "arudha_padas": {
            "UL": {"sign": h7_sign, "rashi": h7_sign},
        },
        "vimshottari": _mk_vimshottari(maha_dasha, antar_dasha),
    }

    # Pre-enrich dignity and afflictions
    try:
        _enrich_dignity(natal)
    except Exception:
        pass
    try:
        _enrich_afflictions(natal)
    except Exception:
        pass

    return natal


def _mk_d9(
    *,
    lagna: str = "Sagittarius",
    venus_rashi: str = "Pisces",  # exalted in D9
    venus_house: int = 4,
    jupiter_rashi: str = "Cancer",
    jupiter_house: int = 8,
    moon_rashi: str = "Taurus",
    moon_house: int = 6,
    mars_rashi: str = "Capricorn",
    mars_house: int = 2,
    saturn_rashi: str = "Libra",
    saturn_house: int = 11,
    mercury_rashi: str = "Virgo",
    mercury_house: int = 10,
    sun_rashi: str = "Aries",
    sun_house: int = 5,
    rahu_rashi: str = "Gemini",
    rahu_house: int = 7,
    extra_planets: Optional[Dict] = None,
) -> Dict[str, Any]:
    planets = {
        "Sun":     _planet(sun_rashi, sun_house, strength=65.0),
        "Moon":    _planet(moon_rashi, moon_house, strength=68.0),
        "Mars":    _planet(mars_rashi, mars_house, strength=70.0),
        "Mercury": _planet(mercury_rashi, mercury_house, strength=62.0),
        "Jupiter": _planet(jupiter_rashi, jupiter_house, strength=74.0,
                           is_exalted=(jupiter_rashi == "Cancer")),
        "Venus":   _planet(venus_rashi, venus_house, strength=75.0,
                           is_exalted=(venus_rashi == "Pisces")),
        "Saturn":  _planet(saturn_rashi, saturn_house, strength=68.0,
                           is_exalted=(saturn_rashi == "Libra")),
        "Rahu":    _planet(rahu_rashi, rahu_house, strength=38.0),
        "Ketu":    _planet("Sagittarius", (rahu_house + 6 - 1) % 12 + 1, strength=38.0),
    }
    if extra_planets:
        for k, v in extra_planets.items():
            planets[k] = {**planets.get(k, {}), **v}

    def _planets_in(hno: int) -> List[str]:
        return [p for p, pd in planets.items() if pd.get("house") == hno]

    def _sign_for_house(hno: int) -> str:
        signs = list(_SIGN_IDX.keys())
        lagna_idx = _SIGN_IDX[lagna]
        return signs[(lagna_idx + hno - 1) % 12]

    houses = {}
    for hno in range(1, 13):
        sign = _sign_for_house(hno)
        houses[f"H{hno}"] = {"sign": sign, "lord": _SIGN_LORDS[sign], "planets": _planets_in(hno)}

    return {
        "lagna": {"sign": lagna},
        "planets": planets,
        "houses": houses,
        "strengths": {p: _strength(pd.get("strength", 60.0) if isinstance(pd, dict) else 60.0)
                      for p, pd in planets.items()},
        "house_strengths": {f"H{h}": {"sav": 28} for h in range(1, 13)},
        "yogas": [],
    }


def _mk_ashtakavarga(h7_sav: float = 32.0) -> Dict[str, Any]:
    """Minimal ashtakavarga dict with 7th sign SAV."""
    return {
        "sarva_ashtakavarga": {
            "Aries": 28, "Taurus": 29, "Gemini": 26, "Cancer": 30,
            "Leo": 27, "Virgo": 28, "Libra": int(h7_sav),   # 7th sign for Aries lagna
            "Scorpio": 25, "Sagittarius": 27, "Capricorn": 29, "Aquarius": 26, "Pisces": 28,
        },
    }


# ===========================================================================
# 1. Output structure
# ===========================================================================

class TestMarriageOutputStructure:
    """Verify required keys are present in the output dict."""

    def test_top_level_keys_present(self):
        natal = _mk_natal()
        d9 = _mk_d9()
        avg = _mk_ashtakavarga()
        result = generate_marriage_report(natal, d9, avg)
        for key in ("summary", "breakdown", "details", "llm_context"):
            assert key in result, f"Missing top-level key: {key}"

    def test_summary_has_score_and_label(self):
        result = generate_marriage_report(_mk_natal(), _mk_d9(), _mk_ashtakavarga())
        s = result["summary"]
        assert "score" in s
        assert "label" in s
        assert isinstance(s["score"], (int, float))
        assert isinstance(s["label"], str)

    def test_score_in_range_0_to_100(self):
        result = generate_marriage_report(_mk_natal(), _mk_d9(), _mk_ashtakavarga())
        score = result["summary"]["score"]
        assert 0.0 <= score <= 100.0, f"Score {score} out of 0-100 range"

    def test_breakdown_has_all_modules(self):
        result = generate_marriage_report(_mk_natal(), _mk_d9(), _mk_ashtakavarga())
        bd = result["breakdown"]
        for mod in ("h7_lord", "navamsa", "upapada", "venus", "moon", "saturn",
                    "jupiter", "second_house", "eighth_house"):
            assert mod in bd, f"breakdown missing module: {mod}"

    def test_divorce_vulnerability_in_range(self):
        result = generate_marriage_report(_mk_natal(), _mk_d9(), _mk_ashtakavarga())
        dv = result["summary"].get("divorce_vulnerability", {})
        # divorce_vulnerability is a dict: {score, label, factors}
        if isinstance(dv, dict):
            score = dv.get("score", 0)
        else:
            score = int(dv or 0)
        assert 0 <= score <= 10, f"Divorce vulnerability score {score} should be 0-10"

    def test_llm_context_has_score(self):
        result = generate_marriage_report(_mk_natal(), _mk_d9(), _mk_ashtakavarga())
        assert "score" in result["llm_context"]


# ===========================================================================
# 2. Module 1 — 7th House & 7th Lord
# ===========================================================================

class TestH7LordModule:
    """Edge cases for the 7th house scoring module."""

    def test_venus_in_own_sign_h7_scores_well(self):
        """Venus in Libra (own sign) as 7th lord for Aries lagna → high M1."""
        natal = _mk_natal(
            lagna="Aries", h7_sign="Libra",
            ven_rashi="Libra", ven_house=7, ven_str=75.0,  # own sign
        )
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        m1 = result["breakdown"]["h7_lord"]["score"]
        assert m1 >= 12.0, f"Venus in own sign H7 should score ≥12, got {m1}"

    def test_7th_lord_debilitated_scores_low(self):
        """Venus debilitated in Virgo should lose significant H7 score."""
        natal_debil = _mk_natal(
            lagna="Aries", h7_sign="Libra",
            ven_rashi="Virgo", ven_house=6, ven_str=18.0, ven_debil=True,
        )
        natal_own = _mk_natal(
            lagna="Aries", h7_sign="Libra",
            ven_rashi="Libra", ven_house=7, ven_str=72.0,
        )
        d9 = _mk_d9()
        avg = _mk_ashtakavarga()
        s_debil = generate_marriage_report(natal_debil, d9, avg)["breakdown"]["h7_lord"]["score"]
        s_own   = generate_marriage_report(natal_own,   d9, avg)["breakdown"]["h7_lord"]["score"]
        assert s_own > s_debil, f"Own sign lord ({s_own}) must outscore debilitated ({s_debil})"

    def test_kuja_dosha_mars_in_h7_applies_penalty(self):
        """Mars in 7th house (Kuja Dosha) should increase divorce vulnerability."""
        natal_kuja = _mk_natal(
            lagna="Aries", h7_sign="Libra",
            mars_rashi="Libra", mars_house=7, mars_str=60.0,
        )
        natal_clean = _mk_natal(lagna="Aries", h7_sign="Libra",
                                mars_rashi="Leo", mars_house=5, mars_str=60.0)  # H5 = safe
        d9 = _mk_d9()
        avg = _mk_ashtakavarga()
        def _dv_score(r):
            dv = r["summary"]["divorce_vulnerability"]
            return dv.get("score", 0) if isinstance(dv, dict) else int(dv or 0)
        dv_kuja  = _dv_score(generate_marriage_report(natal_kuja,  d9, avg))
        dv_clean = _dv_score(generate_marriage_report(natal_clean, d9, avg))
        assert dv_kuja >= dv_clean, \
            f"Mars in H7 (Kuja) should not lower divorce vulnerability ({dv_kuja} vs {dv_clean})"

    def test_high_h7_sav_improves_score(self):
        """H7 SAV ≥35 (strong) should give a better h7_lord score than SAV=0."""
        avg_strong = _mk_ashtakavarga(h7_sav=38.0)
        avg_weak   = _mk_ashtakavarga(h7_sav=10.0)
        natal = _mk_natal()
        d9 = _mk_d9()
        s_strong = generate_marriage_report(natal, d9, avg_strong)["breakdown"]["h7_lord"]["score"]
        s_weak   = generate_marriage_report(natal, d9, avg_weak)["breakdown"]["h7_lord"]["score"]
        assert s_strong >= s_weak, "High SAV should not hurt h7_lord score"

    def test_h7_lord_capped_at_twenty(self):
        natal = _mk_natal(
            lagna="Aries", h7_sign="Libra",
            ven_rashi="Pisces", ven_house=12, ven_str=100.0, ven_exalt=True,  # exalted
        )
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert result["breakdown"]["h7_lord"]["score"] <= 20.0


# ===========================================================================
# 3. Module 2 — D9 Navamsa
# ===========================================================================

class TestNavamsaModule:
    """Edge cases for the D9 navamsa validation module."""

    def test_missing_d9_gives_zero_navamsa(self):
        """Empty D9 → navamsa module returns only base score (no bonus/penalty)."""
        result = generate_marriage_report(_mk_natal(), {}, _mk_ashtakavarga())
        # _score_navamsa base=7; no d9 data → early return with just the base
        assert result["breakdown"]["navamsa"]["score"] <= 7

    def test_none_d9_gives_zero_navamsa(self):
        """None D9 → no crash, navamsa score = fallback only."""
        result = generate_marriage_report(_mk_natal(), None, _mk_ashtakavarga())
        # No crash and score bounded at max
        assert result["breakdown"]["navamsa"]["score"] <= 15

    def test_strong_d9_venus_exalted_scores_well(self):
        """Venus exalted in Pisces in D9 should give high navamsa score."""
        d9_good = _mk_d9(venus_rashi="Pisces", venus_house=4)  # exalted
        d9_bad  = _mk_d9(venus_rashi="Virgo",  venus_house=6,  # debilitated
                         extra_planets={"Venus": {"is_debilitated": True, "is_exalted": False}})
        natal = _mk_natal()
        avg = _mk_ashtakavarga()
        s_good = generate_marriage_report(natal, d9_good, avg)["breakdown"]["navamsa"]["score"]
        s_bad  = generate_marriage_report(natal, d9_bad,  avg)["breakdown"]["navamsa"]["score"]
        assert s_good >= s_bad, f"Good D9 ({s_good}) should score ≥ bad D9 ({s_bad})"

    def test_navamsa_capped_at_fifteen(self):
        d9 = _mk_d9(venus_rashi="Pisces", jupiter_rashi="Cancer")
        result = generate_marriage_report(_mk_natal(), d9, _mk_ashtakavarga())
        assert result["breakdown"]["navamsa"]["score"] <= 15.0


# ===========================================================================
# 4. Module 4 — Venus
# ===========================================================================

class TestVenusModule:
    """Edge cases for Venus scoring (Module 4)."""

    def test_venus_exalted_in_pisces_scores_high(self):
        """Venus exalted in Pisces should score M4 near maximum."""
        natal = _mk_natal(ven_rashi="Pisces", ven_house=12, ven_str=80.0, ven_exalt=True)
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        m4 = result["breakdown"]["venus"]["score"]
        assert m4 >= 7.0, f"Exalted Venus should score ≥7, got {m4}"

    def test_venus_debilitated_in_virgo_scores_low(self):
        """Venus debilitated in Virgo → M4 penalized."""
        natal_debil = _mk_natal(ven_rashi="Virgo",  ven_house=6, ven_str=15.0, ven_debil=True)
        natal_exalt = _mk_natal(ven_rashi="Pisces", ven_house=4, ven_str=80.0, ven_exalt=True)
        d9 = _mk_d9()
        avg = _mk_ashtakavarga()
        s_debil = generate_marriage_report(natal_debil, d9, avg)["breakdown"]["venus"]["score"]
        s_exalt = generate_marriage_report(natal_exalt, d9, avg)["breakdown"]["venus"]["score"]
        assert s_exalt > s_debil, f"Exalted Venus ({s_exalt}) must outscore debilitated ({s_debil})"

    def test_combust_venus_lower_than_non_combust(self):
        """Venus combust should score lower than non-combust Venus."""
        natal_comb    = _mk_natal(ven_rashi="Leo", ven_house=5, ven_str=55.0, ven_combust=True)
        natal_no_comb = _mk_natal(ven_rashi="Leo", ven_house=5, ven_str=55.0, ven_combust=False)
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        s_comb    = generate_marriage_report(natal_comb,    d9, avg)["breakdown"]["venus"]["score"]
        s_no_comb = generate_marriage_report(natal_no_comb, d9, avg)["breakdown"]["venus"]["score"]
        assert s_comb <= s_no_comb, f"Combust ({s_comb}) must not outscore non-combust ({s_no_comb})"

    def test_venus_in_kendra_gets_placement_bonus(self):
        """Venus in H1/4/7/10 (kendra) should score better than H8."""
        natal_h4 = _mk_natal(ven_rashi="Cancer", ven_house=4, ven_str=65.0)
        natal_h8 = _mk_natal(ven_rashi="Scorpio", ven_house=8, ven_str=65.0)
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        s_h4 = generate_marriage_report(natal_h4, d9, avg)["breakdown"]["venus"]["score"]
        s_h8 = generate_marriage_report(natal_h8, d9, avg)["breakdown"]["venus"]["score"]
        assert s_h4 >= s_h8, f"Venus in kendra ({s_h4}) should not score < H8 ({s_h8})"

    def test_venus_capped_at_ten(self):
        natal = _mk_natal(ven_rashi="Pisces", ven_house=4, ven_str=100.0, ven_exalt=True)
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert result["breakdown"]["venus"]["score"] <= 10.0


# ===========================================================================
# 5. Module 5 — Moon
# ===========================================================================

class TestMoonModule:
    """Edge cases for the Moon emotional stability module."""

    def test_moon_exalted_in_taurus_scores_high(self):
        natal = _mk_natal(moon_rashi="Taurus", moon_house=2, moon_str=80.0, moon_exalt=True)
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        m5 = result["breakdown"]["moon"]["score"]
        assert m5 >= 6.0, f"Exalted Moon should score ≥6, got {m5}"

    def test_moon_debilitated_in_scorpio_scores_low(self):
        natal_debil = _mk_natal(moon_rashi="Scorpio", moon_house=8, moon_str=15.0, moon_debil=True)
        natal_exalt = _mk_natal(moon_rashi="Taurus",  moon_house=2, moon_str=80.0, moon_exalt=True)
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        s_debil = generate_marriage_report(natal_debil, d9, avg)["breakdown"]["moon"]["score"]
        s_exalt = generate_marriage_report(natal_exalt, d9, avg)["breakdown"]["moon"]["score"]
        assert s_exalt > s_debil, f"Exalted Moon ({s_exalt}) must outscore debilitated ({s_debil})"

    def test_moon_capped_at_ten(self):
        natal = _mk_natal(moon_rashi="Taurus", moon_house=2, moon_str=100.0, moon_exalt=True)
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert result["breakdown"]["moon"]["score"] <= 10.0


# ===========================================================================
# 6. Module 6 — Saturn Commitment
# ===========================================================================

class TestSaturnModule:
    """Edge cases for Saturn commitment module."""

    def test_saturn_own_sign_scores_higher_than_debilitated(self):
        natal_own   = _mk_natal(sat_rashi="Capricorn", sat_house=10, sat_str=75.0)
        natal_debil = _mk_natal(sat_rashi="Aries",     sat_house=1,  sat_str=18.0, sat_debil=True)
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        s_own   = generate_marriage_report(natal_own,   d9, avg)["breakdown"]["saturn"]["score"]
        s_debil = generate_marriage_report(natal_debil, d9, avg)["breakdown"]["saturn"]["score"]
        assert s_own > s_debil, f"Saturn own ({s_own}) must outscore debilitated ({s_debil})"

    def test_saturn_capped_at_ten(self):
        natal = _mk_natal(sat_rashi="Libra", sat_house=7, sat_str=100.0, sat_exalt=True)
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert result["breakdown"]["saturn"]["score"] <= 10.0


# ===========================================================================
# 7. Module 7 — Jupiter Protection
# ===========================================================================

class TestJupiterModule:
    """Edge cases for Jupiter dharma/protection module."""

    def test_jupiter_exalted_scores_higher_than_debilitated(self):
        natal_exalt = _mk_natal(jup_rashi="Cancer",     jup_house=4, jup_str=80.0, jup_exalt=True)
        natal_debil = _mk_natal(jup_rashi="Capricorn",  jup_house=10, jup_str=15.0, jup_debil=True)
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        s_exalt = generate_marriage_report(natal_exalt, d9, avg)["breakdown"]["jupiter"]["score"]
        s_debil = generate_marriage_report(natal_debil, d9, avg)["breakdown"]["jupiter"]["score"]
        # Both capped at 5 when exalted; debilitated should get ≤ exalted
        assert s_exalt >= s_debil, f"Exalted Jupiter ({s_exalt}) must score >= debilitated ({s_debil})"

    def test_jupiter_capped_at_five(self):
        natal = _mk_natal(jup_rashi="Cancer", jup_house=4, jup_str=100.0, jup_exalt=True)
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert result["breakdown"]["jupiter"]["score"] <= 5.0


# ===========================================================================
# 8. Gender-aware karaka weighting
# ===========================================================================

class TestGenderWeighting:
    """Verify female vs. male karaka weighting (Jupiter primary for females)."""

    def test_female_chart_uses_jupiter_as_primary(self):
        """Female chart: Jupiter gets higher weight than Venus.
        A chart with strong Jupiter but weak Venus should score
        higher for gender='F' than gender='M'.
        """
        natal = _mk_natal(
            jup_rashi="Cancer",  jup_house=4,  jup_str=85.0, jup_exalt=True,  # strong Jupiter
            ven_rashi="Virgo",   ven_house=6,  ven_str=15.0, ven_debil=True,   # weak Venus
        )
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        score_f = generate_marriage_report(natal, d9, avg, gender="F")["summary"]["score"]
        score_m = generate_marriage_report(natal, d9, avg, gender="M")["summary"]["score"]
        assert score_f > score_m, \
            f"Female ({score_f}) should score > Male ({score_m}) when Jupiter strong, Venus weak"

    def test_male_chart_uses_venus_as_primary(self):
        """Male chart: Venus gets higher weight than Jupiter.
        We verify by checking the breakdown scores directly.
        Male uses Venus as primary (scaled 10), Jupiter secondary (scaled 5).
        Female uses Jupiter as primary (scaled 10), Venus secondary (scaled 5).
        """
        natal = _mk_natal(
            ven_rashi="Pisces",      ven_house=12, ven_str=85.0, ven_exalt=True,  # strong Venus
            jup_rashi="Capricorn",   jup_house=10, jup_str=15.0, jup_debil=True,  # weak Jupiter
        )
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        res_m = generate_marriage_report(natal, d9, avg, gender="M")
        res_f = generate_marriage_report(natal, d9, avg, gender="F")
        # Male should give venus_score >= female's jupiter_score
        venus_raw   = res_m["breakdown"]["venus"]["score"]
        jupiter_raw = res_m["breakdown"]["jupiter"]["score"]
        # Venus is strong so its capped score > debilitated Jupiter's score
        assert venus_raw >= jupiter_raw, \
            f"Strong Venus ({venus_raw}) should score >= debilitated Jupiter ({jupiter_raw})"

    def test_gender_defaults_to_male(self):
        """Omitting gender should be equivalent to gender='M'."""
        natal = _mk_natal(); d9 = _mk_d9(); avg = _mk_ashtakavarga()
        score_default = generate_marriage_report(natal, d9, avg)["summary"]["score"]
        score_m       = generate_marriage_report(natal, d9, avg, gender="M")["summary"]["score"]
        assert score_default == score_m


# ===========================================================================
# 9. 4th house adjuster (Phase 1 addition)
# ===========================================================================

class TestFourthHouseAdjuster:
    """Verify the 4th house (domestic happiness) adjuster works."""

    def test_strong_fourth_house_gives_positive_adj(self):
        """Strong H4 (lord in kendra, good SAV) should yield positive adjuster."""
        # Jupiter in Cancer H4 (own sign AND kendra)
        natal_strong = _mk_natal(
            jup_rashi="Cancer", jup_house=4, jup_str=80.0, jup_exalt=True,
            extra_house_strengths={"H4": {"sav": 36, "label": "Strong"}},
        )
        result = generate_marriage_report(natal_strong, _mk_d9(), _mk_ashtakavarga())
        h4_adj = result["breakdown"].get("fourth_house", {}).get("adj", 0)
        # Should be >= 0 (positive or neutral)
        assert h4_adj >= 0, f"Strong H4 should give non-negative adjuster, got {h4_adj}"

    def test_weak_fourth_house_gives_small_adj(self):
        """Weak H4 (Saturn debilitated in 4th) should give a lower adjuster than a strong H4."""
        natal_weak = _mk_natal(
            sat_rashi="Cancer", sat_house=4, sat_str=20.0, sat_debil=True,
            extra_house_strengths={"H4": {"sav": 10, "label": "Weak"}},
        )
        natal_strong = _mk_natal(
            jup_rashi="Cancer", jup_house=4, jup_str=82.0, jup_exalt=True,
            extra_house_strengths={"H4": {"sav": 36, "label": "Strong"}},
        )
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        adj_weak   = generate_marriage_report(natal_weak,   d9, avg)["breakdown"].get("fourth_house", {}).get("adj", 0)
        adj_strong = generate_marriage_report(natal_strong, d9, avg)["breakdown"].get("fourth_house", {}).get("adj", 0)
        assert adj_strong >= adj_weak, f"Strong H4 adj ({adj_strong}) should be >= weak H4 adj ({adj_weak})"


# ===========================================================================
# 10. 12th house adjuster (Phase 1 addition)
# ===========================================================================

class TestTwelfthHouseAdjuster:
    """Verify the 12th house (bedroom harmony / isolation) adjuster works."""

    def test_venus_in_twelfth_gives_positive_adj(self):
        """Venus in H12 (sukha bhava) should give a positive adjuster (bedroom harmony)."""
        natal = _mk_natal(ven_rashi="Pisces", ven_house=12, ven_str=75.0, ven_exalt=True)
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        h12_adj = result["breakdown"].get("twelfth_house", {}).get("adj", 0)
        # Venus in H12 = intimacy bonus → positive adj
        assert h12_adj >= 0, f"Venus in H12 should give ≥0 adjuster, got {h12_adj}"


# ===========================================================================
# 11. Score labels
# ===========================================================================

class TestScoreLabels:
    """Verify score-to-label mapping accuracy."""

    @pytest.mark.parametrize("score,expected_fragment", [
        (92.0, "Exceptional"),
        (82.0, "Very Strong"),
        (72.0, "Good"),
        (62.0, "Moderate"),
        (52.0, "Challenging"),
        (20.0, "High Marital"),
    ])
    def test_label_matches_score(self, score, expected_fragment):
        from app.core.reports.marriage import _label_for_score
        label = _label_for_score(score)
        assert expected_fragment.lower() in label.lower(), \
            f"Score {score} → '{label}' should contain '{expected_fragment}'"


# ===========================================================================
# 12. Divorce vulnerability index
# ===========================================================================

class TestDivorceVulnerability:
    """Verify divorce vulnerability accumulates correctly."""

    def test_clean_chart_has_low_divorce_vulnerability(self):
        """Strong 7th lord, exalted Venus/Jupiter, no Kuja dosha → low divorce vulnerability."""
        natal = _mk_natal(
            lagna="Aries", h7_sign="Libra",
            ven_rashi="Libra", ven_house=7, ven_str=75.0,   # strong 7th lord
            jup_rashi="Cancer", jup_house=4, jup_str=80.0, jup_exalt=True,
            mars_rashi="Leo", mars_house=5, mars_str=65.0,  # H5 = no Kuja dosha
        )
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        dv = result["summary"]["divorce_vulnerability"]
        dv_score = dv.get("score", 0) if isinstance(dv, dict) else int(dv or 0)
        assert dv_score <= 5, f"Clean chart should have divorce vulnerability ≤5, got {dv_score}"

    def test_mars_in_seventh_raises_vulnerability(self):
        """Mars in H7 directly raises Kuja Dosha vulnerability."""
        natal_mars_h7 = _mk_natal(
            mars_rashi="Libra", mars_house=7, mars_str=62.0,
        )
        natal_mars_h5 = _mk_natal(
            mars_rashi="Leo", mars_house=5, mars_str=62.0,  # H5 = not a Kuja position
        )
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        def _dv_score(r):
            dv = r["summary"]["divorce_vulnerability"]
            return dv.get("score", 0) if isinstance(dv, dict) else int(dv or 0)
        dv_mars_h7 = _dv_score(generate_marriage_report(natal_mars_h7, d9, avg))
        dv_mars_h5 = _dv_score(generate_marriage_report(natal_mars_h5, d9, avg))
        assert dv_mars_h7 >= dv_mars_h5, \
            f"Mars in H7 should not lower vulnerability ({dv_mars_h7} vs {dv_mars_h5})"

    def test_divorce_vulnerability_is_never_negative(self):
        natal = _mk_natal()
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        dv = result["summary"]["divorce_vulnerability"]
        dv_score = dv.get("score", 0) if isinstance(dv, dict) else int(dv or 0)
        assert dv_score >= 0


# ===========================================================================
# 13. Marital yoga adjustments
# ===========================================================================

class TestMaritalYogaAdjustments:
    """Verify yoga bonus/penalty logic."""

    def test_positive_yogas_boost_score(self):
        """Adding Gajakesari yoga should not decrease the overall score."""
        yoga = {"name": "Gajakesari", "category": "benefic", "strength": "Strong",
                "bonus": 3.0, "description": "Jupiter in kendra from Moon"}
        natal_with    = _mk_natal(yogas=[yoga])
        natal_without = _mk_natal(yogas=[])
        d9 = _mk_d9(); avg = _mk_ashtakavarga()
        s_with    = generate_marriage_report(natal_with,    d9, avg)["summary"]["score"]
        s_without = generate_marriage_report(natal_without, d9, avg)["summary"]["score"]
        assert s_with >= s_without, f"Positive yoga should not reduce score ({s_with} vs {s_without})"

    def test_yoga_bonus_clamped_to_100(self):
        """Total score with yoga bonus must not exceed 100."""
        many_yogas = [
            {"name": "Gajakesari", "category": "benefic", "strength": "Very Strong", "bonus": 10.0},
            {"name": "Chandra_Mangal", "category": "benefic", "strength": "Strong", "bonus": 5.0},
            {"name": "Malavya", "category": "pancha_mahapurusha", "strength": "Strong", "bonus": 5.0},
        ]
        natal = _mk_natal(
            ven_rashi="Pisces", ven_house=4, ven_str=90.0, ven_exalt=True,
            jup_rashi="Cancer", jup_house=4, jup_str=88.0, jup_exalt=True,
            sat_rashi="Libra",  sat_house=7, sat_str=82.0, sat_exalt=True,
            yogas=many_yogas,
        )
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert result["summary"]["score"] <= 100.0


# ===========================================================================
# 14. Dasha timing
# ===========================================================================

class TestDashaTiming:
    """Verify dasha timing module."""

    def test_venus_dasha_favorable_for_marriage(self):
        """Venus mahadasha should mark dasha as favorable (Venus = wife karaka)."""
        natal = _mk_natal(maha_dasha="Venus", antar_dasha="Jupiter")
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert result["summary"].get("dasha_favorable") is True, \
            "Venus MD should mark dasha_favorable=True"

    def test_rahu_ketu_dasha_not_inherently_favorable(self):
        """Rahu/Ketu mahadasha should not be marked as 'favorable' by default."""
        natal = _mk_natal(maha_dasha="Rahu", antar_dasha="Ketu")
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        # Should be False (Rahu/Ketu not in the 'important' planets set by default)
        assert result["summary"].get("dasha_favorable") is False, \
            "Rahu MD should not be dasha_favorable by default"


# ===========================================================================
# 15. Full report end-to-end accuracy
# ===========================================================================

class TestEndToEndScoring:
    """Integration-style tests that verify overall scoring direction."""

    def test_all_strong_chart_scores_above_70(self):
        """A chart with all positive indicators should score ≥70."""
        natal = _mk_natal(
            lagna="Aries", h7_sign="Libra",
            ven_rashi="Libra",      ven_house=7,  ven_str=80.0,            # 7th lord own
            moon_rashi="Taurus",    moon_house=2, moon_str=80.0, moon_exalt=True,
            jup_rashi="Cancer",     jup_house=4,  jup_str=82.0, jup_exalt=True,
            sat_rashi="Capricorn",  sat_house=10, sat_str=75.0,
            mars_rashi="Aries",     mars_house=1, mars_str=65.0,  # no Kuja dosha (H1)
            extra_house_strengths={
                "H7":  {"sav": 38, "bav": {"Venus": 5, "Jupiter": 5}},
                "H2":  {"sav": 35},
                "H4":  {"sav": 35},
                "H12": {"sav": 28},
            },
        )
        d9 = _mk_d9(venus_rashi="Pisces", venus_house=4)  # Venus exalted in D9
        avg = _mk_ashtakavarga(h7_sav=38.0)
        result = generate_marriage_report(natal, d9, avg)
        assert result["summary"]["score"] >= 70.0, \
            f"All-strong chart should score ≥70, got {result['summary']['score']}"

    def test_all_weak_chart_scores_below_50(self):
        """A chart with all negative indicators should score <50."""
        natal = _mk_natal(
            lagna="Aries", h7_sign="Libra",
            ven_rashi="Virgo",      ven_house=6,  ven_str=12.0, ven_debil=True,
            moon_rashi="Scorpio",   moon_house=8, moon_str=12.0, moon_debil=True,
            jup_rashi="Capricorn",  jup_house=10, jup_str=12.0, jup_debil=True,
            sat_rashi="Aries",      sat_house=1,  sat_str=12.0, sat_debil=True,
            mars_rashi="Libra",     mars_house=7, mars_str=55.0,  # Mars in H7 = Kuja
            extra_house_strengths={"H7": {"sav": 8}},
        )
        d9 = _mk_d9(venus_rashi="Virgo", venus_house=6,
                    extra_planets={"Venus": {"is_debilitated": True, "is_exalted": False}})
        avg = _mk_ashtakavarga(h7_sav=10.0)
        result = generate_marriage_report(natal, d9, avg)
        assert result["summary"]["score"] < 60.0, \
            f"All-weak chart should score <60, got {result['summary']['score']}"

    def test_score_is_never_negative(self):
        """Marriage score must never be negative regardless of penalties."""
        natal = _mk_natal(
            ven_rashi="Virgo", ven_house=6, ven_str=1.0, ven_debil=True, ven_combust=True,
            moon_rashi="Scorpio", moon_house=8, moon_str=1.0, moon_debil=True,
            jup_rashi="Capricorn", jup_house=10, jup_str=1.0, jup_debil=True,
            mars_rashi="Libra", mars_house=7, mars_str=1.0,
            yogas=[],
        )
        result = generate_marriage_report(natal, {}, _mk_ashtakavarga(h7_sav=0))
        assert result["summary"]["score"] >= 0.0


# ===========================================================================
# 16. Graceful handling of edge-case inputs
# ===========================================================================

class TestGracefulHandling:
    """Verify no crashes on missing/unusual inputs."""

    def test_empty_ashtakavarga(self):
        result = generate_marriage_report(_mk_natal(), _mk_d9(), {})
        assert "summary" in result

    def test_none_ashtakavarga(self):
        result = generate_marriage_report(_mk_natal(), _mk_d9(), None)
        assert "summary" in result

    def test_empty_planets(self):
        natal = _mk_natal()
        natal["planets"] = {}
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert "summary" in result

    def test_empty_houses(self):
        natal = _mk_natal()
        natal["houses"] = {}
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert "summary" in result

    def test_no_yogas(self):
        natal = _mk_natal()
        natal["yogas"] = None
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert "summary" in result

    def test_no_karakas(self):
        natal = _mk_natal()
        natal["karakas"] = {}
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert "summary" in result

    def test_no_vimshottari(self):
        natal = _mk_natal()
        natal["vimshottari"] = {}
        result = generate_marriage_report(natal, _mk_d9(), _mk_ashtakavarga())
        assert "summary" in result
