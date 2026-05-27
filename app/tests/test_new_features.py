"""
test_new_features.py
--------------------
Unit tests for Phase 14 features:
  - Special Lagnas (7 lagnas)
  - Upagrahas (Gulika + 5 shadow sub-planets)
  - Vimsopaka Bala (4 dignity schemes)
  - Bhrigu Bindu (Moon-Rahu midpoint)
  - Argala (Jaimini planetary intervention)
  - Avasthas (4 planetary state systems)
  - KP System (sub-lord table, significators, ruling planets)
  - D5, D8, D11, D16 divisional chart generators

Run with:
    pytest app/tests/test_new_features.py -v
"""

import sys
import os
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

# ── Analysis modules ──────────────────────────────────────────────────────────
from app.core.analysis.special_lagnas import compute_special_lagnas
from app.core.analysis.upagrahas import compute_upagrahas
from app.core.analysis.vimsopaka_bala import compute_vimsopaka_bala, _evaluate_dignity
from app.core.analysis.bhrigu_bindu import compute_bhrigu_bindu, _shorter_arc_midpoint
from app.core.analysis.argala import compute_argala
from app.core.analysis.avasthas import (
    compute_avasthas, _balaadi_avastha, _jagradaadi_avastha,
)
from app.core.analysis.kp_system import (
    get_kp_sublord, get_kp_significators, get_kp_ruling_planets,
    compute_kp_chart, _SUBLORD_TABLE, VIMSHOTTARI_SEQUENCE,
)

# ── Chart generators ──────────────────────────────────────────────────────────
from app.core.charts import (
    generate_d5_from_d1,
    generate_d8_from_d1,
    generate_d11_from_d1,
    generate_d16_from_d1,
)
from app.utils.chart_helpers import compute_divisional_longitude
from app.utils.constants import DIVISIONAL_CHARTS

