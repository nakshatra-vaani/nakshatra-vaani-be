"""
test_phase10_13.py
------------------
Comprehensive tests for Phases 10-13:
  P10a: detect_general_yogas (80+ yoga detection)
  P10b: Yogini Dasha system
  P11a: Arudha Padas (A1-A12)
  P11b: Chara Dasha (Jaimini)
  P12a: Remedies engine
  P12b: Varshaphal (solar return)
  P13:  SVG chart + PDF report

Uses a deterministic test chart (Aries lagna, known planet positions).
"""

from __future__ import annotations

import pytest
from datetime import datetime


# ── Test fixtures ─────────────────────────────────────────────────────────────

SIGN_NAMES = [
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
]


def _make_test_planets():
    """Return a realistic planet dict for an Aries lagna chart."""
    return {
        "Sun":     {"rashi": "Leo",         "longitude": 125.5,  "house": 5, "is_retrograde": False, "nakshatra": "Magha",       "is_combust": False},
        "Moon":    {"rashi": "Cancer",       "longitude": 100.2,  "house": 4, "is_retrograde": False, "nakshatra": "Pushya",      "is_combust": False},
        "Mars":    {"rashi": "Capricorn",    "longitude": 280.3,  "house": 10,"is_retrograde": False, "nakshatra": "Shravana",    "is_combust": False},
        "Mercury": {"rashi": "Leo",          "longitude": 128.1,  "house": 5, "is_retrograde": False, "nakshatra": "Magha",       "is_combust": False},
        "Jupiter": {"rashi": "Sagittarius",  "longitude": 255.7,  "house": 9, "is_retrograde": False, "nakshatra": "Mula",        "is_combust": False},
        "Venus":   {"rashi": "Libra",        "longitude": 195.4,  "house": 7, "is_retrograde": False, "nakshatra": "Swati",       "is_combust": False},
        "Saturn":  {"rashi": "Aquarius",     "longitude": 315.9,  "house": 11,"is_retrograde": False, "nakshatra": "Shatabhisha", "is_combust": False},
        "Rahu":    {"rashi": "Gemini",       "longitude": 75.0,   "house": 3, "is_retrograde": True,  "nakshatra": "Punarvasu",   "is_combust": False},
        "Ketu":    {"rashi": "Sagittarius",  "longitude": 255.0,  "house": 9, "is_retrograde": True,  "nakshatra": "Mula",        "is_combust": False},
    }


def _make_test_houses():
    """Return 12 houses for Aries lagna with planets placed."""
    base = {}
    for i in range(12):
        sign = SIGN_NAMES[i]
        base[f"H{i+1}"] = {
            "sign": sign,
            "degree": i * 30.0,
            "planets": [],
        }
    # Place planets into houses
    planets = _make_test_planets()
    for pname, pd in planets.items():
        h = pd.get("house", 1)
        base[f"H{h}"]["planets"].append(pname)
    return base


def _make_test_strengths():
    """Return basic strength dicts for all planets."""
    strengths = {}
    for pname in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]:
        strengths[pname] = {
            "score": 65.0,
            "label": "Strong",
            "shadbala": {"total": 1.3},
            "is_combust": False,
            "is_debilitated": False,
        }
    # Make Mars exalted (Capricorn)
    strengths["Mars"]["label"] = "Very Strong"
    strengths["Mars"]["score"] = 85.0
    return strengths


# ===========================================================================
# P10a: detect_general_yogas
# ===========================================================================

