"""
Tests for app.core.services.helpers.chart_utils

All tests use minimal synthetic natal/planets dicts — no DB, no ephemeris,
no external dependencies.
"""

import pytest
from app.core.services.helpers.chart_utils import (
    safe_get,
    norm,
    get_planet_house,
    get_planets_in_house,
    is_combust,
    get_received_aspects,
    get_h7_drishti_raw,
    get_h7_incoming_planets,
    get_planets_in_h6_h8,
    COMBUST_ORBS,
)


# ---------------------------------------------------------------------------
# safe_get
# ---------------------------------------------------------------------------

class TestSafeGet:
    def test_single_key_hit(self):
        d = {"a": 1}
        assert safe_get(d, "a") == 1

    def test_nested_key_hit(self):
        d = {"a": {"b": {"c": 42}}}
        assert safe_get(d, "a", "b", "c") == 42

    def test_missing_key_returns_default(self):
        d = {"a": 1}
        assert safe_get(d, "b") is None
        assert safe_get(d, "b", default="x") == "x"

    def test_partial_path_missing(self):
        d = {"a": {"b": 1}}
        assert safe_get(d, "a", "c") is None

    def test_none_value_returns_default(self):
        d = {"a": None}
        assert safe_get(d, "a", default="fallback") == "fallback"

    def test_not_dict_returns_default(self):
        assert safe_get("not_a_dict", "key") is None
        assert safe_get(None, "key", default=0) == 0

    def test_false_value_not_swallowed(self):
        # False is a valid value — should be returned, not replaced by default
        d = {"a": {"b": False}}
        # safe_get sees b=False, then val is False which is not None, so cur=False.
        # Next key access would fail but there are no more keys, so returns False.
        assert safe_get(d, "a", "b", default=True) is False


# ---------------------------------------------------------------------------
# norm
# ---------------------------------------------------------------------------

class TestNorm:
    def test_midpoint(self):
        assert norm(50.0, 0.0, 100.0) == pytest.approx(50.0)

    def test_minimum_clamp(self):
        assert norm(-10.0, 0.0, 100.0) == pytest.approx(0.0)

    def test_maximum_clamp(self):
        assert norm(150.0, 0.0, 100.0) == pytest.approx(100.0)

    def test_none_returns_zero(self):
        assert norm(None) == pytest.approx(0.0)

    def test_non_numeric_returns_zero(self):
        assert norm("bad") == pytest.approx(0.0)  # type: ignore[arg-type]

    def test_lo_equals_hi_returns_clamped(self):
        # When hi == lo, returns val as-is (clamped between lo and hi)
        assert norm(50.0, 50.0, 50.0) == pytest.approx(50.0)

    def test_custom_range(self):
        # val=6, lo=0, hi=12 → (6-0)/(12-0)*100 = 50
        assert norm(6.0, 0.0, 12.0) == pytest.approx(50.0)


# ---------------------------------------------------------------------------
# get_planet_house
# ---------------------------------------------------------------------------

_HOUSES_VENUS_H7 = {
    "H1": {"sign": "Aries",  "planets": ["Mars"]},
    "H7": {"sign": "Libra",  "planets": ["Venus", "Jupiter"]},
    "H10": {"sign": "Capricorn", "planets": []},
}

_HS_SATURN_H4 = {
    "H4": {"strength": 60, "planets": ["Saturn"]},
    "H10": {"strength": 72, "planets": []},
}


class TestGetPlanetHouse:
    def test_found_in_houses(self):
        assert get_planet_house("Venus", _HOUSES_VENUS_H7, {}) == 7

    def test_found_in_house_strengths_fallback(self):
        assert get_planet_house("Saturn", {}, _HS_SATURN_H4) == 4

    def test_houses_preferred_over_hs(self):
        # Venus in houses.H7 AND house_strengths.H3 — houses should win
        hs = {"H3": {"planets": ["Venus"]}}
        assert get_planet_house("Venus", _HOUSES_VENUS_H7, hs) == 7

    def test_not_found_returns_none(self):
        assert get_planet_house("Rahu", {}, {}) is None

    def test_empty_planet_list(self):
        houses = {"H1": {"planets": []}}
        assert get_planet_house("Sun", houses, {}) is None


# ---------------------------------------------------------------------------
# get_planets_in_house
# ---------------------------------------------------------------------------

class TestGetPlanetsInHouse:
    def test_returns_planets(self):
        assert get_planets_in_house(7, _HOUSES_VENUS_H7) == ["Venus", "Jupiter"]

    def test_empty_house(self):
        assert get_planets_in_house(10, _HOUSES_VENUS_H7) == []

    def test_missing_house_key(self):
        assert get_planets_in_house(5, _HOUSES_VENUS_H7) == []

    def test_empty_houses_dict(self):
        assert get_planets_in_house(1, {}) == []


# ---------------------------------------------------------------------------
# is_combust
# ---------------------------------------------------------------------------

_PLANETS_VENUS_COMBUST_FLAG = {
    "Venus": {"longitude": 45.0, "is_combust": True},
    "Sun":   {"longitude": 40.0},
}

_PLANETS_VENUS_NOT_COMBUST_FLAG = {
    "Venus": {"longitude": 45.0, "is_combust": False},
    "Sun":   {"longitude": 40.0},
}

_PLANETS_VENUS_COMPUTED_COMBUST = {
    # Venus orb = 10 deg; Sun at 40, Venus at 47 → diff=7 ≤ 10 → combust
    "Venus": {"longitude": 47.0},
    "Sun":   {"longitude": 40.0},
}

_PLANETS_VENUS_COMPUTED_NOT_COMBUST = {
    # Sun at 40, Venus at 60 → diff=20 > 10 → not combust
    "Venus": {"longitude": 60.0},
    "Sun":   {"longitude": 40.0},
}