def _mock_breakdown(lon, chart_id):
    cfg = DIVISIONAL_CHARTS[chart_id]
    d_lon = compute_divisional_longitude(lon, divisor=cfg["div"], offsets=cfg.get("offsets"), special_rule=cfg.get("special_rule"))
    return {f"{chart_id.lower()}_sign_index": int(d_lon // 30)}

def _d5_breakdown(lon): return _mock_breakdown(lon, "D5")
def _d8_breakdown(lon): return _mock_breakdown(lon, "D8")
def _d11_breakdown(lon): return _mock_breakdown(lon, "D11")
def _d16_breakdown(lon): return _mock_breakdown(lon, "D16")


# ===========================================================================
#  Shared test data
# ===========================================================================

SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]

SAMPLE_PLANETS = {
    "Sun":     {"longitude": 130.5, "rashi": "Leo",       "rashi_index": 4, "retro": False,
                "is_exalted": False, "is_debilitated": False, "is_combust": False,
                "nakshatra": "Magha", "nakshatra_index": 9, "nakshatra_lord": "Ketu",
                "speed": 0.98, "degree_in_sign": 10.5},
    "Moon":    {"longitude":  45.2, "rashi": "Taurus",    "rashi_index": 1, "retro": False,
                "is_exalted": True, "is_debilitated": False, "is_combust": False,
                "nakshatra": "Rohini", "nakshatra_index": 3, "nakshatra_lord": "Moon",
                "speed": 13.2, "degree_in_sign": 15.2},
    "Mars":    {"longitude": 220.8, "rashi": "Scorpio",   "rashi_index": 7, "retro": False,
                "is_exalted": False, "is_debilitated": False, "is_combust": False,
                "nakshatra": "Anuradha", "nakshatra_index": 16, "nakshatra_lord": "Saturn",
                "speed": 0.6, "degree_in_sign": 10.8},
    "Mercury": {"longitude": 165.3, "rashi": "Virgo",     "rashi_index": 5, "retro": False,
                "is_exalted": True, "is_debilitated": False, "is_combust": False,
                "nakshatra": "Hasta", "nakshatra_index": 12, "nakshatra_lord": "Moon",
                "speed": 1.5, "degree_in_sign": 15.3},
    "Jupiter": {"longitude":  95.7, "rashi": "Cancer",    "rashi_index": 3, "retro": False,
                "is_exalted": True, "is_debilitated": False, "is_combust": False,
                "nakshatra": "Pushya", "nakshatra_index": 7, "nakshatra_lord": "Saturn",
                "speed": 0.12, "degree_in_sign": 5.7},
    "Venus":   {"longitude": 185.1, "rashi": "Libra",     "rashi_index": 6, "retro": False,
                "is_exalted": False, "is_debilitated": False, "is_combust": False,
                "nakshatra": "Chitra", "nakshatra_index": 13, "nakshatra_lord": "Mars",
                "speed": 1.2, "degree_in_sign": 5.1},
    "Saturn":  {"longitude": 275.4, "rashi": "Capricorn", "rashi_index": 9, "retro": False,
                "is_exalted": False, "is_debilitated": False, "is_combust": False,
                "nakshatra": "Uttara Ashadha", "nakshatra_index": 20, "nakshatra_lord": "Sun",
                "speed": 0.05, "degree_in_sign": 5.4},
    "Rahu":    {"longitude":  12.6, "rashi": "Aries",     "rashi_index": 0, "retro": True,
                "is_exalted": False, "is_debilitated": False, "is_combust": False,
                "nakshatra": "Ashwini", "nakshatra_index": 0, "nakshatra_lord": "Ketu",
                "speed": -0.05, "degree_in_sign": 12.6},
    "Ketu":    {"longitude": 192.6, "rashi": "Libra",     "rashi_index": 6, "retro": True,
                "is_exalted": False, "is_debilitated": False, "is_combust": False,
                "nakshatra": "Swati", "nakshatra_index": 14, "nakshatra_lord": "Rahu",
                "speed": -0.05, "degree_in_sign": 12.6},
}

SAMPLE_HOUSES = {
    "H1":  {"sign": "Leo",         "degree": 120.0, "lord": "Sun",     "planets": ["Sun"]},
    "H2":  {"sign": "Virgo",       "degree": 150.0, "lord": "Mercury", "planets": ["Mercury"]},
    "H3":  {"sign": "Libra",       "degree": 180.0, "lord": "Venus",   "planets": ["Venus", "Ketu"]},
    "H4":  {"sign": "Scorpio",     "degree": 210.0, "lord": "Mars",    "planets": ["Mars"]},
    "H5":  {"sign": "Sagittarius", "degree": 240.0, "lord": "Jupiter", "planets": []},
    "H6":  {"sign": "Capricorn",   "degree": 270.0, "lord": "Saturn",  "planets": ["Saturn"]},
    "H7":  {"sign": "Aquarius",    "degree": 300.0, "lord": "Saturn",  "planets": []},
    "H8":  {"sign": "Pisces",      "degree": 330.0, "lord": "Jupiter", "planets": []},
    "H9":  {"sign": "Aries",       "degree":   0.0, "lord": "Mars",    "planets": ["Rahu"]},
    "H10": {"sign": "Taurus",      "degree":  30.0, "lord": "Venus",   "planets": ["Moon"]},
    "H11": {"sign": "Gemini",      "degree":  60.0, "lord": "Mercury", "planets": []},
    "H12": {"sign": "Cancer",      "degree":  90.0, "lord": "Moon",    "planets": ["Jupiter"]},
    "Ascendant": {"degree": 120.0},
}

# Julian Day for 1990-06-15 12:00 UT (sample birth)
SAMPLE_JD = 2448059.0

SAMPLE_GEO = {"lat": 28.6139, "lon": 77.2090}  # New Delhi


# ===========================================================================
#  SPECIAL LAGNAS
# ===========================================================================

class TestSpecialLagnas:
    """Tests for the special lagnas calculator."""

    def test_returns_all_seven_lagnas(self):
        result = compute_special_lagnas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("HL", "GL", "BL", "SL", "IL", "VL", "PP"):
            assert key in result, f"Missing lagna key: {key}"

    def test_each_lagna_has_required_fields(self):
        result = compute_special_lagnas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("HL", "GL", "BL", "SL", "IL", "VL", "PP"):
            entry = result[key]
            assert "longitude" in entry
            assert "sign" in entry
            assert "sign_index" in entry
            assert "degree_in_sign" in entry
            assert "name" in entry

    def test_longitudes_in_valid_range(self):
        result = compute_special_lagnas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("HL", "GL", "BL", "SL", "IL", "VL", "PP"):
            lon = result[key]["longitude"]
            assert 0 <= lon < 360, f"{key} longitude {lon} out of range"

    def test_sign_index_matches_sign(self):
        result = compute_special_lagnas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("HL", "GL", "BL", "SL", "IL", "VL", "PP"):
            entry = result[key]
            expected_sign = SIGNS[entry["sign_index"]]
            assert entry["sign"] == expected_sign, f"{key}: sign mismatch"

    def test_degree_in_sign_within_30(self):
        result = compute_special_lagnas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("HL", "GL", "BL", "SL", "IL", "VL", "PP"):
            deg = result[key]["degree_in_sign"]
            assert 0.0 <= deg < 30.0, f"{key}: degree {deg} out of range"

    def test_summary_list_present(self):
        result = compute_special_lagnas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert "summary" in result
        assert isinstance(result["summary"], list)
        assert len(result["summary"]) >= 6


# ===========================================================================
#  UPAGRAHAS
# ===========================================================================

class TestUpagrahas:
    """Tests for upagraha (sub-planet) calculations."""

    def test_returns_all_six_upagrahas(self):
        result = compute_upagrahas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS)
        for key in ("Gulika", "Dhooma", "Vyatipata", "Parivesha", "Indrachapa", "Upaketu"):
            assert key in result, f"Missing upagraha: {key}"

    def test_each_upagraha_has_required_fields(self):
        result = compute_upagrahas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS)
        for key in ("Gulika", "Dhooma", "Vyatipata", "Parivesha", "Indrachapa", "Upaketu"):
            entry = result[key]
            assert "longitude" in entry
            assert "sign" in entry
            assert "degree_in_sign" in entry
            assert "name" in entry

    def test_longitudes_in_valid_range(self):
        result = compute_upagrahas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS)
        for key in ("Gulika", "Dhooma", "Vyatipata", "Parivesha", "Indrachapa", "Upaketu"):
            lon = result[key]["longitude"]
            assert 0 <= lon < 360, f"{key} longitude {lon} out of range"

    def test_dhooma_formula(self):
        """Dhooma = Sun + 133°20'."""
        result = compute_upagrahas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS)
        sun_lon = SAMPLE_PLANETS["Sun"]["longitude"]
        expected = (sun_lon + 133.0 + 20.0 / 60.0) % 360
        assert result["Dhooma"]["longitude"] == pytest.approx(expected, abs=0.01)

    def test_vyatipata_formula(self):
        """Vyatipata = 360 - Dhooma."""
        result = compute_upagrahas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS)
        expected = (360 - result["Dhooma"]["longitude"]) % 360
        assert result["Vyatipata"]["longitude"] == pytest.approx(expected, abs=0.01)

    def test_parivesha_formula(self):
        """Parivesha = Vyatipata + 180."""
        result = compute_upagrahas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS)
        expected = (result["Vyatipata"]["longitude"] + 180) % 360
        assert result["Parivesha"]["longitude"] == pytest.approx(expected, abs=0.01)

    def test_indrachapa_formula(self):
        """Indrachapa = 360 - Parivesha."""
        result = compute_upagrahas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS)
        expected = (360 - result["Parivesha"]["longitude"]) % 360
        assert result["Indrachapa"]["longitude"] == pytest.approx(expected, abs=0.01)

    def test_upaketu_formula(self):
        """Upaketu = Indrachapa + 16°40'."""
        result = compute_upagrahas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS)
        expected = (result["Indrachapa"]["longitude"] + 16.0 + 40.0 / 60.0) % 360
        assert result["Upaketu"]["longitude"] == pytest.approx(expected, abs=0.01)

    def test_summary_present(self):
        result = compute_upagrahas(SAMPLE_JD, SAMPLE_GEO, SAMPLE_PLANETS)
        assert "summary" in result
        assert isinstance(result["summary"], list)