class TestGeneralYogas:
    """Test detect_general_yogas() with 80+ yoga detection."""

    def test_returns_dict_with_expected_keys(self):
        from app.core.analysis.yoga_detector import detect_general_yogas
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = detect_general_yogas(planets, natal, strengths, "Aries")
        assert isinstance(result, dict)
        assert "yogas" in result
        assert "summary" in result
        assert "categories" in result

    def test_yogas_list_non_empty(self):
        from app.core.analysis.yoga_detector import detect_general_yogas
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = detect_general_yogas(planets, natal, strengths, "Aries")
        assert len(result["yogas"]) > 0, "Should detect at least some yogas"

    def test_summary_counts_match(self):
        from app.core.analysis.yoga_detector import detect_general_yogas
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = detect_general_yogas(planets, natal, strengths, "Aries")
        s = result["summary"]
        assert s["total"] == len(result["yogas"])
        assert s["total"] == s["positive_count"] + s["negative_count"] + s["neutral_count"]

    def test_yoga_structure(self):
        from app.core.analysis.yoga_detector import detect_general_yogas
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = detect_general_yogas(planets, natal, strengths, "Aries")
        for y in result["yogas"]:
            assert "name" in y
            assert "category" in y
            assert "impact" in y

    def test_pancha_mahapurusha_mars_in_capricorn_kendra(self):
        """Mars exalted in 10th house (Capricorn) → Ruchaka Yoga"""
        from app.core.analysis.yoga_detector import detect_general_yogas
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = detect_general_yogas(planets, natal, strengths, "Aries")
        yoga_names = [y["name"] for y in result["yogas"]]
        assert "Ruchaka_Yoga" in yoga_names, f"Expected Ruchaka_Yoga for Mars in Capricorn kendra, got {yoga_names}"

    def test_budha_aditya_yoga(self):
        """Sun + Mercury in same sign → Budha-Aditya Yoga"""
        from app.core.analysis.yoga_detector import detect_general_yogas
        planets = _make_test_planets()
        # Sun and Mercury both in Leo (house 5)
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = detect_general_yogas(planets, natal, strengths, "Aries")
        yoga_names = [y["name"] for y in result["yogas"]]
        assert "Budha_Aditya_Yoga" in yoga_names

    def test_categories_dict(self):
        from app.core.analysis.yoga_detector import detect_general_yogas
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = detect_general_yogas(planets, natal, strengths, "Aries")
        assert isinstance(result["categories"], dict)
        total_in_cats = sum(len(v) for v in result["categories"].values())
        assert total_in_cats == result["summary"]["total"]

    def test_empty_planets(self):
        from app.core.analysis.yoga_detector import detect_general_yogas
        result = detect_general_yogas({}, {"planets": {}, "houses": {}}, {}, "Aries")
        assert isinstance(result, dict)
        assert result["summary"]["total"] >= 0


# ===========================================================================
# P10b: Yogini Dasha
# ===========================================================================

class TestYoginiDasha:
    """Test Yogini Dasha system."""

    def test_generates_valid_output(self):
        from app.core.analysis.yogini_dasha import generate_yogini_dasha
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_yogini_dasha(100.0, birth_dt, total_years=108)
        assert "system" in result
        assert result["system"] == "Yogini"
        assert "yogini_dasha" in result
        assert len(result["yogini_dasha"]) > 0

    def test_cycle_sum_36_years(self):
        """Each full cycle = 1+2+3+4+5+6+7+8 = 36 years"""
        from app.core.analysis.yogini_dasha import generate_yogini_dasha
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_yogini_dasha(100.0, birth_dt, total_years=36)
        dashas = result["yogini_dasha"]
        total_years = sum(d["years"] for d in dashas)
        # Should sum to ~36 (balance of first dasha makes it not exact)
        assert 34 <= total_years <= 38, f"Total years={total_years}, expected ~36"

    def test_eight_yoginis_in_cycle(self):
        from app.core.analysis.yogini_dasha import YOGINI_SEQUENCE
        assert len(YOGINI_SEQUENCE) == 8

    def test_dasha_has_antardashas(self):
        from app.core.analysis.yogini_dasha import generate_yogini_dasha
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_yogini_dasha(100.0, birth_dt, total_years=40)
        for d in result["yogini_dasha"]:
            assert "antardasha" in d
            assert len(d["antardasha"]) == 8

    def test_antardasha_sum_equals_maha(self):
        from app.core.analysis.yogini_dasha import generate_yogini_dasha
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_yogini_dasha(100.0, birth_dt, total_years=40)
        for d in result["yogini_dasha"]:
            ad_total = sum(a["years"] for a in d["antardasha"])
            assert abs(ad_total - d["years"]) < 0.01, f"AD sum {ad_total} != maha {d['years']}"

    def test_different_moon_lons_give_different_starting(self):
        from app.core.analysis.yogini_dasha import generate_yogini_dasha
        birth_dt = datetime(1990, 5, 15, 10, 30)
        r1 = generate_yogini_dasha(30.0, birth_dt)
        r2 = generate_yogini_dasha(180.0, birth_dt)
        # Different moon positions likely yield different starting yoginis
        # (not guaranteed but very likely for these values)
        assert r1["starting_yogini"] != r2["starting_yogini"] or r1["nakshatra_number"] != r2["nakshatra_number"]

    def test_dasha_dates_are_chronological(self):
        from app.core.analysis.yogini_dasha import generate_yogini_dasha
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_yogini_dasha(100.0, birth_dt, total_years=108)
        for i in range(len(result["yogini_dasha"]) - 1):
            assert result["yogini_dasha"][i]["end"] == result["yogini_dasha"][i + 1]["start"]


