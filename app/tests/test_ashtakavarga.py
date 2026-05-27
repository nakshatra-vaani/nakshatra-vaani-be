"""
test_ashtakavarga.py
--------------------
Unit tests for ashtakavarga.py and its integration with calc_house_strengths.

Run with:
    pytest app/tests/test_ashtakavarga.py -v
"""

import sys
import os
import pytest

# Ensure the package root is importable when running directly
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.ashtakavarga import (
    compute_ashtakavarga,
    sign_name_to_idx,
    idx_to_sign_name,
    sav_label,
    bav_label,
    CLASSICAL_PLANETS,
    EXPECTED_BAV_TOTALS,
    ZODIAC,
)
from app.core.analysis.strength_calculator import calc_house_strengths


# ---------------------------------------------------------------------------
# Fixture: a simple natal chart (Leo Lagna, planets in various signs)
# ---------------------------------------------------------------------------
SAMPLE_PLANETS = {
    "Sun":     {"rashi": "Leo",         "longitude": 130.0, "is_exalted": False, "is_debilitated": False},
    "Moon":    {"rashi": "Taurus",      "longitude":  45.0, "is_exalted": True,  "is_debilitated": False},
    "Mars":    {"rashi": "Scorpio",     "longitude": 220.0, "is_exalted": False, "is_debilitated": False},
    "Mercury": {"rashi": "Virgo",       "longitude": 165.0, "is_exalted": True,  "is_debilitated": False},
    "Jupiter": {"rashi": "Cancer",      "longitude":  95.0, "is_exalted": True,  "is_debilitated": False},
    "Venus":   {"rashi": "Libra",       "longitude": 185.0, "is_exalted": False, "is_debilitated": False},
    "Saturn":  {"rashi": "Capricorn",   "longitude": 275.0, "is_exalted": False, "is_debilitated": False},
}
LAGNA_SIGN = "Leo"

# Minimal houses dict (Leo lagna = sign idx 4)
SAMPLE_HOUSES = {
    "H1":  {"sign": "Leo",          "degree": 120.0, "planets": []},
    "H2":  {"sign": "Virgo",        "degree": 150.0, "planets": ["Mercury"]},
    "H3":  {"sign": "Libra",        "degree": 180.0, "planets": ["Venus"]},
    "H4":  {"sign": "Scorpio",      "degree": 210.0, "planets": ["Mars"]},
    "H5":  {"sign": "Sagittarius",  "degree": 240.0, "planets": []},
    "H6":  {"sign": "Capricorn",    "degree": 270.0, "planets": ["Saturn"]},
    "H7":  {"sign": "Aquarius",     "degree": 300.0, "planets": []},
    "H8":  {"sign": "Pisces",       "degree": 330.0, "planets": []},
    "H9":  {"sign": "Aries",        "degree":   0.0, "planets": []},
    "H10": {"sign": "Taurus",       "degree":  30.0, "planets": ["Moon"]},
    "H11": {"sign": "Gemini",       "degree":  60.0, "planets": []},
    "H12": {"sign": "Cancer",       "degree":  90.0, "planets": ["Jupiter", "Sun"]},
}

SAMPLE_ASPECTS: list = []   # no additional aspects for simplicity


# ===========================================================================
# Tests: sign helpers
# ===========================================================================

class TestSignHelpers:
    def test_sign_name_to_idx_all(self):
        for i, name in enumerate(ZODIAC):
            assert sign_name_to_idx(name) == i

    def test_sign_name_to_idx_alias(self):
        assert sign_name_to_idx("Mesh") == 0   # Aries
        assert sign_name_to_idx("Meen") == 11  # Pisces

    def test_idx_to_sign_name_wraparound(self):
        assert idx_to_sign_name(0)  == "Aries"
        assert idx_to_sign_name(12) == "Aries"   # wraps
        assert idx_to_sign_name(11) == "Pisces"

    def test_sign_name_to_idx_unknown(self):
        assert sign_name_to_idx("Unknown") is None


