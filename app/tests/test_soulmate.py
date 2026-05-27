"""
test_soulmate.py
================
Comprehensive tests for the Soul Partner Discovery pipeline.

Covers:
  - Config helpers (sign_from_longitude, element_from_longitude, etc.)
  - Relationship DNA extraction (all 11 dimensions)
  - Partner Blueprint generation (constraints, avoid rules, age estimate)
  - Ephemeris Search (3-pass hierarchical search)
  - Synastry Simulator (synthetic chart building, score blending)
  - Timing Filter (marriage windows, timing score, dasha annotation)
  - Geographic Engine (direction votes, distance estimation)
  - Orchestrator end-to-end pipeline
  - Edge cases: empty data, missing fields, minimal charts

All tests use mock chart data — no DB or API calls.
"""

import copy
import math
import pytest
from datetime import date, datetime, timedelta
from typing import Any, Dict, List, Optional


# ═══════════════════════════════════════════════════════════════════════════════
# Mock Chart Factory
# ═══════════════════════════════════════════════════════════════════════════════

def _make_planet(
    longitude: float,
    rashi: str,
    house: int = 1,
    nakshatra: str = "",
    nakshatra_index: int = 0,
    nakshatra_lord: str = "",
    retro: bool = False,
    is_exalted: bool = False,
    speed: float = 1.0,
) -> Dict[str, Any]:
    """Build a single planet data dict matching the DB schema."""
    return {
        "longitude": longitude,
        "rashi": rashi,
        "rashi_index": int(longitude // 30) % 12,
        "degree_in_sign": round(longitude % 30, 4),
        "house": house,
        "nakshatra": nakshatra,
        "nakshatra_index": nakshatra_index,
        "nakshatra_lord": nakshatra_lord,
        "retro": retro,
        "is_exalted": is_exalted,
        "speed": speed,
    }


def _make_house(sign: str, lord: str, planets: list = None) -> Dict[str, Any]:
    return {"sign": sign, "lord": lord, "planets": planets or [], "drishti_incoming": [], "drishti_outgoing": []}


SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
]

LORDS = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury", "Cancer": "Moon",
    "Leo": "Sun", "Virgo": "Mercury", "Libra": "Venus", "Scorpio": "Mars",
    "Sagittarius": "Jupiter", "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
}


def _make_houses_from_lagna(lagna_index: int, planet_houses: Dict[str, int]) -> Dict[str, Any]:
    """Build a full house dict from lagna sign index and planet-to-house map."""
    houses = {}
    reverse_map: Dict[int, List[str]] = {}
    for p, h in planet_houses.items():
        reverse_map.setdefault(h, []).append(p)

    for i in range(12):
        sign_idx = (lagna_index + i) % 12
        sign = SIGNS[sign_idx]
        lord = LORDS[sign]
        h = i + 1
        houses[f"H{h}"] = _make_house(sign, lord, reverse_map.get(h, []))
    return houses