# ===========================================================================
# P11a: Arudha Padas
# ===========================================================================

class TestArudhaPadas:
    """Test Arudha Pada computation."""

    def test_computes_all_twelve(self):
        from app.core.analysis.arudha_padas import compute_arudha_padas
        houses = _make_test_houses()
        planets = _make_test_planets()
        result = compute_arudha_padas(houses, planets)
        assert len(result) == 12
        for i in range(1, 13):
            assert f"A{i}" in result

    def test_arudha_structure(self):
        from app.core.analysis.arudha_padas import compute_arudha_padas
        houses = _make_test_houses()
        planets = _make_test_planets()
        result = compute_arudha_padas(houses, planets)
        for key, val in result.items():
            assert "arudha_sign" in val
            assert "arudha_sign_idx" in val
            assert "house_sign" in val
            assert "lord" in val

    def test_arudha_sign_valid(self):
        from app.core.analysis.arudha_padas import compute_arudha_padas
        houses = _make_test_houses()
        planets = _make_test_planets()
        result = compute_arudha_padas(houses, planets)
        for key, val in result.items():
            assert val["arudha_sign"] in SIGN_NAMES, f"{key} has invalid sign {val['arudha_sign']}"

    def test_upapada(self):
        from app.core.analysis.arudha_padas import compute_upapada
        houses = _make_test_houses()
        planets = _make_test_planets()
        result = compute_upapada(houses, planets)
        assert "arudha_sign" in result
        assert "upapada_lord" in result
        assert "second_from_upapada" in result

    def test_arudha_sign_idx_consistency(self):
        from app.core.analysis.arudha_padas import compute_arudha_padas
        houses = _make_test_houses()
        planets = _make_test_planets()
        result = compute_arudha_padas(houses, planets)
        for key, val in result.items():
            idx = val["arudha_sign_idx"]
            assert SIGN_NAMES[idx] == val["arudha_sign"], f"{key}: idx {idx} != {val['arudha_sign']}"


# ===========================================================================
# P11b: Chara Dasha
# ===========================================================================