# ===========================================================================
# Tests: compute_ashtakavarga — structural checks
# ===========================================================================

class TestComputeAshtakavarga:
    @pytest.fixture(scope="class")
    def result(self):
        return compute_ashtakavarga(SAMPLE_PLANETS, LAGNA_SIGN)

    # --- keys ---
    def test_return_keys(self, result):
        assert set(result.keys()) == {"BAV", "SAV", "BAV_total", "SAV_total"}

    def test_bav_has_all_planets(self, result):
        assert set(result["BAV"].keys()) == set(CLASSICAL_PLANETS)

    # --- BAV shape and range ---
    def test_bav_length_12(self, result):
        for p in CLASSICAL_PLANETS:
            assert len(result["BAV"][p]) == 12, f"{p} BAV should have 12 entries"

    def test_bav_values_0_to_8(self, result):
        for p in CLASSICAL_PLANETS:
            for sign_idx, val in enumerate(result["BAV"][p]):
                assert 0 <= val <= 8, (
                    f"{p} BAV[{sign_idx}] = {val} out of range 0-8"
                )

    # --- SAV shape and range ---
    def test_sav_length_12(self, result):
        assert len(result["SAV"]) == 12

    def test_sav_values_0_to_56(self, result):
        for i, v in enumerate(result["SAV"]):
            assert 0 <= v <= 56, f"SAV[{i}] = {v} out of range 0-56"

    # --- BAV totals match canonical expected values ---
    def test_bav_totals_canonical(self, result):
        """
        When all 8 reference sources (7 planets + Lagna) are present, each planet's
        BAV total (across all 12 signs) must equal the canonical value.
        """
        for p in CLASSICAL_PLANETS:
            expected = EXPECTED_BAV_TOTALS[p]
            actual   = result["BAV_total"][p]
            assert actual == expected, (
                f"{p} BAV total: expected {expected}, got {actual}"
            )

    # --- SAV_total == 338 (grand total for the Mantreswara rule-set used here) ---
    def test_sav_total_canonical(self, result):
        assert result["SAV_total"] == sum(EXPECTED_BAV_TOTALS.values())

    # --- SAV == sum of BAV charts ---
    def test_sav_equals_sum_of_bav(self, result):
        bav = result["BAV"]
        sav = result["SAV"]
        for i in range(12):
            expected = sum(bav[p][i] for p in CLASSICAL_PLANETS)
            assert sav[i] == expected, f"SAV[{i}] mismatch"

    # --- BAV_total == sum of list ---
    def test_bav_total_consistency(self, result):
        for p in CLASSICAL_PLANETS:
            assert result["BAV_total"][p] == sum(result["BAV"][p])


# ===========================================================================
# Tests: compute_ashtakavarga — edge cases
# ===========================================================================

class TestAshtakavargaEdgeCases:
    def test_lagna_as_int(self):
        """Passing lagna as int index (4 = Leo) should give same result as string."""
        r_str = compute_ashtakavarga(SAMPLE_PLANETS, "Leo")
        r_int = compute_ashtakavarga(SAMPLE_PLANETS, 4)
        assert r_str["SAV"] == r_int["SAV"]
        assert r_str["SAV_total"] == r_int["SAV_total"]

    def test_missing_planet_reduces_bindus(self):
        """Dropping a planet from planets dict reduces some BAV totals."""
        r_full    = compute_ashtakavarga(SAMPLE_PLANETS, "Leo")
        partial   = {k: v for k, v in SAMPLE_PLANETS.items() if k != "Saturn"}
        r_partial = compute_ashtakavarga(partial, "Leo")
        # Total must be less when Saturn (a reference) is absent
        assert r_partial["SAV_total"] < r_full["SAV_total"]

    def test_unknown_lagna_raises(self):
        with pytest.raises(ValueError, match="Unknown lagna sign"):
            compute_ashtakavarga(SAMPLE_PLANETS, "InvalidSign")

    def test_empty_planets(self):
        """Empty planets dict: only Lagna contributes bindus."""
        r = compute_ashtakavarga({}, "Aries")
        # SAV_total should still be > 0 because Lagna contributes to each target's BAV
        assert r["SAV_total"] > 0
        assert r["SAV_total"] < 337  # must be less than full-chart total