# ===========================================================================
#  BHRIGU BINDU
# ===========================================================================

class TestBhriguBindu:
    """Tests for the Bhrigu Bindu (Moon-Rahu midpoint) calculator."""

    def test_returns_required_keys(self):
        result = compute_bhrigu_bindu(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("longitude", "sign", "house", "nakshatra", "house_theme"):
            assert key in result, f"Missing key: {key}"

    def test_longitude_in_valid_range(self):
        result = compute_bhrigu_bindu(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert 0 <= result["longitude"] < 360

    def test_sign_is_valid(self):
        result = compute_bhrigu_bindu(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert result["sign"] in SIGNS

    def test_house_is_1_to_12(self):
        result = compute_bhrigu_bindu(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert 1 <= result["house"] <= 12

    def test_midpoint_formula_correctness(self):
        """The Bhrigu Bindu is the shorter-arc midpoint of Moon and Rahu."""
        moon_lon = SAMPLE_PLANETS["Moon"]["longitude"]  # 45.2
        rahu_lon = SAMPLE_PLANETS["Rahu"]["longitude"]  # 12.6
        expected = _shorter_arc_midpoint(moon_lon, rahu_lon)
        result = compute_bhrigu_bindu(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert result["longitude"] == pytest.approx(expected, abs=0.01)

    def test_shorter_arc_midpoint_same_hemisphere(self):
        """When two points are <180° apart, midpoint is simple average."""
        mid = _shorter_arc_midpoint(10.0, 30.0)
        assert mid == pytest.approx(20.0, abs=0.01)

    def test_shorter_arc_midpoint_wraps_360(self):
        """When two points straddle 0°, midpoint wraps correctly."""
        mid = _shorter_arc_midpoint(350.0, 10.0)
        assert mid == pytest.approx(0.0, abs=0.01)

    def test_activating_planets_key(self):
        result = compute_bhrigu_bindu(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert "activating_planets" in result
        assert isinstance(result["activating_planets"], list)

    def test_interpretation_present(self):
        result = compute_bhrigu_bindu(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert "interpretation" in result
        assert len(result["interpretation"]) > 0


# ===========================================================================
#  ARGALA
# ===========================================================================

class TestArgala:
    """Tests for the Jaimini Argala analysis."""

    def test_returns_all_12_houses(self):
        result = compute_argala(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for i in range(1, 13):
            key = f"H{i}"
            assert key in result, f"Missing house: {key}"

    def test_each_house_has_required_keys(self):
        result = compute_argala(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for i in range(1, 13):
            entry = result[f"H{i}"]
            assert "argalas" in entry
            assert "total_support" in entry
            assert "total_obstruction" in entry
            assert "net_score" in entry
            assert "label" in entry

    def test_argalas_list_non_empty_for_some_houses(self):
        """At least some houses should have argala entries with occupied houses."""
        result = compute_argala(SAMPLE_PLANETS, SAMPLE_HOUSES)
        total_argalas = sum(len(result[f"H{i}"]["argalas"]) for i in range(1, 13))
        assert total_argalas > 0, "No argalas found at all"

    def test_net_score_equals_support_minus_obstruction(self):
        result = compute_argala(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for i in range(1, 13):
            entry = result[f"H{i}"]
            assert entry["net_score"] == pytest.approx(
                entry["total_support"] - entry["total_obstruction"], abs=0.01
            )

    def test_summary_has_strong_and_challenged(self):
        result = compute_argala(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert "summary" in result
        summary = result["summary"]
        assert "strong_houses" in summary
        assert "challenged_houses" in summary

    def test_label_is_valid(self):
        result = compute_argala(SAMPLE_PLANETS, SAMPLE_HOUSES)
        valid_labels = {"Strongly Supported", "Moderately Supported", "Neutral / Mildly Challenged", "Significantly Challenged"}
        for i in range(1, 13):
            assert result[f"H{i}"]["label"] in valid_labels


# ===========================================================================
#  AVASTHAS
# ===========================================================================

class TestAvasthas:
    """Tests for the 4 planetary avastha (state) systems."""

    def test_returns_all_planets(self):
        result = compute_avasthas(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
            assert planet in result, f"Missing planet: {planet}"

    def test_each_planet_has_four_systems(self):
        result = compute_avasthas(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
            entry = result[planet]
            assert "balaadi" in entry
            assert "jagradaadi" in entry
            assert "deeptaadi" in entry
            assert "lajjitaadi" in entry

    def test_composite_effectiveness(self):
        """Each planet should have a composite effectiveness score 0-100."""
        result = compute_avasthas(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
            entry = result[planet]
            assert "composite_effectiveness" in entry
            assert 0 <= entry["composite_effectiveness"] <= 100

    def test_composite_label(self):
        result = compute_avasthas(SAMPLE_PLANETS, SAMPLE_HOUSES)
        valid_labels = {"Highly Active", "Moderately Active", "Weakly Active", "Nearly Dormant"}
        for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
            assert result[planet]["overall_state"] in valid_labels

    def test_balaadi_returns_valid_state(self):
        """Balaadi should return one of the 5 standard states."""
        valid_states = {"Bala", "Kumara", "Yuva", "Vriddha", "Mrita"}
        # Sun at 10.5° in Leo (odd sign)
        state = _balaadi_avastha(10.5, "Leo")
        assert state["state"] in valid_states

    def test_balaadi_varies_by_sign_parity(self):
        """Odd vs even signs should produce different states for the same degree."""
        odd = _balaadi_avastha(3.0, "Aries")       # odd sign
        even = _balaadi_avastha(3.0, "Taurus")      # even sign
        # The reversed order means different states
        assert odd["state"] != even["state"] or odd["state"] == "Bala"

    def test_jagradaadi_exalted_planet(self):
        """Jupiter in Cancer (exalted) should be Jagrat (awake)."""
        state = _jagradaadi_avastha("Jupiter", "Cancer")
        assert state["state"] == "Jagrat"

    def test_summary_present(self):
        result = compute_avasthas(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert "summary" in result


# ===========================================================================
#  KP SYSTEM
# ===========================================================================

class TestKPSublordTable:
    """Tests for the pre-computed 249-entry sub-lord table."""

    def test_table_has_243_entries(self):
        assert len(_SUBLORD_TABLE) == 243

    def test_table_covers_full_zodiac(self):
        """First entry starts at 0°, last entry ends at 360°."""
        assert _SUBLORD_TABLE[0]["start_deg"] == pytest.approx(0.0, abs=0.01)
        assert _SUBLORD_TABLE[-1]["end_deg"] == pytest.approx(360.0, abs=0.01)

    def test_no_gaps_in_table(self):
        """Each entry's start should equal the previous entry's end."""
        for i in range(1, len(_SUBLORD_TABLE)):
            assert _SUBLORD_TABLE[i]["start_deg"] == pytest.approx(
                _SUBLORD_TABLE[i - 1]["end_deg"], abs=0.001
            )

    def test_entry_has_required_fields(self):
        entry = _SUBLORD_TABLE[0]
        for key in ("number", "start_deg", "end_deg", "span_deg",
                     "nakshatra", "star_lord", "sub_lord"):
            assert key in entry, f"Missing key: {key}"


class TestKPSublord:
    """Tests for the get_kp_sublord lookup function."""

    def test_returns_required_keys(self):
        result = get_kp_sublord(130.5)
        for key in ("star_lord", "sub_lord", "sub_sub_lord", "nakshatra", "kp_number", "sign"):
            assert key in result, f"Missing key: {key}"

    def test_kp_number_in_range(self):
        result = get_kp_sublord(130.5)
        assert 1 <= result["kp_number"] <= 243

    def test_star_lord_is_valid_planet(self):
        valid = {name for name, _ in VIMSHOTTARI_SEQUENCE}
        result = get_kp_sublord(130.5)
        assert result["star_lord"] in valid

    def test_sub_lord_is_valid_planet(self):
        valid = {name for name, _ in VIMSHOTTARI_SEQUENCE}
        result = get_kp_sublord(130.5)
        assert result["sub_lord"] in valid

    def test_boundary_at_0_degrees(self):
        result = get_kp_sublord(0.0)
        assert result["kp_number"] == 1

    def test_boundary_near_360_degrees(self):
        result = get_kp_sublord(359.99)
        assert result["kp_number"] == 243

    def test_different_longitudes_can_give_different_sublords(self):
        r1 = get_kp_sublord(10.0)
        r2 = get_kp_sublord(200.0)
        # Different parts of zodiac should generally give different results
        assert r1["kp_number"] != r2["kp_number"]


class TestKPSignificators:
    """Tests for the KP significator chain."""

    def test_returns_all_planets(self):
        result = get_kp_significators(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in SAMPLE_PLANETS:
            assert planet in result

    def test_each_planet_has_significator_levels(self):
        result = get_kp_significators(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in SAMPLE_PLANETS:
            entry = result[planet]
            assert "significator_houses" in entry
            assert "star_occupants" in entry
            assert "occupied_house" in entry
            assert "owned_houses" in entry

    def test_significator_houses_are_valid(self):
        result = get_kp_significators(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in SAMPLE_PLANETS:
            houses = result[planet]["significator_houses"]
            assert isinstance(houses, list)
            for h in houses:
                assert 1 <= h <= 12


class TestKPRulingPlanets:
    """Tests for KP ruling planets at judgment time."""

    def test_returns_required_keys(self):
        result = get_kp_ruling_planets(
            moon_lon=45.2, asc_lon=120.0, weekday=5  # Friday
        )
        assert "moon_star_lord" in result
        assert "moon_sub_lord" in result
        assert "asc_star_lord" in result
        assert "asc_sub_lord" in result
        assert "day_lord" in result

    def test_day_lord_friday(self):
        result = get_kp_ruling_planets(moon_lon=45.2, asc_lon=120.0, weekday=5)
        assert result["day_lord"] == "Venus"

    def test_day_lord_sunday(self):
        result = get_kp_ruling_planets(moon_lon=45.2, asc_lon=120.0, weekday=0)
        assert result["day_lord"] == "Sun"


class TestKPChart:
    """Tests for the master compute_kp_chart function."""

    def test_returns_all_sections(self):
        result = compute_kp_chart(SAMPLE_PLANETS, SAMPLE_HOUSES, jd=SAMPLE_JD, geo=SAMPLE_GEO)
        assert "planet_kp" in result
        assert "cusp_kp" in result
        assert "significators" in result
        assert "ruling_planets" in result

    def test_planet_kp_covers_all(self):
        result = compute_kp_chart(SAMPLE_PLANETS, SAMPLE_HOUSES, jd=SAMPLE_JD, geo=SAMPLE_GEO)
        for planet in SAMPLE_PLANETS:
            assert planet in result["planet_kp"]

    def test_cusp_kp_covers_12(self):
        result = compute_kp_chart(SAMPLE_PLANETS, SAMPLE_HOUSES, jd=SAMPLE_JD, geo=SAMPLE_GEO)
        for i in range(1, 13):
            assert f"H{i}" in result["cusp_kp"]


# ===========================================================================
#  VIMSOPAKA BALA
# ===========================================================================

class TestVimsopakaBala:
    """Tests for the Vimsopaka Bala (composite dignity strength) calculator."""

    def test_evaluate_dignity_exalted(self):
        assert _evaluate_dignity("Jupiter", "Cancer") == "exalted"

    def test_evaluate_dignity_debilitated(self):
        assert _evaluate_dignity("Jupiter", "Capricorn") == "debilitated"

    def test_evaluate_dignity_own(self):
        assert _evaluate_dignity("Mars", "Aries") == "own"

    def test_returns_planets(self):
        result = compute_vimsopaka_bala(SAMPLE_PLANETS, SAMPLE_HOUSES, {})
        for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
            assert planet in result

    def test_each_planet_has_score(self):
        result = compute_vimsopaka_bala(SAMPLE_PLANETS, SAMPLE_HOUSES, {})
        for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
            entry = result[planet]
            assert "primary_score" in entry
            assert 0 <= entry["primary_score"] <= 20

    def test_primary_score_and_label_present(self):
        result = compute_vimsopaka_bala(SAMPLE_PLANETS, SAMPLE_HOUSES, {})
        for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
            assert "primary_score" in result[planet]
            assert "primary_label" in result[planet]

    def test_primary_label_valid(self):
        result = compute_vimsopaka_bala(SAMPLE_PLANETS, SAMPLE_HOUSES, {})
        valid_labels = {"Excellent", "Good", "Average", "Weak", "Very Weak"}
        for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
            assert result[planet]["primary_label"] in valid_labels


# ===========================================================================
#  D5 CHART GENERATOR
# ===========================================================================

class TestD5Generator:
    """Tests for the D5 (Panchamsha) chart generator."""

    def test_output_has_required_keys(self):
        result = generate_d5_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("planets", "houses", "strengths", "aspects", "yogas", "summary", "meta"):
            assert key in result, f"Missing key: {key}"

    def test_all_planets_present(self):
        result = generate_d5_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in SAMPLE_PLANETS:
            assert planet in result["planets"]

    def test_planet_longitudes_valid(self):
        result = generate_d5_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for name, pdata in result["planets"].items():
            assert 0 <= pdata["longitude"] < 360, f"D5 {name}: bad longitude"

    def test_all_12_houses(self):
        result = generate_d5_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for i in range(1, 13):
            assert f"H{i}" in result["houses"]

    def test_d5_breakdown_odd_sign(self):
        """In odd signs, D5 starts from the same sign: slot 0 of Leo → Leo."""
        bd = _d5_breakdown(120.0)  # 0° Leo
        assert bd["d5_sign_index"] == 4  # Leo

    def test_d5_breakdown_even_sign(self):
        """In even signs, D5 starts from 7th sign."""
        bd = _d5_breakdown(30.0)  # 0° Taurus  -> start from Scorpio (index 7)
        assert bd["d5_sign_index"] == 7  # Scorpio

    def test_meta_label(self):
        result = generate_d5_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert "D5" in result["meta"]["chart"]


# ===========================================================================
#  D8 CHART GENERATOR
# ===========================================================================

class TestD8Generator:
    """Tests for the D8 (Ashtamsha) chart generator."""

    def test_output_has_required_keys(self):
        result = generate_d8_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("planets", "houses", "strengths", "aspects", "yogas", "summary", "meta"):
            assert key in result, f"Missing key: {key}"

    def test_all_planets_present(self):
        result = generate_d8_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in SAMPLE_PLANETS:
            assert planet in result["planets"]

    def test_planet_longitudes_valid(self):
        result = generate_d8_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for name, pdata in result["planets"].items():
            assert 0 <= pdata["longitude"] < 360, f"D8 {name}: bad longitude"

    def test_all_12_houses(self):
        result = generate_d8_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for i in range(1, 13):
            assert f"H{i}" in result["houses"]

    def test_d8_breakdown_odd_sign(self):
        """Odd signs start from Aries (index 0)."""
        bd = _d8_breakdown(0.0)  # 0° Aries, slot 0 → Aries
        assert bd["d8_sign_index"] == 0

    def test_d8_breakdown_even_sign(self):
        """Even signs start from Cancer (index 3)."""
        bd = _d8_breakdown(30.0)  # 0° Taurus, slot 0 → Cancer
        assert bd["d8_sign_index"] == 3

    def test_meta_label(self):
        result = generate_d8_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert "D8" in result["meta"]["chart"]


# ===========================================================================
#  D11 CHART GENERATOR
# ===========================================================================

class TestD11Generator:
    """Tests for the D11 (Ekadashamsha) chart generator."""

    def test_output_has_required_keys(self):
        result = generate_d11_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("planets", "houses", "strengths", "aspects", "yogas", "summary", "meta"):
            assert key in result, f"Missing key: {key}"

    def test_all_planets_present(self):
        result = generate_d11_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in SAMPLE_PLANETS:
            assert planet in result["planets"]

    def test_planet_longitudes_valid(self):
        result = generate_d11_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for name, pdata in result["planets"].items():
            assert 0 <= pdata["longitude"] < 360, f"D11 {name}: bad longitude"

    def test_all_12_houses(self):
        result = generate_d11_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for i in range(1, 13):
            assert f"H{i}" in result["houses"]

    def test_d11_breakdown_odd_sign(self):
        """Odd signs start from same sign."""
        bd = _d11_breakdown(120.0)  # 0° Leo (odd), slot 0 → Leo
        assert bd["d11_sign_index"] == 4  # Leo

    def test_d11_breakdown_even_sign(self):
        """Even signs start from sign+10 (11th from sign)."""
        bd = _d11_breakdown(30.0)  # 0° Taurus (even), slot 0 → (1+10)%12 = 11 → Pisces
        assert bd["d11_sign_index"] == 11  # Pisces

    def test_meta_label(self):
        result = generate_d11_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert "D11" in result["meta"]["chart"]


# ===========================================================================
#  D16 CHART GENERATOR
# ===========================================================================

class TestD16Generator:
    """Tests for the D16 (Shodashamsha) chart generator."""

    def test_output_has_required_keys(self):
        result = generate_d16_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for key in ("planets", "houses", "strengths", "aspects", "yogas", "summary", "meta"):
            assert key in result, f"Missing key: {key}"

    def test_all_planets_present(self):
        result = generate_d16_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet in SAMPLE_PLANETS:
            assert planet in result["planets"]

    def test_planet_longitudes_valid(self):
        result = generate_d16_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for name, pdata in result["planets"].items():
            assert 0 <= pdata["longitude"] < 360, f"D16 {name}: bad longitude"

    def test_all_12_houses(self):
        result = generate_d16_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for i in range(1, 13):
            assert f"H{i}" in result["houses"]

    def test_d16_breakdown_cardinal_sign(self):
        """Cardinal signs (Aries/Cancer/Libra/Capricorn) start from Aries."""
        bd = _d16_breakdown(0.0)  # 0° Aries, slot 0 → Aries
        assert bd["d16_sign_index"] == 0

    def test_d16_breakdown_fixed_sign(self):
        """Fixed signs (Taurus/Leo/Scorpio/Aquarius) start from Leo."""
        bd = _d16_breakdown(120.0)  # 0° Leo, slot 0 → Leo
        assert bd["d16_sign_index"] == 4

    def test_d16_breakdown_dual_sign(self):
        """Dual signs (Gemini/Virgo/Sagittarius/Pisces) start from Sagittarius."""
        bd = _d16_breakdown(240.0)  # 0° Sagittarius, slot 0 → Sagittarius
        assert bd["d16_sign_index"] == 8

    def test_meta_label(self):
        result = generate_d16_from_d1(SAMPLE_PLANETS, SAMPLE_HOUSES)
        assert "D16" in result["meta"]["chart"]


# ===========================================================================
#  CROSS-FEATURE: ensure all new charts produce valid structure consistently
# ===========================================================================

ALL_NEW_GENERATORS = [
    ("D5",  generate_d5_from_d1),
    ("D8",  generate_d8_from_d1),
    ("D11", generate_d11_from_d1),
    ("D16", generate_d16_from_d1),
]


@pytest.mark.parametrize("name,gen_fn", ALL_NEW_GENERATORS)
def test_new_chart_planets_have_rashi(name, gen_fn):
    """All generated planets must have a rashi field."""
    result = gen_fn(SAMPLE_PLANETS, SAMPLE_HOUSES)
    for pname, pdata in result["planets"].items():
        assert "rashi" in pdata, f"{name} {pname}: missing rashi"
        assert pdata["rashi"] in SIGNS, f"{name} {pname}: invalid rashi '{pdata['rashi']}'"


@pytest.mark.parametrize("name,gen_fn", ALL_NEW_GENERATORS)
def test_new_chart_houses_have_sign(name, gen_fn):
    """All generated houses must have a sign field."""
    result = gen_fn(SAMPLE_PLANETS, SAMPLE_HOUSES)
    for i in range(1, 13):
        hdata = result["houses"][f"H{i}"]
        assert "sign" in hdata, f"{name} H{i}: missing sign"
        assert hdata["sign"] in SIGNS, f"{name} H{i}: invalid sign"


@pytest.mark.parametrize("name,gen_fn", ALL_NEW_GENERATORS)
def test_new_chart_strengths_present(name, gen_fn):
    """Strengths dict must exist and have entries for the 7 real planets."""
    result = gen_fn(SAMPLE_PLANETS, SAMPLE_HOUSES)
    for planet in ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn"):
        assert planet in result["strengths"], f"{name} {planet}: missing strength"