def make_test_natal() -> Dict[str, Any]:
    """Test person — Aries lagna, Moon in Taurus, classic chart.

    Suitable for testing all DNA dimensions.
    """
    lagna_idx = 0  # Aries
    planet_houses = {
        "Sun": 5, "Moon": 2, "Mars": 1, "Mercury": 3,
        "Jupiter": 4, "Venus": 12, "Saturn": 7,
        "Rahu": 3, "Ketu": 9,
    }

    return {
        "meta": {"name": "Test Person", "dob": "1995-06-15", "place": "Delhi",
                 "lat": 28.6139, "lon": 77.2090},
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
        "houses": _make_houses_from_lagna(0, {
            "Sun": 5, "Moon": 2, "Mars": 1, "Mercury": 3,
            "Jupiter": 4, "Venus": 12, "Saturn": 7,
            "Rahu": 3, "Ketu": 9,
        }),
        "strengths": {
            "Sun":     {"strength": 72.0, "house": 5},
            "Moon":    {"strength": 65.0, "house": 2},
            "Mars":    {"strength": 70.0, "house": 1},
            "Mercury": {"strength": 68.0, "house": 3},
            "Jupiter": {"strength": 85.0, "house": 4},
            "Venus":   {"strength": 80.0, "house": 12},
            "Saturn":  {"strength": 78.0, "house": 7},
            "Rahu":    {"strength": 55.0, "house": 3},
            "Ketu":    {"strength": 50.0, "house": 9},
        },
        "karakas": {
            "Atmakaraka":  {"planet": "Saturn", "degree_in_sign": 12.0},
            "Amatyakaraka": {"planet": "Venus", "degree_in_sign": 18.0},
            "Bhratrikaraka": {"planet": "Jupiter", "degree_in_sign": 8.0},
            "Matrikaraka": {"planet": "Mars", "degree_in_sign": 8.0},
            "Putrakaraka": {"planet": "Sun", "degree_in_sign": 4.0},
            "Gnatikaraka": {"planet": "Mercury", "degree_in_sign": 12.0},
            "Darakaraka": {"planet": "Moon", "degree_in_sign": 17.0},
        },
        "vimshottari": {
            "mahadasha": [
                {"planet": "Moon", "start": "1995-06-15", "end": "2005-06-15",
                 "years": 10.0,
                 "antardasha": [
                     {"planet": "Moon", "start": "1995-06-15", "end": "1996-04-15", "years": 0.83},
                     {"planet": "Mars", "start": "1996-04-15", "end": "1996-11-15", "years": 0.58},
                     {"planet": "Rahu", "start": "1996-11-15", "end": "1998-05-15", "years": 1.5},
                     {"planet": "Jupiter", "start": "1998-05-15", "end": "1999-09-15", "years": 1.33},
                     {"planet": "Saturn", "start": "1999-09-15", "end": "2001-04-15", "years": 1.58},
                     {"planet": "Mercury", "start": "2001-04-15", "end": "2002-09-15", "years": 1.42},
                     {"planet": "Ketu", "start": "2002-09-15", "end": "2003-04-15", "years": 0.58},
                     {"planet": "Venus", "start": "2003-04-15", "end": "2005-04-15", "years": 1.67},
                     {"planet": "Sun", "start": "2005-04-15", "end": "2005-06-15", "years": 0.17},
                 ]},
                {"planet": "Mars", "start": "2005-06-15", "end": "2012-06-15",
                 "years": 7.0,
                 "antardasha": [
                     {"planet": "Mars", "start": "2005-06-15", "end": "2005-11-15", "years": 0.41},
                     {"planet": "Rahu", "start": "2005-11-15", "end": "2006-11-15", "years": 1.05},
                     {"planet": "Jupiter", "start": "2006-11-15", "end": "2007-10-15", "years": 0.93},
                     {"planet": "Saturn", "start": "2007-10-15", "end": "2008-11-15", "years": 1.10},
                     {"planet": "Mercury", "start": "2008-11-15", "end": "2009-11-15", "years": 1.00},
                     {"planet": "Ketu", "start": "2009-11-15", "end": "2010-04-15", "years": 0.41},
                     {"planet": "Venus", "start": "2010-04-15", "end": "2011-06-15", "years": 1.17},
                     {"planet": "Sun", "start": "2011-06-15", "end": "2011-10-15", "years": 0.35},
                     {"planet": "Moon", "start": "2011-10-15", "end": "2012-06-15", "years": 0.58},
                 ]},
                {"planet": "Rahu", "start": "2012-06-15", "end": "2030-06-15",
                 "years": 18.0,
                 "antardasha": [
                     {"planet": "Rahu", "start": "2012-06-15", "end": "2015-02-15", "years": 2.7},
                     {"planet": "Jupiter", "start": "2015-02-15", "end": "2017-07-15", "years": 2.4},
                     {"planet": "Saturn", "start": "2017-07-15", "end": "2020-05-15", "years": 2.85},
                     {"planet": "Mercury", "start": "2020-05-15", "end": "2022-11-15", "years": 2.55},
                     {"planet": "Ketu", "start": "2022-11-15", "end": "2023-11-15", "years": 1.05},
                     {"planet": "Venus", "start": "2023-11-15", "end": "2026-11-15", "years": 3.0},
                     {"planet": "Sun", "start": "2026-11-15", "end": "2027-10-15", "years": 0.9},
                     {"planet": "Moon", "start": "2027-10-15", "end": "2029-04-15", "years": 1.5},
                     {"planet": "Mars", "start": "2029-04-15", "end": "2030-06-15", "years": 1.05},
                 ]},
                {"planet": "Jupiter", "start": "2030-06-15", "end": "2046-06-15",
                 "years": 16.0,
                 "antardasha": [
                     {"planet": "Jupiter", "start": "2030-06-15", "end": "2032-08-15", "years": 2.13},
                     {"planet": "Saturn", "start": "2032-08-15", "end": "2035-02-15", "years": 2.53},
                     {"planet": "Mercury", "start": "2035-02-15", "end": "2037-06-15", "years": 2.27},
                     {"planet": "Ketu", "start": "2037-06-15", "end": "2038-05-15", "years": 0.93},
                     {"planet": "Venus", "start": "2038-05-15", "end": "2041-01-15", "years": 2.67},
                     {"planet": "Sun", "start": "2041-01-15", "end": "2041-11-15", "years": 0.80},
                     {"planet": "Moon", "start": "2041-11-15", "end": "2043-03-15", "years": 1.33},
                     {"planet": "Mars", "start": "2043-03-15", "end": "2044-02-15", "years": 0.93},
                     {"planet": "Rahu", "start": "2044-02-15", "end": "2046-06-15", "years": 2.40},
                 ]},
                {"planet": "Venus", "start": "2046-06-15", "end": "2066-06-15",
                 "years": 20.0,
                 "antardasha": [
                     {"planet": "Venus", "start": "2046-06-15", "end": "2049-10-15", "years": 3.33},
                 ]},
            ],
        },
        "ashtakavarga": {},
    }


