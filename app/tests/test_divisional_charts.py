"""
test_divisional_charts.py
--------------------------
Unit tests for the 10 new divisional chart generators:
  D2 (Hora), D3 (Drekkana), D4 (Chaturthamsha), D6 (Shashthamsha),
  D20 (Vimshamsha), D24 (Siddhamsha), D27 (Bhamsha), D30 (Trimshamsha),
  D40 (Khavedamsha), D45 (Akshavedamsha)

Run with:
    pytest app/tests/test_divisional_charts.py -v
"""

import sys
import os
import pytest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.charts import (
    generate_d2_from_d1,
    generate_d3_from_d1,
    generate_d4_from_d1,
    generate_d6_from_d1,
    generate_d20_from_d1,
    generate_d24_from_d1,
    generate_d27_from_d1,
    generate_d30_from_d1,
    generate_d40_from_d1,
    generate_d45_from_d1,
)
from app.utils.chart_helpers import compute_divisional_longitude
from app.utils.constants import DIVISIONAL_CHARTS

def _mock_breakdown(lon, chart_id):
    cfg = DIVISIONAL_CHARTS[chart_id]
    d_lon = compute_divisional_longitude(lon, divisor=cfg["div"], offsets=cfg.get("offsets"), special_rule=cfg.get("special_rule"))
    return {f"{chart_id.lower()}_sign_index": int(d_lon // 30)}

def _hora_breakdown(lon): return _mock_breakdown(lon, "D2")
def _drekkana_breakdown(lon): return _mock_breakdown(lon, "D3")
def _chaturthamsha_breakdown(lon): return _mock_breakdown(lon, "D4")
def _shashthamsha_breakdown(lon): return _mock_breakdown(lon, "D6")
def _vimshamsha_breakdown(lon): return _mock_breakdown(lon, "D20")
def _siddhamsha_breakdown(lon): return _mock_breakdown(lon, "D24")
def _bhamsha_breakdown(lon): return _mock_breakdown(lon, "D27")
def _trimshamsha_breakdown(lon): return _mock_breakdown(lon, "D30")
def _khavedamsha_breakdown(lon): return _mock_breakdown(lon, "D40")
def _akshavedamsha_breakdown(lon): return _mock_breakdown(lon, "D45")

# ---------------------------------------------------------------------------
# Shared test fixtures
# ---------------------------------------------------------------------------

SIGNS = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
]

SAMPLE_PLANETS = {
    "Sun":     {"longitude": 130.5,  "rashi": "Leo",         "rashi_index": 4},
    "Moon":    {"longitude":  45.2,  "rashi": "Taurus",      "rashi_index": 1},
    "Mars":    {"longitude": 220.8,  "rashi": "Scorpio",     "rashi_index": 7},
    "Mercury": {"longitude": 165.3,  "rashi": "Virgo",       "rashi_index": 5},
    "Jupiter": {"longitude":  95.7,  "rashi": "Cancer",      "rashi_index": 3},
    "Venus":   {"longitude": 185.1,  "rashi": "Libra",       "rashi_index": 6},
    "Saturn":  {"longitude": 275.4,  "rashi": "Capricorn",   "rashi_index": 9},
    "Rahu":    {"longitude":  12.6,  "rashi": "Aries",       "rashi_index": 0},
    "Ketu":    {"longitude": 192.6,  "rashi": "Libra",       "rashi_index": 6},
}

SAMPLE_HOUSES = {
    "H1":  {"sign": "Leo",         "degree": 120.0, "planets": ["Sun"]},
    "H2":  {"sign": "Virgo",       "degree": 150.0, "planets": ["Mercury"]},
    "H3":  {"sign": "Libra",       "degree": 180.0, "planets": ["Venus", "Ketu"]},
    "H4":  {"sign": "Scorpio",     "degree": 210.0, "planets": ["Mars"]},
    "H5":  {"sign": "Sagittarius", "degree": 240.0, "planets": []},
    "H6":  {"sign": "Capricorn",   "degree": 270.0, "planets": ["Saturn"]},
    "H7":  {"sign": "Aquarius",    "degree": 300.0, "planets": []},
    "H8":  {"sign": "Pisces",      "degree": 330.0, "planets": []},
    "H9":  {"sign": "Aries",       "degree":   0.0, "planets": ["Rahu"]},
    "H10": {"sign": "Taurus",      "degree":  30.0, "planets": ["Moon"]},
    "H11": {"sign": "Gemini",      "degree":  60.0, "planets": []},
    "H12": {"sign": "Cancer",      "degree":  90.0, "planets": ["Jupiter"]},
    "Ascendant": {"degree": 120.0},
}

ALL_GENERATORS = [
    ("D2",  generate_d2_from_d1),
    ("D3",  generate_d3_from_d1),
    ("D4",  generate_d4_from_d1),
    ("D6",  generate_d6_from_d1),
    ("D20", generate_d20_from_d1),
    ("D24", generate_d24_from_d1),
    ("D27", generate_d27_from_d1),
    ("D30", generate_d30_from_d1),
    ("D40", generate_d40_from_d1),
    ("D45", generate_d45_from_d1),
]


# ---------------------------------------------------------------------------
# Helper
# ---------------------------------------------------------------------------

def _run(gen_fn):
    return gen_fn(SAMPLE_PLANETS, SAMPLE_HOUSES)


# ===========================================================================
#  STRUCTURAL TESTS — every generator must produce valid structure
# ===========================================================================

@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_output_has_required_keys(name, gen_fn):
    """All generators must return planets, houses, strengths, aspects, yogas, summary, meta."""
    result = _run(gen_fn)
    for key in ("planets", "houses", "strengths", "aspects", "yogas", "summary", "meta"):
        assert key in result, f"{name}: missing key '{key}'"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_all_planets_present(name, gen_fn):
    """Every input planet must appear in the output planet dict."""
    result = _run(gen_fn)
    d_planets = result["planets"]
    for pname in SAMPLE_PLANETS:
        assert pname in d_planets, f"{name}: planet '{pname}' missing from output"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_planet_has_required_fields(name, gen_fn):
    """Each planet entry must have longitude, rashi_index, rashi, degree_in_sign."""
    result = _run(gen_fn)
    for pname, pdata in result["planets"].items():
        for field in ("longitude", "rashi_index", "rashi", "degree_in_sign"):
            assert field in pdata, f"{name} planet '{pname}': missing field '{field}'"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_rashi_index_valid(name, gen_fn):
    """Every planet's rashi_index must be 0-11."""
    result = _run(gen_fn)
    for pname, pdata in result["planets"].items():
        idx = pdata["rashi_index"]
        assert 0 <= idx <= 11, f"{name} planet '{pname}': rashi_index={idx} out of range"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_rashi_name_matches_index(name, gen_fn):
    """rashi name must match rashi_index."""
    result = _run(gen_fn)
    for pname, pdata in result["planets"].items():
        expected = SIGNS[pdata["rashi_index"]]
        actual = pdata["rashi"]
        assert actual == expected, (
            f"{name} planet '{pname}': rashi='{actual}' but index={pdata['rashi_index']} → '{expected}'"
        )


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_longitude_in_valid_range(name, gen_fn):
    """All planetary longitudes must be in [0, 360)."""
    result = _run(gen_fn)
    for pname, pdata in result["planets"].items():
        lon = pdata["longitude"]
        assert 0.0 <= lon < 360.0, f"{name} planet '{pname}': longitude={lon} out of range"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_degree_in_sign_in_valid_range(name, gen_fn):
    """degree_in_sign must be in [0, 30)."""
    result = _run(gen_fn)
    for pname, pdata in result["planets"].items():
        deg = pdata["degree_in_sign"]
        assert 0.0 <= deg < 30.0, f"{name} planet '{pname}': degree_in_sign={deg} out of range"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_houses_dict_not_empty(name, gen_fn):
    """Houses dict must not be empty — house calculation succeeded."""
    result = _run(gen_fn)
    assert result["houses"], f"{name}: houses dict is empty"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_meta_has_ascendant_degree(name, gen_fn):
    """meta must contain ascendant_degree as a float."""
    result = _run(gen_fn)
    meta = result["meta"]
    assert "ascendant_degree" in meta, f"{name}: meta missing 'ascendant_degree'"
    assert isinstance(meta["ascendant_degree"], float), f"{name}: ascendant_degree not float"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_ascendant_degree_valid_range(name, gen_fn):
    """Ascendant D-chart degree must be in [0, 360)."""
    result = _run(gen_fn)
    asc = result["meta"]["ascendant_degree"]
    assert 0.0 <= asc < 360.0, f"{name}: ascendant_degree={asc} out of range"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_aspects_is_list(name, gen_fn):
    """aspects must be a list."""
    result = _run(gen_fn)
    assert isinstance(result["aspects"], list), f"{name}: aspects is not a list"


@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_yogas_is_list_or_dict(name, gen_fn):
    """yogas must be a list or dict (detect_general_yogas returns a dict with 'yogas' key)."""
    result = _run(gen_fn)
    yogas = result["yogas"]
    assert isinstance(yogas, (list, dict)), f"{name}: yogas is neither list nor dict (got {type(yogas).__name__})"


# ===========================================================================
# BREAKDOWN FORMULA TESTS — verify classical Vedic formulas
# ===========================================================================

# --- D2 Hora ---

def test_d2_odd_sign_first_hora_is_leo():
    """Aries (odd) first 15° should map to Leo hora."""
    b = _hora_breakdown(5.0)   # 5° into Aries
    assert b["d2_sign_index"] == 4, f"Expected Leo (4), got {b['d2_sign_index']}"

def test_d2_odd_sign_second_hora_is_cancer():
    """Aries (odd) second 15° should map to Cancer hora."""
    b = _hora_breakdown(20.0)  # 20° into Aries
    assert b["d2_sign_index"] == 3, f"Expected Cancer (3), got {b['d2_sign_index']}"

def test_d2_even_sign_first_hora_is_cancer():
    """Taurus (even) first 15° should map to Cancer hora."""
    b = _hora_breakdown(35.0)  # 5° into Taurus
    assert b["d2_sign_index"] == 3, f"Expected Cancer (3), got {b['d2_sign_index']}"

def test_d2_even_sign_second_hora_is_leo():
    """Taurus (even) second 15° should map to Leo hora."""
    b = _hora_breakdown(50.0)  # 20° into Taurus
    assert b["d2_sign_index"] == 4, f"Expected Leo (4), got {b['d2_sign_index']}"

# --- D3 Drekkana ---

def test_d3_first_decan_same_sign():
    """First drekkana (0-10°) should stay in same sign."""
    b = _drekkana_breakdown(5.0)   # 5° Aries
    assert b["d3_sign_index"] == 0, f"Expected Aries (0), got {b['d3_sign_index']}"

def test_d3_second_decan_5th_sign():
    """Second drekkana (10-20°) should jump to 5th sign (+4)."""
    b = _drekkana_breakdown(15.0)  # 15° Aries → Leo (4)
    assert b["d3_sign_index"] == 4, f"Expected Leo (4), got {b['d3_sign_index']}"

def test_d3_third_decan_9th_sign():
    """Third drekkana (20-30°) should jump to 9th sign (+8)."""
    b = _drekkana_breakdown(25.0)  # 25° Aries → Sagittarius (8)
    assert b["d3_sign_index"] == 8, f"Expected Sagittarius (8), got {b['d3_sign_index']}"

def test_d3_scorpio_second_decan():
    """Scorpio (7) second drekkana (10-20°) → 5th from Scorpio = Pisces (11)."""
    b = _drekkana_breakdown(225.0)  # 15° into Scorpio = 2nd drekkana → Pisces (7+4=11)
    assert b["d3_sign_index"] == 11, f"Expected Pisces (11), got {b['d3_sign_index']}"

# --- D4 Chaturthamsha ---

def test_d4_first_quarter_same_sign():
    """0-7.5° → same sign."""
    b = _chaturthamsha_breakdown(3.0)   # 3° Aries
    assert b["d4_sign_index"] == 0

def test_d4_second_quarter_4th_sign():
    """7.5-15° → 4th sign (+3)."""
    b = _chaturthamsha_breakdown(10.0)  # 10° Aries → Cancer (3)
    assert b["d4_sign_index"] == 3

def test_d4_third_quarter_7th_sign():
    """15-22.5° → 7th sign (+6)."""
    b = _chaturthamsha_breakdown(18.0)  # 18° Aries → Libra (6)
    assert b["d4_sign_index"] == 6

def test_d4_fourth_quarter_10th_sign():
    """22.5-30° → 10th sign (+9)."""
    b = _chaturthamsha_breakdown(25.0)  # 25° Aries → Capricorn (9)
    assert b["d4_sign_index"] == 9

# --- D6 Shashthamsha ---

def test_d6_odd_sign_starts_aries():
    """Aries (odd) first part → Aries."""
    b = _shashthamsha_breakdown(2.0)   # 2° Aries, part 0 → Aries (0)
    assert b["d6_sign_index"] == 0

def test_d6_odd_sign_second_part():
    """Aries second part (5-10°) → Taurus (1)."""
    b = _shashthamsha_breakdown(7.0)   # 7° Aries, part 1
    assert b["d6_sign_index"] == 1

def test_d6_even_sign_starts_libra():
    """Taurus (even) first part → Libra (6)."""
    b = _shashthamsha_breakdown(32.0)  # 2° Taurus, part 0 → Libra
    assert b["d6_sign_index"] == 6

# --- D20 Vimshamsha ---

def test_d20_movable_sign_start_aries():
    """Aries (movable) first part (0-1.5°) → Aries."""
    b = _vimshamsha_breakdown(0.5)
    assert b["d20_sign_index"] == 0, f"Expected Aries (0), got {b['d20_sign_index']}"

def test_d20_fixed_sign_start_sagittarius():
    """Taurus (fixed) first part → Sagittarius (8)."""
    b = _vimshamsha_breakdown(30.5)   # 0.5° Taurus
    assert b["d20_sign_index"] == 8, f"Expected Sagittarius (8), got {b['d20_sign_index']}"

def test_d20_dual_sign_start_leo():
    """Gemini (dual) first part → Leo (4)."""
    b = _vimshamsha_breakdown(60.5)   # 0.5° Gemini
    assert b["d20_sign_index"] == 4, f"Expected Leo (4), got {b['d20_sign_index']}"

# --- D24 Siddhamsha ---

def test_d24_odd_sign_start_leo():
    """Aries (odd) first part → Leo (4)."""
    b = _siddhamsha_breakdown(0.5)    # 0.5° Aries
    assert b["d24_sign_index"] == 4, f"Expected Leo (4), got {b['d24_sign_index']}"

def test_d24_even_sign_start_cancer():
    """Taurus (even) first part → Cancer (3)."""
    b = _siddhamsha_breakdown(30.5)   # 0.5° Taurus
    assert b["d24_sign_index"] == 3, f"Expected Cancer (3), got {b['d24_sign_index']}"

# --- D27 Bhamsha ---

def test_d27_fire_sign_start_aries():
    """Aries (fire) first part → Aries (0)."""
    b = _bhamsha_breakdown(0.5)
    assert b["d27_sign_index"] == 0, f"Expected Aries (0), got {b['d27_sign_index']}"

def test_d27_earth_sign_start_cancer():
    """Taurus (earth) first part → Cancer (3)."""
    b = _bhamsha_breakdown(30.5)
    assert b["d27_sign_index"] == 3, f"Expected Cancer (3), got {b['d27_sign_index']}"

def test_d27_air_sign_start_libra():
    """Gemini (air) first part → Libra (6)."""
    b = _bhamsha_breakdown(60.5)
    assert b["d27_sign_index"] == 6, f"Expected Libra (6), got {b['d27_sign_index']}"

def test_d27_water_sign_start_capricorn():
    """Cancer (water) first part → Capricorn (9)."""
    b = _bhamsha_breakdown(90.5)
    assert b["d27_sign_index"] == 9, f"Expected Capricorn (9), got {b['d27_sign_index']}"

# --- D30 Trimshamsha ---

def test_d30_masculine_0to5_mars_aries():
    """Aries (masculine) 0-5° → Mars → Aries (0)."""
    b = _trimshamsha_breakdown(2.0)
    assert b["d30_sign_index"] == 0, f"Expected Aries (0), got {b['d30_sign_index']}"

def test_d30_masculine_5to10_saturn_aquarius():
    """Aries (masculine) 5-10° → Saturn → Aquarius (10)."""
    b = _trimshamsha_breakdown(7.0)
    assert b["d30_sign_index"] == 10, f"Expected Aquarius (10), got {b['d30_sign_index']}"

def test_d30_masculine_10to18_jupiter_sagittarius():
    """Aries (masculine) 10-18° → Jupiter → Sagittarius (8)."""
    b = _trimshamsha_breakdown(14.0)
    assert b["d30_sign_index"] == 8, f"Expected Sagittarius (8), got {b['d30_sign_index']}"

def test_d30_masculine_18to25_mercury_gemini():
    """Aries (masculine) 18-25° → Mercury → Gemini (2)."""
    b = _trimshamsha_breakdown(20.0)
    assert b["d30_sign_index"] == 2, f"Expected Gemini (2), got {b['d30_sign_index']}"

def test_d30_masculine_25to30_venus_libra():
    """Aries (masculine) 25-30° → Venus → Libra (6)."""
    b = _trimshamsha_breakdown(27.0)
    assert b["d30_sign_index"] == 6, f"Expected Libra (6), got {b['d30_sign_index']}"

def test_d30_feminine_0to5_venus_taurus():
    """Taurus (feminine) 0-5° → Venus → Taurus (1)."""
    b = _trimshamsha_breakdown(32.0)   # 2° into Taurus
    assert b["d30_sign_index"] == 1, f"Expected Taurus (1), got {b['d30_sign_index']}"

def test_d30_feminine_5to12_mercury_virgo():
    """Taurus (feminine) 5-12° → Mercury → Virgo (5)."""
    b = _trimshamsha_breakdown(38.0)   # 8° into Taurus
    assert b["d30_sign_index"] == 5, f"Expected Virgo (5), got {b['d30_sign_index']}"

def test_d30_feminine_12to20_jupiter_pisces():
    """Taurus (feminine) 12-20° → Jupiter → Pisces (11)."""
    b = _trimshamsha_breakdown(46.0)   # 16° into Taurus
    assert b["d30_sign_index"] == 11, f"Expected Pisces (11), got {b['d30_sign_index']}"

def test_d30_feminine_20to25_saturn_capricorn():
    """Taurus (feminine) 20-25° → Saturn → Capricorn (9)."""
    b = _trimshamsha_breakdown(52.0)   # 22° into Taurus
    assert b["d30_sign_index"] == 9, f"Expected Capricorn (9), got {b['d30_sign_index']}"

def test_d30_feminine_25to30_mars_scorpio():
    """Taurus (feminine) 25-30° → Mars → Scorpio (7)."""
    b = _trimshamsha_breakdown(57.0)   # 27° into Taurus
    assert b["d30_sign_index"] == 7, f"Expected Scorpio (7), got {b['d30_sign_index']}"

# --- D40 Khavedamsha ---

def test_d40_odd_sign_start_aries():
    """Aries (odd) first part → Aries (0)."""
    b = _khavedamsha_breakdown(0.3)
    assert b["d40_sign_index"] == 0

def test_d40_even_sign_start_libra():
    """Taurus (even) first part → Libra (6)."""
    b = _khavedamsha_breakdown(30.3)
    assert b["d40_sign_index"] == 6

def test_d40_odd_sign_second_part_taurus():
    """Aries second part (0.75-1.5°) → Taurus (1)."""
    b = _khavedamsha_breakdown(1.0)
    assert b["d40_sign_index"] == 1

# --- D45 Akshavedamsha ---

def test_d45_movable_sign_start_aries():
    """Aries (movable) first part → Aries (0)."""
    b = _akshavedamsha_breakdown(0.3)
    assert b["d45_sign_index"] == 0

def test_d45_fixed_sign_start_leo():
    """Taurus (fixed) first part → Leo (4)."""
    b = _akshavedamsha_breakdown(30.3)
    assert b["d45_sign_index"] == 4

def test_d45_dual_sign_start_sagittarius():
    """Gemini (dual) first part → Sagittarius (8)."""
    b = _akshavedamsha_breakdown(60.3)
    assert b["d45_sign_index"] == 8

# ===========================================================================
# EDGE CASE TESTS — boundary values, zero degrees, 360° wrap-around
# ===========================================================================

EDGE_LONGITUDES = [0.0, 0.001, 14.999, 15.0, 29.999, 30.0, 45.0, 90.0,
                   180.0, 270.0, 359.999, 360.0]

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d2_edge_cases_no_crash(lon):
    b = _hora_breakdown(lon)
    assert 0 <= b["d2_sign_index"] <= 11

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d3_edge_cases_no_crash(lon):
    b = _drekkana_breakdown(lon)
    assert 0 <= b["d3_sign_index"] <= 11

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d4_edge_cases_no_crash(lon):
    b = _chaturthamsha_breakdown(lon)
    assert 0 <= b["d4_sign_index"] <= 11

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d6_edge_cases_no_crash(lon):
    b = _shashthamsha_breakdown(lon)
    assert 0 <= b["d6_sign_index"] <= 11

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d20_edge_cases_no_crash(lon):
    b = _vimshamsha_breakdown(lon)
    assert 0 <= b["d20_sign_index"] <= 11

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d24_edge_cases_no_crash(lon):
    b = _siddhamsha_breakdown(lon)
    assert 0 <= b["d24_sign_index"] <= 11

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d27_edge_cases_no_crash(lon):
    b = _bhamsha_breakdown(lon)
    assert 0 <= b["d27_sign_index"] <= 11

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d30_edge_cases_no_crash(lon):
    b = _trimshamsha_breakdown(lon)
    assert 0 <= b["d30_sign_index"] <= 11

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d40_edge_cases_no_crash(lon):
    b = _khavedamsha_breakdown(lon)
    assert 0 <= b["d40_sign_index"] <= 11

@pytest.mark.parametrize("lon", EDGE_LONGITUDES)
def test_d45_edge_cases_no_crash(lon):
    b = _akshavedamsha_breakdown(lon)
    assert 0 <= b["d45_sign_index"] <= 11


# ===========================================================================
# RESILIENCE: empty / None inputs should not crash
# ===========================================================================

@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_empty_planets_no_crash(name, gen_fn):
    """Empty planet dict must not raise — returns valid (possibly empty) chart."""
    result = gen_fn({}, SAMPLE_HOUSES)
    assert "planets" in result

@pytest.mark.parametrize("name,gen_fn", ALL_GENERATORS)
def test_none_inputs_no_crash(name, gen_fn):
    """None planets/houses must not raise."""
    result = gen_fn(None, None)
    assert "planets" in result


# ===========================================================================
# __init__ EXPORT TEST — all generators importable from charts package
# ===========================================================================

def test_charts_init_exports():
    """charts __init__ must expose all 15 generators."""
    from app.core.charts import (
        generate_d2_from_d1, generate_d3_from_d1, generate_d4_from_d1,
        generate_d6_from_d1, generate_d7_from_d1, generate_d9_from_d1,
        generate_d10_from_d1, generate_d12_from_d1, generate_d20_from_d1,
        generate_d24_from_d1, generate_d27_from_d1, generate_d30_from_d1,
        generate_d40_from_d1, generate_d45_from_d1, generate_d60_from_d1,
    )
    # Verify they are all callable
    for fn in [
        generate_d2_from_d1, generate_d3_from_d1, generate_d4_from_d1,
        generate_d6_from_d1, generate_d7_from_d1, generate_d9_from_d1,
        generate_d10_from_d1, generate_d12_from_d1, generate_d20_from_d1,
        generate_d24_from_d1, generate_d27_from_d1, generate_d30_from_d1,
        generate_d40_from_d1, generate_d45_from_d1, generate_d60_from_d1,
    ]:
        assert callable(fn)