class TestCharaDasha:
    """Test Jaimini Chara Dasha computation."""

    def test_generates_valid_output(self):
        from app.core.analysis.chara_dasha import generate_chara_dasha
        birth_dt = datetime(1990, 5, 15, 10, 30)
        planets = _make_test_planets()
        result = generate_chara_dasha("Aries", planets, birth_dt, cycles=1)
        assert "system" in result
        assert result["system"] == "Chara"
        assert "chara_dasha" in result
        assert len(result["chara_dasha"]) == 12  # 1 cycle = 12 signs

    def test_two_cycles_give_24_periods(self):
        from app.core.analysis.chara_dasha import generate_chara_dasha
        planets = _make_test_planets()
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_chara_dasha("Aries", planets, birth_dt, cycles=2)
        assert len(result["chara_dasha"]) == 24

    def test_duration_cap_12(self):
        from app.core.analysis.chara_dasha import generate_chara_dasha
        planets = _make_test_planets()
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_chara_dasha("Aries", planets, birth_dt, cycles=1)
        for d in result["chara_dasha"]:
            assert 1 <= d["years"] <= 12, f"Duration {d['years']} out of range for {d['sign']}"

    def test_antardasha_12_per_dasha(self):
        from app.core.analysis.chara_dasha import generate_chara_dasha
        planets = _make_test_planets()
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_chara_dasha("Aries", planets, birth_dt, cycles=1)
        for d in result["chara_dasha"]:
            assert "antardasha" in d
            assert len(d["antardasha"]) == 12

    def test_odd_lagna_forward(self):
        from app.core.analysis.chara_dasha import generate_chara_dasha
        planets = _make_test_planets()
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_chara_dasha("Aries", planets, birth_dt, cycles=1)
        assert result["direction"] == "forward"
        # First sign should be Aries
        assert result["chara_dasha"][0]["sign"] == "Aries"

    def test_even_lagna_reverse(self):
        from app.core.analysis.chara_dasha import generate_chara_dasha
        planets = _make_test_planets()
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_chara_dasha("Taurus", planets, birth_dt, cycles=1)
        assert result["direction"] == "reverse"
        assert result["chara_dasha"][0]["sign"] == "Taurus"

    def test_dates_contiguous(self):
        from app.core.analysis.chara_dasha import generate_chara_dasha
        planets = _make_test_planets()
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_chara_dasha("Aries", planets, birth_dt, cycles=1)
        for i in range(len(result["chara_dasha"]) - 1):
            assert result["chara_dasha"][i]["end"] == result["chara_dasha"][i + 1]["start"]

    def test_from_kundali(self):
        from app.core.analysis.chara_dasha import generate_chara_dasha_from_kundali
        planets = _make_test_planets()
        houses = _make_test_houses()
        natal = {"planets": planets, "houses": houses}
        birth_dt = datetime(1990, 5, 15, 10, 30)
        result = generate_chara_dasha_from_kundali(natal, planets, birth_dt)
        assert result["lagna_sign"] == "Aries"
        assert len(result["chara_dasha"]) >= 12


# ===========================================================================
# P12a: Remedies Engine
# ===========================================================================

class TestRemedies:
    """Test classical Vedic remedies engine."""

    def test_generates_valid_output(self):
        from app.core.analysis.remedies import generate_remedies
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = generate_remedies(planets, strengths, natal)
        assert "afflicted_planets" in result
        assert "priority_remedies" in result
        assert "general_advice" in result
        assert "summary" in result

    def test_afflicted_sorted_by_severity(self):
        from app.core.analysis.remedies import generate_remedies
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        # Make one planet debilitated for guaranteed affliction
        strengths["Jupiter"]["is_debilitated"] = True
        strengths["Jupiter"]["score"] = 25
        strengths["Jupiter"]["label"] = "Weak"
        natal = {"planets": planets, "houses": houses}
        result = generate_remedies(planets, strengths, natal)
        if len(result["afflicted_planets"]) >= 2:
            scores = [a["severity_score"] for a in result["afflicted_planets"]]
            assert scores == sorted(scores, reverse=True)

    def test_priority_remedies_max_three(self):
        from app.core.analysis.remedies import generate_remedies
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = generate_remedies(planets, strengths, natal)
        assert len(result["priority_remedies"]) <= 3

    def test_remedy_db_complete(self):
        from app.core.analysis.remedies import _REMEDY_DB
        expected_planets = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
        for p in expected_planets:
            assert p in _REMEDY_DB, f"Missing remedies for {p}"
            assert "gemstone" in _REMEDY_DB[p]
            assert "mantra" in _REMEDY_DB[p]

    def test_debilitated_planet_detected(self):
        from app.core.analysis.remedies import generate_remedies
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        # The remedies module checks p_data.get('is_debilitated') from planets dict
        planets["Saturn"]["is_debilitated"] = True
        planets["Saturn"]["rashi"] = "Aries"  # debilitation sign for Saturn
        # Also set low strength (the module reads 'strength' key, not 'score')
        strengths["Saturn"]["strength"] = 15
        natal = {"planets": planets, "houses": houses}
        result = generate_remedies(planets, strengths, natal)
        afflicted_names = [a["planet"] for a in result["afflicted_planets"]]
        assert "Saturn" in afflicted_names

    def test_general_advice_list(self):
        from app.core.analysis.remedies import generate_remedies
        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        result = generate_remedies(planets, strengths, natal)
        assert isinstance(result["general_advice"], list)
        assert len(result["general_advice"]) > 0