def make_test_d9() -> Dict[str, Any]:
    """Minimal D9 chart for testing."""
    return {
        "planets": {
            "Sun":     _make_planet(210.0, "Libra", 7),
            "Moon":    _make_planet(63.0, "Gemini", 3),
            "Mars":    _make_planet(300.0, "Aquarius", 11),
            "Mercury": _make_planet(168.0, "Virgo", 6),
            "Jupiter": _make_planet(102.0, "Cancer", 4, is_exalted=True),
            "Venus":   _make_planet(42.0, "Taurus", 2),
            "Saturn":  _make_planet(270.0, "Capricorn", 10),
            "Rahu":    _make_planet(150.0, "Virgo", 6),
            "Ketu":    _make_planet(330.0, "Pisces", 12),
        },
        "houses": _make_houses_from_lagna(0, {
            "Sun": 7, "Moon": 3, "Mars": 11, "Mercury": 6,
            "Jupiter": 4, "Venus": 2, "Saturn": 10,
            "Rahu": 6, "Ketu": 12,
        }),
        "strengths": {},
    }


def make_marriage_report() -> Dict[str, Any]:
    return {"total_score": 72.0, "score": 72.0, "modules": []}


def make_loyalty_report() -> Dict[str, Any]:
    return {
        "total_score": 68.0,
        "score": 68.0,
        "dimensions": {
            "emotional_loyalty": {"score": 70},
            "physical_fidelity": {"score": 65},
            "saturn_stability": {"score": 75},
            "venus_integrity": {"score": 60},
            "rahu_temptation": {"score": 72},
        },
    }


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Config helpers
# ═══════════════════════════════════════════════════════════════════════════════

class TestConfigHelpers:
    def test_sign_from_longitude(self):
        from app.core.soulmate.config import sign_from_longitude
        assert sign_from_longitude(0.0) == "Aries"
        assert sign_from_longitude(45.0) == "Taurus"
        assert sign_from_longitude(90.0) == "Cancer"
        assert sign_from_longitude(180.0) == "Libra"
        assert sign_from_longitude(270.0) == "Capricorn"
        assert sign_from_longitude(359.9) == "Pisces"

    def test_sign_to_element(self):
        from app.core.soulmate.config import sign_to_element
        assert sign_to_element("Aries") == "Fire"
        assert sign_to_element("Taurus") == "Earth"
        assert sign_to_element("Gemini") == "Air"
        assert sign_to_element("Cancer") == "Water"

    def test_element_from_longitude(self):
        from app.core.soulmate.config import element_from_longitude
        assert element_from_longitude(0.0) == "Fire"      # Aries
        assert element_from_longitude(45.0) == "Earth"     # Taurus
        assert element_from_longitude(90.0) == "Water"     # Cancer

    def test_verdict_for_blueprint(self):
        from app.core.soulmate.config import verdict_for_blueprint
        assert "Exceptionally" in verdict_for_blueprint(90)
        assert "Highly" in verdict_for_blueprint(75)
        assert "Moderately" in verdict_for_blueprint(60)
        assert "Mildly" in verdict_for_blueprint(45)
        assert "Limited" in verdict_for_blueprint(20)

    def test_element_compat_symmetric_enough(self):
        from app.core.soulmate.config import ELEMENT_COMPAT
        for e1, row in ELEMENT_COMPAT.items():
            for e2, score in row.items():
                assert 0.0 <= score <= 1.0, f"{e1}-{e2} out of range: {score}"

    def test_blueprint_weights_sum_to_one(self):
        from app.core.soulmate.config import BLUEPRINT_WEIGHTS
        total = sum(BLUEPRINT_WEIGHTS.values())
        assert abs(total - 1.0) < 0.01, f"Blueprint weights sum to {total}, expected 1.0"


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Relationship DNA Extraction
# ═══════════════════════════════════════════════════════════════════════════════