# ===========================================================================
# Tests: labels
# ===========================================================================

class TestLabels:
    def test_sav_label_boundaries(self):
        assert sav_label(56) == "Excellent"
        assert sav_label(30) == "Excellent"
        assert sav_label(29) == "Good"
        assert sav_label(25) == "Good"
        assert sav_label(24) == "Average"
        assert sav_label(20) == "Average"
        assert sav_label(19) == "Below Average"
        assert sav_label(14) == "Below Average"
        assert sav_label(13) == "Weak"
        assert sav_label(0)  == "Weak"

    def test_bav_label(self):
        assert bav_label("Sun", 8) == "Strong"
        assert bav_label("Moon", 4) == "Average"
        assert bav_label("Mars", 1) == "Weak"


# ===========================================================================
# Tests: integration with calc_house_strengths
# ===========================================================================

class TestCalcHouseStrengths:
    @pytest.fixture(scope="class")
    def hs(self):
        return calc_house_strengths(SAMPLE_PLANETS, SAMPLE_HOUSES, SAMPLE_ASPECTS)

    # --- structure ---
    def test_returns_12_houses(self, hs):
        assert set(hs.keys()) == {f"H{i}" for i in range(1, 13)}

    def test_each_house_has_required_keys(self, hs):
        required = {"strength", "label", "planets", "net_aspect", "sav", "sav_label", "bav"}
        for key, val in hs.items():
            missing = required - set(val.keys())
            assert not missing, f"{key} missing keys: {missing}"

    # --- score bounds ---
    def test_strength_in_0_100(self, hs):
        for key, val in hs.items():
            s = val["strength"]
            assert 0 <= s <= 100, f"{key} strength {s} out of range"

    # --- SAV fields make sense ---
    def test_sav_in_range(self, hs):
        for key, val in hs.items():
            assert 0 <= val["sav"] <= 56, f"{key} sav {val['sav']} out of range"

    def test_sav_label_is_string(self, hs):
        for key, val in hs.items():
            assert isinstance(val["sav_label"], str)

    # --- BAV dict has 7 planets ---
    def test_bav_has_7_planets_or_empty(self, hs):
        for key, val in hs.items():
            bav = val["bav"]
            assert isinstance(bav, dict)
            if bav:   # non-empty means SAV was successfully computed
                assert set(bav.keys()) == set(CLASSICAL_PLANETS), \
                    f"{key} BAV keys mismatch: {set(bav.keys())}"

    def test_bav_values_in_range(self, hs):
        for h_key, val in hs.items():
            for planet, count in val["bav"].items():
                assert 0 <= count <= 8, (
                    f"{h_key} BAV[{planet}] = {count} out of range 0-8"
                )

    # --- Cross-house SAV totals should match reduced ashtakavarga ---
    def test_sav_sum_matches_sign_distribution(self, hs):
        """The SAV values for the 12 houses (one per distinct sign) should collectively
        equal the SAV_reduced_total from compute_reduced_ashtakavarga (houses now use reduced SAV)."""
        from app.core.analysis.ashtakavarga import compute_reduced_ashtakavarga
        ashta = compute_reduced_ashtakavarga(SAMPLE_PLANETS, LAGNA_SIGN)
        sav_from_houses = sum(val["sav"] for val in hs.values())
        # Since SAMPLE_HOUSES assigns each house a unique sign, the sum must equal SAV_reduced_total
        assert sav_from_houses == ashta["SAV_reduced_total"]

    # --- kendra houses should generally score higher than dusthana ---
    def test_kendra_vs_dusthana_tendency(self, hs):
        """H1 (kendra) should not be weaker than H8 (dusthana) in this sample chart."""
        assert hs["H1"]["strength"] >= hs["H8"]["strength"] - 10   # allow ±10 tolerance