# ===========================================================================
# P12b: Varshaphal (Solar Return)
# ===========================================================================

class TestVarshaphal:
    """Test Varshaphal / Solar Return computation."""

    def test_compute_muntha(self):
        from app.core.analysis.varshaphal import compute_muntha
        # Lagna Aries (0), birth 1990, target 1995 → 5 years → sign index 5 = Virgo
        result = compute_muntha(0, 1990, 1995)
        assert result["sign"] == "Virgo"
        assert result["sign_idx"] == 5

    def test_muntha_wraps(self):
        from app.core.analysis.varshaphal import compute_muntha
        # Lagna Pisces (11), birth 1990, target 1993 → 3 years → (11+3)%12 = 2 = Gemini
        result = compute_muntha(11, 1990, 1993)
        assert result["sign_idx"] == 2
        assert result["sign"] == "Gemini"

    def test_year_lord_cycle(self):
        from app.core.analysis.varshaphal import _year_lord
        # The cycle should repeat every 7 years; _year_lord returns a planet name string
        r1 = _year_lord(1990, 2000)
        r2 = _year_lord(1990, 2007)
        assert r1 == r2

    def test_saham_defs_complete(self):
        from app.core.analysis.varshaphal import _SAHAM_DEFS
        assert len(_SAHAM_DEFS) >= 16

    def test_varshaphal_full(self):
        from app.core.analysis.varshaphal import compute_varshaphal
        birth_dt = datetime(1990, 5, 15, 10, 30)
        geo = {"lat": 28.6139, "lon": 77.2090, "place": "Delhi"}
        result = compute_varshaphal(55.0, birth_dt, 2024, geo)
        assert result["system"] == "Varshaphal"
        assert result["target_year"] == 2024
        assert "solar_return" in result
        assert "muntha" in result
        assert "year_lord" in result
        assert "return_planets" in result

    def test_solar_return_date_in_target_year(self):
        from app.core.analysis.varshaphal import compute_varshaphal
        birth_dt = datetime(1990, 5, 15, 10, 30)
        geo = {"lat": 28.6139, "lon": 77.2090, "place": "Delhi"}
        result = compute_varshaphal(55.0, birth_dt, 2024, geo)
        sr_dt = result["solar_return"]["datetime"]
        # Solar return should be within the target year (±1 year tolerance)
        assert "2024" in sr_dt or "2023" in sr_dt or "2025" in sr_dt


# ===========================================================================
# P13: SVG Chart
# ===========================================================================