class TestIsCombust:
    def test_stored_flag_true(self):
        assert is_combust("Venus", _PLANETS_VENUS_COMBUST_FLAG) is True

    def test_stored_flag_false(self):
        assert is_combust("Venus", _PLANETS_VENUS_NOT_COMBUST_FLAG) is False

    def test_computed_within_orb(self):
        assert is_combust("Venus", _PLANETS_VENUS_COMPUTED_COMBUST) is True

    def test_computed_outside_orb(self):
        assert is_combust("Venus", _PLANETS_VENUS_COMPUTED_NOT_COMBUST) is False

    def test_sun_never_combust(self):
        planets = {"Sun": {"longitude": 50.0}}
        assert is_combust("Sun", planets) is False

    def test_rahu_not_in_orbs_returns_false(self):
        # Rahu has no combust orb → always False
        planets = {"Rahu": {"longitude": 50.0}, "Sun": {"longitude": 50.5}}
        assert is_combust("Rahu", planets) is False

    def test_wrap_around_360(self):
        # Sun at 5, Mars at 355 → diff = 350 → min(350, 10) = 10 ≤ 17 → combust
        planets = {"Mars": {"longitude": 355.0}, "Sun": {"longitude": 5.0}}
        assert is_combust("Mars", planets) is True


# ---------------------------------------------------------------------------
# get_received_aspects
# ---------------------------------------------------------------------------

_PLANETS_RECEIVED = {
    "Venus": {
        "drishti_received": [
            {"from_planet": "Saturn", "from_house": 10},
            {"from": "Jupiter"},
            "Mars",
        ]
    }
}


class TestGetReceivedAspects:
    def test_mixed_entries(self):
        result = get_received_aspects("Venus", _PLANETS_RECEIVED)
        assert "Saturn" in result
        assert "Jupiter" in result
        assert "Mars" in result

    def test_empty_returns_empty(self):
        assert get_received_aspects("Venus", {"Venus": {}}) == []

    def test_missing_planet_returns_empty(self):
        assert get_received_aspects("Rahu", _PLANETS_RECEIVED) == []


# ---------------------------------------------------------------------------
# get_h7_drishti_raw / get_h7_incoming_planets
# ---------------------------------------------------------------------------

_NATAL_H7_IN_HS = {
    "house_strengths": {
        "H7": {
            "strength": 70,
            "drishti_incoming": [
                {"from_planet": "Saturn", "from_house": 10},
                {"from": "Jupiter",       "from_house": 4},
            ],
        }
    }
}

_NATAL_H7_IN_HOUSES = {
    "houses": {
        "H7": {
            "sign": "Libra",
            "drishti_incoming": [
                "Mars",
                {"from_planet": "Sun"},
            ],
        }
    }
}

_NATAL_NO_H7 = {
    "house_strengths": {},
    "houses": {},
}


class TestGetH7DrishtiRaw:
    def test_reads_from_house_strengths(self):
        raw = get_h7_drishti_raw(_NATAL_H7_IN_HS)
        assert len(raw) == 2
        assert raw[0]["from_planet"] == "Saturn"

    def test_falls_back_to_houses(self):
        raw = get_h7_drishti_raw(_NATAL_H7_IN_HOUSES)
        assert len(raw) == 2

    def test_empty_when_no_h7(self):
        assert get_h7_drishti_raw(_NATAL_NO_H7) == []

    def test_prefers_house_strengths(self):
        # Both present — house_strengths should win (Saturn, Jupiter expected)
        natal = {**_NATAL_H7_IN_HS, **_NATAL_H7_IN_HOUSES}
        names = get_h7_incoming_planets(natal)
        assert "Saturn" in names and "Jupiter" in names
        assert "Mars" not in names  # from houses, not used


class TestGetH7IncomingPlanets:
    def test_extracts_planet_names_from_hs(self):
        result = get_h7_incoming_planets(_NATAL_H7_IN_HS)
        assert set(result) == {"Saturn", "Jupiter"}

    def test_extracts_string_entries(self):
        result = get_h7_incoming_planets(_NATAL_H7_IN_HOUSES)
        assert "Mars" in result
        assert "Sun" in result

    def test_empty_when_no_h7(self):
        assert get_h7_incoming_planets(_NATAL_NO_H7) == []


# ---------------------------------------------------------------------------
# get_planets_in_h6_h8
# ---------------------------------------------------------------------------

_HOUSES_KARTARI = {
    "H6": {"planets": ["Mars", "Saturn"]},
    "H7": {"planets": []},
    "H8": {"planets": ["Rahu"]},
}


class TestGetPlanetsInH6H8:
    def test_returns_correct_sets(self):
        h6, h8 = get_planets_in_h6_h8(_HOUSES_KARTARI)
        assert h6 == {"Mars", "Saturn"}
        assert h8 == {"Rahu"}

    def test_empty_houses(self):
        h6, h8 = get_planets_in_h6_h8({})
        assert h6 == set()
        assert h8 == set()

    def test_missing_h6_or_h8(self):
        h6, h8 = get_planets_in_h6_h8({"H6": {"planets": ["Venus"]}})
        assert h6 == {"Venus"}
        assert h8 == set()


# ---------------------------------------------------------------------------
# COMBUST_ORBS constant sanity check
# ---------------------------------------------------------------------------

class TestCombustOrbs:
    def test_all_expected_planets_present(self):
        expected = {"Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"}
        assert expected.issubset(set(COMBUST_ORBS.keys()))

    def test_orb_values_are_positive(self):
        for planet, orb in COMBUST_ORBS.items():
            assert orb > 0, f"{planet} orb should be positive"