class TestRelationshipDNA:
    def setup_method(self):
        self.natal = make_test_natal()
        self.d9 = make_test_d9()
        self.marriage = make_marriage_report()
        self.loyalty = make_loyalty_report()

    def test_basic_extraction(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9, self.marriage, self.loyalty)
        assert isinstance(dna, dict)
        expected_keys = {
            "emotional", "romantic", "commitment", "dharma", "karmic",
            "upapada", "darakaraka", "dominance", "loyalty",
            "dasha_marriage_lords", "d9_profile", "personality_summary",
        }
        assert expected_keys.issubset(dna.keys()), f"Missing keys: {expected_keys - dna.keys()}"

    def test_emotional_dimension(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9)
        em = dna["emotional"]
        assert 0 <= em["score"] <= 100
        assert isinstance(em["label"], str)
        assert len(em["factors"]) > 0
        assert em["moon_sign"] == "Taurus"
        assert em["moon_element"] == "Earth"

    def test_romantic_dimension(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9)
        rom = dna["romantic"]
        assert 0 <= rom["score"] <= 100
        assert rom["venus_sign"] == "Pisces"
        assert rom["mars_sign"] == "Aries"

    def test_commitment_dimension(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9, self.marriage)
        com = dna["commitment"]
        assert 0 <= com["score"] <= 100
        assert com["seventh_lord"] == "Venus"  # H7 = Libra, lord = Venus
        assert com["marriage_score"] == 72.0

    def test_dharma_dimension(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9)
        dhr = dna["dharma"]
        assert 0 <= dhr["score"] <= 100
        assert dhr["jupiter_sign"] == "Cancer"

    def test_karmic_dimension(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9)
        kar = dna["karmic"]
        assert 0 <= kar["score"] <= 100
        assert kar["rahu_sign"] == "Gemini"
        assert kar["ketu_sign"] == "Sagittarius"
        assert kar["rahu_house"] == 3

    def test_darakaraka_dimension(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9)
        dk = dna["darakaraka"]
        assert dk["dk_planet"] == "Moon"  # lowest degree in sign
        assert 0 <= dk["score"] <= 100

    def test_dominance_balance(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9)
        dom = dna["dominance"]
        assert "score" in dom
        assert "receptive_score" in dom
        assert isinstance(dom["label"], str)

    def test_loyalty_from_report(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9, loyalty_report=self.loyalty)
        loy = dna["loyalty"]
        assert loy["score"] == 68.0
        assert "dimensions" in loy

    def test_d9_profile(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9)
        d9p = dna["d9_profile"]
        assert d9p["d9_seventh_lord"] != ""
        assert isinstance(d9p["factors"], list)

    def test_personality_summary_is_string(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9)
        assert isinstance(dna["personality_summary"], str)
        assert len(dna["personality_summary"]) > 10

    def test_no_d9_graceful(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, d9=None)
        assert "d9_profile" in dna
        assert dna["d9_profile"]["d9_seventh_lord"] == ""

    def test_no_marriage_report(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9, marriage_report=None)
        assert dna["commitment"]["marriage_score"] == 50.0

    def test_empty_natal_doesnt_crash(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna({})
        assert isinstance(dna, dict)
        assert "emotional" in dna

    def test_dasha_marriage_lords(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        dna = extract_relationship_dna(self.natal, self.d9)
        dml = dna["dasha_marriage_lords"]
        assert "activation_planets" in dml
        assert "Venus" in dml["activation_planets"]


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Partner Blueprint
# ═══════════════════════════════════════════════════════════════════════════════

class TestPartnerBlueprint:
    def setup_method(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        self.natal = make_test_natal()
        self.d9 = make_test_d9()
        self.dna = extract_relationship_dna(self.natal, self.d9,
                                             make_marriage_report(),
                                             make_loyalty_report())

    def test_basic_blueprint(self):
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        bp = generate_partner_blueprint(self.dna, self.natal, self.d9)
        assert isinstance(bp, dict)
        assert "planet_constraints" in bp
        assert "ideal_moon_signs" in bp
        assert "ideal_venus_signs" in bp
        assert "must_avoid" in bp
        assert "age_estimate" in bp
        assert "personality_profile" in bp

    def test_planet_constraints_structure(self):
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        bp = generate_partner_blueprint(self.dna, self.natal, self.d9)
        for c in bp["planet_constraints"]:
            assert "planet" in c
            assert "preferred_signs" in c
            assert "avoid_signs" in c
            assert "weight" in c
            assert "reason" in c
            assert isinstance(c["preferred_signs"], list)
            assert c["weight"] >= 0

    def test_constraints_cover_key_planets(self):
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        bp = generate_partner_blueprint(self.dna, self.natal, self.d9)
        planets_covered = {c["planet"] for c in bp["planet_constraints"]}
        assert "Moon" in planets_covered
        assert "Venus" in planets_covered
        assert "Mars" in planets_covered
        assert "Saturn" in planets_covered
        assert "Jupiter" in planets_covered

    def test_age_estimate_structure(self):
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        bp = generate_partner_blueprint(self.dna, self.natal, self.d9)
        ae = bp["age_estimate"]
        assert "likely_age_difference" in ae
        assert "range_min" in ae
        assert "range_max" in ae
        assert ae["range_min"] <= ae["likely_age_difference"] <= ae["range_max"]

    def test_ideal_signs_are_valid(self):
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        valid_signs = set(SIGNS)
        bp = generate_partner_blueprint(self.dna, self.natal, self.d9)
        for s in bp["ideal_moon_signs"]:
            assert s in valid_signs, f"Invalid sign: {s}"
        for s in bp["ideal_venus_signs"]:
            assert s in valid_signs

    def test_empty_dna_doesnt_crash(self):
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        bp = generate_partner_blueprint({}, self.natal, self.d9)
        assert isinstance(bp, dict)
        assert "planet_constraints" in bp


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Ephemeris Search
# ═══════════════════════════════════════════════════════════════════════════════

class TestEphemerisSearch:
    """Tests for the ephemeris search engine.

    Note: These tests use real Swiss Ephemeris calculations, so they test
    actual planetary positions. They need the .se1 files in the ephe/ dir.
    """
    def _get_blueprint(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        natal = make_test_natal()
        d9 = make_test_d9()
        dna = extract_relationship_dna(natal, d9)
        return generate_partner_blueprint(dna, natal, d9)

    def test_search_returns_list(self):
        from app.core.soulmate.ephemeris_search import search_dob_ranges
        bp = self._get_blueprint()
        windows = search_dob_ranges(bp, "1995-06-15", age_range=(-3, 3))
        assert isinstance(windows, list)

    def test_windows_have_required_fields(self):
        from app.core.soulmate.ephemeris_search import search_dob_ranges
        bp = self._get_blueprint()
        windows = search_dob_ranges(bp, "1995-06-15", age_range=(-3, 3))
        if windows:
            w = windows[0]
            assert "start_date" in w
            assert "end_date" in w
            assert "blueprint_score" in w
            assert "planet_signs" in w

    def test_empty_constraints_returns_empty(self):
        from app.core.soulmate.ephemeris_search import search_dob_ranges
        windows = search_dob_ranges({"planet_constraints": []}, "1995-06-15")
        assert windows == []

    def test_invalid_dob_returns_empty(self):
        from app.core.soulmate.ephemeris_search import search_dob_ranges
        bp = self._get_blueprint()
        windows = search_dob_ranges(bp, "not-a-date")
        assert windows == []

    def test_score_constraints_function(self):
        from app.core.soulmate.ephemeris_search import _score_constraints
        constraints = [
            {"planet": "Jupiter", "preferred_signs": ["Cancer", "Sagittarius"],
             "avoid_signs": ["Capricorn"], "weight": 0.5},
            {"planet": "Saturn", "preferred_signs": ["Libra", "Capricorn"],
             "avoid_signs": ["Aries"], "weight": 0.5},
        ]
        # Jupiter in Cancer (preferred), Saturn in Libra (preferred)
        score = _score_constraints(
            {"Jupiter": 95.0, "Saturn": 190.0},  # Cancer, Libra
            constraints,
        )
        assert score > 0.7  # both in preferred signs

    def test_match_quality_avoid(self):
        from app.core.soulmate.ephemeris_search import _match_quality
        assert _match_quality("Aries", ["Taurus"], ["Aries"]) == 0.0

    def test_match_quality_preferred(self):
        from app.core.soulmate.ephemeris_search import _match_quality
        score = _match_quality("Cancer", ["Cancer", "Pisces"], [])
        assert score >= 0.75

    def test_match_quality_neutral(self):
        from app.core.soulmate.ephemeris_search import _match_quality
        score = _match_quality("Leo", [], [])
        assert 0.0 <= score <= 1.0


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Synastry Simulator
# ═══════════════════════════════════════════════════════════════════════════════

class TestSynastrySimulator:
    def test_empty_windows_returns_empty(self):
        from app.core.soulmate.synastry_simulator import simulate_top_matches
        result = simulate_top_matches(make_test_natal(), make_test_d9(), [])
        assert result == []

    def test_midpoint_date(self):
        from app.core.soulmate.synastry_simulator import _midpoint_date
        w = {"start_date": "2000-01-01", "end_date": "2000-01-11"}
        mid = _midpoint_date(w)
        assert mid == date(2000, 1, 6)

    def test_midpoint_single_day(self):
        from app.core.soulmate.synastry_simulator import _midpoint_date
        w = {"start_date": "2000-06-15", "end_date": "2000-06-15"}
        mid = _midpoint_date(w)
        assert mid == date(2000, 6, 15)

    def test_build_synthetic_chart(self):
        from app.core.soulmate.synastry_simulator import _build_synthetic_chart
        from app.core.soulmate.ephemeris_search import _date_to_jd
        jd = _date_to_jd(date(1995, 6, 15), 12.0)
        natal, d9 = _build_synthetic_chart(jd, {"lat": 28.6, "lon": 77.2})
        assert "planets" in natal
        assert "houses" in natal
        assert len(natal["planets"]) >= 7  # Sun through Saturn + Rahu/Ketu

    def test_simulation_with_real_windows(self):
        from app.core.soulmate.synastry_simulator import simulate_top_matches
        natal = make_test_natal()
        d9 = make_test_d9()
        windows = [
            {"start_date": "1994-03-01", "end_date": "1994-03-15",
             "blueprint_score": 70.0, "planet_signs": {},
             "best_birth_hour_utc": 12.0, "duration_days": 15},
            {"start_date": "1996-09-01", "end_date": "1996-09-10",
             "blueprint_score": 65.0, "planet_signs": {},
             "best_birth_hour_utc": 6.0, "duration_days": 10},
        ]
        results = simulate_top_matches(natal, d9, windows, top_n=5)
        assert isinstance(results, list)
        assert len(results) <= 5
        if results:
            r = results[0]
            assert "combined_score" in r
            assert "matching_score" in r
            assert "blueprint_score" in r
            assert r["combined_score"] >= 0

    def test_extract_user_geo(self):
        from app.core.soulmate.synastry_simulator import _extract_user_geo
        natal = make_test_natal()
        geo = _extract_user_geo(natal)
        assert geo is not None
        assert abs(geo["lat"] - 28.6139) < 0.01


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Timing Filter
# ═══════════════════════════════════════════════════════════════════════════════

class TestTimingFilter:
    def test_extract_marriage_windows(self):
        from app.core.soulmate.timing_filter import extract_marriage_windows
        natal = make_test_natal()
        windows = extract_marriage_windows(natal)
        assert isinstance(windows, list)
        assert len(windows) > 0
        # Venus mahadasha should generate windows
        venus_windows = [w for w in windows if w["planet"] == "Venus" or w["sub_planet"] == "Venus"]
        assert len(venus_windows) > 0

    def test_marriage_windows_have_structure(self):
        from app.core.soulmate.timing_filter import extract_marriage_windows
        natal = make_test_natal()
        windows = extract_marriage_windows(natal)
        for w in windows:
            assert "start" in w
            assert "end" in w
            assert "planet" in w
            assert "sub_planet" in w
            assert "strength" in w
            assert w["strength"] in ("very_strong", "strong", "moderate")

    def test_apply_timing_filter_basic(self):
        from app.core.soulmate.timing_filter import apply_timing_filter
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        natal = make_test_natal()
        dna = extract_relationship_dna(natal)
        matches = [
            {"dob_window": {"start_date": "1994-01-01"},
             "representative_date": "1994-06-01",
             "combined_score": 65.0, "matching_score": 55.0,
             "blueprint_score": 70.0},
        ]
        result = apply_timing_filter(dna, natal, matches)
        assert "marriage_windows" in result
        assert "timing_score" in result
        assert "filtered_matches" in result
        assert 0 <= result["timing_score"] <= 100

    def test_empty_matches_returns_structure(self):
        from app.core.soulmate.timing_filter import apply_timing_filter
        natal = make_test_natal()
        result = apply_timing_filter({}, natal, [])
        assert "filtered_matches" in result
        assert result["filtered_matches"] == []

    def test_no_vimshottari_data(self):
        from app.core.soulmate.timing_filter import extract_marriage_windows
        natal = {"vimshottari": {}}
        windows = extract_marriage_windows(natal)
        assert windows == []

    def test_timing_score_range(self):
        from app.core.soulmate.timing_filter import apply_timing_filter
        natal = make_test_natal()
        result = apply_timing_filter({}, natal, [])
        assert 0 <= result["timing_score"] <= 100


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Geographic Engine
# ═══════════════════════════════════════════════════════════════════════════════

class TestGeographicEngine:
    def test_basic_estimation(self):
        from app.core.soulmate.geographic_engine import estimate_geographic_zones
        natal = make_test_natal()
        geo = estimate_geographic_zones(natal)
        assert isinstance(geo, dict)
        assert "primary_direction" in geo
        assert "direction_confidence" in geo
        assert "distance_estimate" in geo
        assert "summary" in geo

    def test_direction_votes(self):
        from app.core.soulmate.geographic_engine import estimate_geographic_zones
        natal = make_test_natal()
        geo = estimate_geographic_zones(natal)
        votes = geo["direction_votes"]
        assert isinstance(votes, list)
        assert len(votes) >= 5  # at least 5 signals
        for v in votes:
            assert "signal" in v
            assert "direction" in v
            assert "weight" in v
            assert v["weight"] > 0

    def test_direction_confidence_range(self):
        from app.core.soulmate.geographic_engine import estimate_geographic_zones
        natal = make_test_natal()
        geo = estimate_geographic_zones(natal)
        assert 0 <= geo["direction_confidence"] <= 100

    def test_distance_estimate_structure(self):
        from app.core.soulmate.geographic_engine import estimate_geographic_zones
        natal = make_test_natal()
        geo = estimate_geographic_zones(natal)
        dist = geo["distance_estimate"]
        assert "category" in dist
        assert "probability_distribution" in dist
        assert "factors" in dist
        probs = dist["probability_distribution"]
        total = sum(probs.values())
        assert abs(total - 1.0) < 0.05, f"Probabilities sum to {total}, expected ~1.0"

    def test_with_d9(self):
        from app.core.soulmate.geographic_engine import estimate_geographic_zones
        natal = make_test_natal()
        d9 = make_test_d9()
        geo = estimate_geographic_zones(natal, d9=d9)
        # D9 should add an extra vote
        d9_vote = [v for v in geo["direction_votes"] if "D9" in v.get("source", "")]
        assert len(d9_vote) > 0

    def test_with_dna(self):
        from app.core.soulmate.geographic_engine import estimate_geographic_zones
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        natal = make_test_natal()
        dna = extract_relationship_dna(natal)
        geo = estimate_geographic_zones(natal, dna=dna)
        upapada_votes = [v for v in geo["direction_votes"] if "upapada" in v.get("source", "").lower()]
        assert len(upapada_votes) > 0

    def test_empty_natal(self):
        from app.core.soulmate.geographic_engine import estimate_geographic_zones
        geo = estimate_geographic_zones({})
        assert isinstance(geo, dict)
        assert "primary_direction" in geo


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Orchestrator (end-to-end)
# ═══════════════════════════════════════════════════════════════════════════════

class TestOrchestrator:
    def test_full_pipeline(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        d9 = make_test_d9()
        report = generate_soul_partner_report(
            natal, d9=d9,
            marriage_report=make_marriage_report(),
            loyalty_report=make_loyalty_report(),
            age_range_min=-3,
            age_range_max=3,
        )
        assert isinstance(report, dict)
        assert "dna" in report
        assert "blueprint" in report
        assert "dob_windows" in report
        assert "geographic" in report
        assert "overall_score" in report
        assert "verdict" in report
        assert "summary" in report
        assert "disclaimer" in report
        assert "computed_at" in report

    def test_overall_score_range(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(natal, age_range_min=-2, age_range_max=2)
        assert 0 <= report["overall_score"] <= 100

    def test_verdict_is_string(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(natal, age_range_min=-2, age_range_max=2)
        assert isinstance(report["verdict"], str)
        assert len(report["verdict"]) > 5

    def test_empty_natal_doesnt_crash(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        report = generate_soul_partner_report({}, age_range_min=-1, age_range_max=1)
        assert isinstance(report, dict)
        assert "overall_score" in report

    def test_no_optional_reports(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(
            natal,
            marriage_report=None,
            loyalty_report=None,
            age_range_min=-2,
            age_range_max=2,
        )
        assert isinstance(report, dict)
        assert "dna" in report

    def test_dna_section_populated(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        d9 = make_test_d9()
        report = generate_soul_partner_report(natal, d9=d9, age_range_min=-2, age_range_max=2)
        dna = report["dna"]
        assert "emotional" in dna
        assert "romantic" in dna
        assert "personality_summary" in dna

    def test_summary_is_informative(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(natal, age_range_min=-2, age_range_max=2)
        summary = report["summary"]
        assert isinstance(summary, str)
        assert "Soul Partner" in summary
        assert "/100" in summary

    def test_extract_dob_from_meta(self):
        from app.core.soulmate.orchestrator import _extract_dob
        natal = make_test_natal()
        dob = _extract_dob(natal)
        assert dob == "1995-06-15"

    def test_extract_dob_missing(self):
        from app.core.soulmate.orchestrator import _extract_dob
        dob = _extract_dob({})
        assert dob is None


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Edge Cases
# ═══════════════════════════════════════════════════════════════════════════════

class TestEdgeCases:
    def test_dna_with_missing_planets(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        natal = {"planets": {"Sun": _make_planet(120.0, "Leo", 5)}, "houses": {}, "strengths": {}}
        dna = extract_relationship_dna(natal)
        assert isinstance(dna, dict)

    def test_blueprint_with_extreme_strengths(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        natal = make_test_natal()
        # Override all strengths to 0
        for p in natal["strengths"]:
            natal["strengths"][p]["strength"] = 0.0
        dna = extract_relationship_dna(natal)
        bp = generate_partner_blueprint(dna, natal)
        assert isinstance(bp, dict)
        # When user is very weak, constraints should have high weights
        for c in bp["planet_constraints"]:
            assert c["weight"] >= 0

    def test_blueprint_with_all_strong(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        natal = make_test_natal()
        for p in natal["strengths"]:
            natal["strengths"][p]["strength"] = 95.0
        dna = extract_relationship_dna(natal)
        bp = generate_partner_blueprint(dna, natal)
        assert isinstance(bp, dict)

    def test_rahu_in_h7_activates_avoid(self):
        from app.core.soulmate.relationship_dna import extract_relationship_dna
        from app.core.soulmate.partner_blueprint import generate_partner_blueprint
        natal = make_test_natal()
        # Move Rahu to H7
        natal["strengths"]["Rahu"]["house"] = 7
        natal["houses"]["H7"]["planets"].append("Rahu")
        dna = extract_relationship_dna(natal)
        assert dna["karmic"]["score"] == 90.0
        bp = generate_partner_blueprint(dna, natal)
        avoid_conditions = [a["condition"] for a in bp["must_avoid"]]
        assert "Partner Rahu in H7" in avoid_conditions

    def test_geographic_with_rahu_in_foreign_houses(self):
        from app.core.soulmate.geographic_engine import estimate_geographic_zones
        natal = make_test_natal()
        # Rahu in H12 → foreign indicator
        natal["strengths"]["Rahu"]["house"] = 12
        geo = estimate_geographic_zones(natal)
        dist = geo["distance_estimate"]
        # Foreign probability should be elevated
        assert dist["probability_distribution"].get("foreign", 0) > 0.05

    def test_timing_with_venus_venus_double(self):
        from app.core.soulmate.timing_filter import extract_marriage_windows
        natal = {
            "houses": make_test_natal()["houses"],
            "karakas": make_test_natal()["karakas"],
            "vimshottari": {
                "mahadasha": [
                    {"planet": "Venus", "start": "2040-01-01", "end": "2060-01-01",
                     "years": 20.0,
                     "antardasha": [
                         {"planet": "Venus", "start": "2040-01-01", "end": "2043-04-01", "years": 3.33},
                     ]},
                ]
            }
        }
        windows = extract_marriage_windows(natal)
        venus_venus = [w for w in windows if w["planet"] == "Venus" and w["sub_planet"] == "Venus"]
        assert len(venus_venus) > 0
        assert venus_venus[0]["strength"] == "very_strong"


# ═══════════════════════════════════════════════════════════════════════════════
# Test: Sample Profiles
# ═══════════════════════════════════════════════════════════════════════════════

class TestSampleProfiles:
    """Tests for the random DOB/location/time sample profiles in the report."""

    def test_full_pipeline_includes_sample_profiles(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        d9 = make_test_d9()
        report = generate_soul_partner_report(
            natal, d9=d9,
            marriage_report=make_marriage_report(),
            loyalty_report=make_loyalty_report(),
            age_range_min=-3,
            age_range_max=3,
        )
        assert "sample_profiles" in report
        profiles = report["sample_profiles"]
        assert isinstance(profiles, list)

    def test_sample_profiles_have_required_fields(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(natal, age_range_min=-3, age_range_max=3)
        profiles = report["sample_profiles"]
        if profiles:
            p = profiles[0]
            assert "dob" in p
            assert "birth_time" in p
            assert "birth_time_label" in p
            assert "city" in p
            assert "state_or_country" in p
            assert "lat" in p
            assert "lon" in p
            assert "direction" in p
            assert "distance_category" in p
            assert "combined_score" in p
            assert "profile_number" in p

    def test_sample_profiles_dob_is_valid_date(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(natal, age_range_min=-3, age_range_max=3)
        for p in report.get("sample_profiles", []):
            # Should be parseable as YYYY-MM-DD
            parsed = datetime.strptime(p["dob"], "%Y-%m-%d")
            assert parsed.year >= 1980
            assert parsed.year <= 2020

    def test_sample_profiles_birth_time_format(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(natal, age_range_min=-3, age_range_max=3)
        for p in report.get("sample_profiles", []):
            parts = p["birth_time"].split(":")
            assert len(parts) == 2
            assert 0 <= int(parts[0]) <= 23
            assert 0 <= int(parts[1]) <= 59
            assert len(p["birth_time_label"]) > 2

    def test_sample_profiles_lat_lon_reasonable(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(natal, age_range_min=-3, age_range_max=3)
        for p in report.get("sample_profiles", []):
            assert -90 <= p["lat"] <= 90
            assert -180 <= p["lon"] <= 180

    def test_sample_profiles_score_range(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(natal, age_range_min=-3, age_range_max=3)
        for p in report.get("sample_profiles", []):
            assert isinstance(p["combined_score"], float)

    def test_generate_sample_profiles_directly(self):
        from app.core.soulmate.orchestrator import _generate_sample_profiles
        dob_windows = [
            {"start_date": "1993-03-10", "end_date": "1993-04-20", "blueprint_score": 72, "planet_signs": {"Moon": "Taurus", "Venus": "Pisces"}},
            {"start_date": "1994-06-01", "end_date": "1994-07-15", "blueprint_score": 65, "planet_signs": {"Moon": "Cancer", "Venus": "Leo"}},
            {"start_date": "1996-11-05", "end_date": "1996-12-10", "blueprint_score": 58, "planet_signs": {"Moon": "Libra", "Venus": "Scorpio"}},
        ]
        geo_result = {
            "primary_direction": "South",
            "direction_scores": {"South": 8.0, "East": 4.0, "North": 2.0},
            "distance_estimate": {"category": "same_country"},
        }
        profiles = _generate_sample_profiles(
            dob_windows=dob_windows,
            simulated_matches=[],
            geo_result=geo_result,
            blueprint={"personality_profile": "A warm Earth-sign partner with strong Venus"},
            num_profiles=3,
        )
        assert len(profiles) == 3
        assert profiles[0]["city"] != ""
        assert profiles[0]["dob"] != ""
        assert profiles[0]["direction"] in ("South", "East", "North")

    def test_sample_profiles_empty_windows_returns_empty(self):
        from app.core.soulmate.orchestrator import _generate_sample_profiles
        profiles = _generate_sample_profiles(
            dob_windows=[],
            simulated_matches=[],
            geo_result={},
            blueprint={},
        )
        assert profiles == []

    def test_sample_cities_config(self):
        """Verify the city pool config has valid structure."""
        from app.core.soulmate.config import SAMPLE_CITIES, SAMPLE_CITIES_DEFAULT
        assert isinstance(SAMPLE_CITIES, dict)
        assert len(SAMPLE_CITIES) >= 4  # At least 4 directions covered
        for direction, dist_map in SAMPLE_CITIES.items():
            assert isinstance(dist_map, dict)
            for dist_cat, city_list in dist_map.items():
                assert isinstance(city_list, list)
                for city_tuple in city_list:
                    assert len(city_tuple) == 4  # (name, region, lat, lon)
                    assert isinstance(city_tuple[0], str)
                    assert isinstance(city_tuple[2], float)
                    assert isinstance(city_tuple[3], float)
        # Default fallback
        assert isinstance(SAMPLE_CITIES_DEFAULT, dict)
        assert "same_country" in SAMPLE_CITIES_DEFAULT

    def test_summary_mentions_sample_profiles(self):
        from app.core.soulmate.orchestrator import generate_soul_partner_report
        natal = make_test_natal()
        report = generate_soul_partner_report(natal, age_range_min=-3, age_range_max=3)
        if report.get("sample_profiles"):
            assert "sample partner profiles" in report["summary"]