class TestSVGChart:
    """Test SVG chart rendering."""

    def test_south_indian_svg_contains_svg_tag(self):
        from app.core.output.svg_chart import generate_south_indian_svg
        planets = _make_test_planets()
        houses = _make_test_houses()
        svg = generate_south_indian_svg(planets, houses, "Aries", title="Test Chart")
        assert "<svg" in svg
        assert "</svg>" in svg

    def test_south_indian_contains_planet_abbreviations(self):
        from app.core.output.svg_chart import generate_south_indian_svg
        planets = _make_test_planets()
        houses = _make_test_houses()
        svg = generate_south_indian_svg(planets, houses, "Aries")
        # At least some planet abbreviations should appear
        assert "Su" in svg or "Mo" in svg or "Ma" in svg

    def test_south_indian_contains_sign_labels(self):
        from app.core.output.svg_chart import generate_south_indian_svg
        planets = _make_test_planets()
        houses = _make_test_houses()
        svg = generate_south_indian_svg(planets, houses, "Aries")
        assert "Ari" in svg
        assert "Tau" in svg
        assert "Gem" in svg

    def test_north_indian_svg(self):
        from app.core.output.svg_chart import generate_north_indian_svg
        planets = _make_test_planets()
        houses = _make_test_houses()
        svg = generate_north_indian_svg(planets, houses, "Aries", title="North Indian")
        assert "<svg" in svg
        assert "</svg>" in svg

    def test_lagna_marker(self):
        from app.core.output.svg_chart import generate_south_indian_svg
        planets = _make_test_planets()
        houses = _make_test_houses()
        svg = generate_south_indian_svg(planets, houses, "Aries")
        assert "lagna" in svg.lower()

    def test_empty_chart(self):
        from app.core.output.svg_chart import generate_south_indian_svg
        svg = generate_south_indian_svg({}, {}, "Aries")
        assert "<svg" in svg

    def test_custom_title(self):
        from app.core.output.svg_chart import generate_south_indian_svg
        svg = generate_south_indian_svg({}, {}, "Aries", title="My Chart")
        assert "My Chart" in svg


# ===========================================================================
# P13: PDF Report
# ===========================================================================

class TestPDFReport:
    """Test PDF report generation."""

    def test_generate_pdf_returns_bytes(self):
        from app.core.output.report_pdf import generate_pdf_report
        kundali_out = {
            "meta": {"name": "Test Person", "dob": "1990-05-15", "time": "10:30", "place": "Delhi", "lat": 28.61, "lon": 77.21},
            "planets": _make_test_planets(),
            "houses": _make_test_houses(),
            "strengths": _make_test_strengths(),
            "yogas": {},
            "summary": {},
            "karakas": {},
            "vimshottari": {},
        }
        pdf_bytes = generate_pdf_report(kundali_out)
        assert isinstance(pdf_bytes, (bytes, bytearray))
        assert len(pdf_bytes) > 1000  # Should be a valid PDF

    def test_pdf_starts_with_header(self):
        from app.core.output.report_pdf import generate_pdf_report
        kundali_out = {
            "meta": {"name": "Test", "dob": "1990-01-01", "time": "12:00", "place": "Mumbai"},
            "planets": _make_test_planets(),
            "houses": _make_test_houses(),
            "strengths": _make_test_strengths(),
            "yogas": {},
            "summary": {},
            "karakas": {},
            "vimshottari": {},
        }
        pdf_bytes = generate_pdf_report(kundali_out)
        assert pdf_bytes[:4] == b"%PDF"

    def test_pdf_with_extras(self):
        from app.core.output.report_pdf import generate_pdf_report
        from app.core.analysis.yoga_detector import detect_general_yogas
        from app.core.analysis.arudha_padas import compute_arudha_padas
        from app.core.analysis.remedies import generate_remedies

        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}

        kundali_out = {
            "meta": {"name": "Full Report", "dob": "1990-05-15", "time": "10:30", "place": "Delhi"},
            "planets": planets,
            "houses": houses,
            "strengths": strengths,
            "yogas": {},
            "summary": {},
            "karakas": {},
            "vimshottari": {},
        }
        extras = {
            "general_yogas": detect_general_yogas(planets, natal, strengths, "Aries"),
            "arudha_padas": compute_arudha_padas(houses, planets),
            "remedies": generate_remedies(planets, strengths, natal),
        }
        pdf_bytes = generate_pdf_report(kundali_out, extras)
        assert isinstance(pdf_bytes, (bytes, bytearray))
        assert pdf_bytes[:4] == b"%PDF"
        assert len(pdf_bytes) > 5000  # Bigger with extras

    def test_empty_kundali_no_crash(self):
        from app.core.output.report_pdf import generate_pdf_report
        kundali_out = {
            "meta": {},
            "planets": {},
            "houses": {},
            "strengths": {},
            "yogas": {},
            "summary": {},
            "karakas": {},
            "vimshottari": {},
        }
        pdf_bytes = generate_pdf_report(kundali_out)
        assert pdf_bytes[:4] == b"%PDF"


# ===========================================================================
# Integration tests (module interop)
# ===========================================================================

class TestIntegration:
    """Cross-module integration tests."""

    def test_yogini_then_pdf(self):
        """Yogini dasha output feeds into PDF report."""
        from app.core.analysis.yogini_dasha import generate_yogini_dasha
        from app.core.output.report_pdf import generate_pdf_report

        birth_dt = datetime(1990, 5, 15, 10, 30)
        yogini = generate_yogini_dasha(100.0, birth_dt)

        kundali_out = {
            "meta": {"name": "Integration Test"},
            "planets": _make_test_planets(),
            "houses": _make_test_houses(),
            "strengths": _make_test_strengths(),
            "yogas": {},
            "summary": {},
            "karakas": {},
            "vimshottari": {},
        }
        pdf = generate_pdf_report(kundali_out, {"yogini_dasha": yogini})
        assert pdf[:4] == b"%PDF"

    def test_chara_dasha_then_pdf(self):
        """Chara dasha output feeds into PDF report."""
        from app.core.analysis.chara_dasha import generate_chara_dasha
        from app.core.output.report_pdf import generate_pdf_report

        planets = _make_test_planets()
        birth_dt = datetime(1990, 5, 15, 10, 30)
        chara = generate_chara_dasha("Aries", planets, birth_dt, cycles=1)

        kundali_out = {
            "meta": {"name": "Chara Test"},
            "planets": planets,
            "houses": _make_test_houses(),
            "strengths": _make_test_strengths(),
            "yogas": {},
            "summary": {},
            "karakas": {},
            "vimshottari": {},
        }
        pdf = generate_pdf_report(kundali_out, {"chara_dasha": chara})
        assert pdf[:4] == b"%PDF"

    def test_all_extras_combined(self):
        """All new modules output together into PDF."""
        from app.core.analysis.yogini_dasha import generate_yogini_dasha
        from app.core.analysis.chara_dasha import generate_chara_dasha
        from app.core.analysis.yoga_detector import detect_general_yogas
        from app.core.analysis.arudha_padas import compute_arudha_padas
        from app.core.analysis.remedies import generate_remedies
        from app.core.output.report_pdf import generate_pdf_report

        planets = _make_test_planets()
        houses = _make_test_houses()
        strengths = _make_test_strengths()
        natal = {"planets": planets, "houses": houses}
        birth_dt = datetime(1990, 5, 15, 10, 30)

        extras = {
            "general_yogas": detect_general_yogas(planets, natal, strengths, "Aries"),
            "yogini_dasha": generate_yogini_dasha(100.0, birth_dt),
            "chara_dasha": generate_chara_dasha("Aries", planets, birth_dt, cycles=1),
            "arudha_padas": compute_arudha_padas(houses, planets),
            "remedies": generate_remedies(planets, strengths, natal),
        }
        kundali_out = {
            "meta": {"name": "Full Integration"},
            "planets": planets,
            "houses": houses,
            "strengths": strengths,
            "yogas": {},
            "summary": {},
            "karakas": {},
            "vimshottari": {},
        }
        pdf = generate_pdf_report(kundali_out, extras)
        assert pdf[:4] == b"%PDF"
        assert len(pdf) > 10000  # Multi-page report
