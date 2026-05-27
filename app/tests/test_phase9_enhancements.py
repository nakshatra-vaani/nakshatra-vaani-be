"""
test_phase9_enhancements.py
----------------------------
Tests for Phase 9 enhancements:
  1. planets.json data fix (Moon enemies, Rahu/Ketu entries)
  2. Ashtakavarga reductions (Trikona + Ekadhipathya Shodhana)
  3. Shadbala components (Naisargika, Kala, Drik Bala)
  4. Pratyantardasha (3rd-level dasha periods)

Run with:
    pytest app/tests/test_phase9_enhancements.py -v
"""

import sys
import os
import json
import pytest
from datetime import datetime, date, timedelta

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from app.core.analysis.ashtakavarga import (
    compute_ashtakavarga,
    compute_reduced_ashtakavarga,
    trikona_shodhana,
    ekadhipathya_shodhana,
    sign_name_to_idx,
    CLASSICAL_PLANETS,
    ZODIAC,
    _TRIKONA_GROUPS,
)
from app.core.analysis.strength_calculator import (
    calc_naisargika_bala,
    calc_kala_bala,
    calc_drik_bala,
    calc_strength,
    calc_house_strengths,
)
from app.core.analysis.vimshottari import (
    generate_vimshottari,
    _build_pratyantardasha,
    MAHADASHA_YEARS,
    MAHA_SEQUENCE,
    DAYS_PER_YEAR,
)


# ===========================================================================
# Fixture: sample planets and houses
# ===========================================================================
SAMPLE_PLANETS = {
    "Sun":     {"rashi": "Leo",         "longitude": 130.0, "is_exalted": False, "is_debilitated": False},
    "Moon":    {"rashi": "Taurus",      "longitude":  45.0, "is_exalted": True,  "is_debilitated": False},
    "Mars":    {"rashi": "Scorpio",     "longitude": 220.0, "is_exalted": False, "is_debilitated": False},
    "Mercury": {"rashi": "Virgo",       "longitude": 165.0, "is_exalted": True,  "is_debilitated": False},
    "Jupiter": {"rashi": "Cancer",      "longitude":  95.0, "is_exalted": True,  "is_debilitated": False},
    "Venus":   {"rashi": "Libra",       "longitude": 185.0, "is_exalted": False, "is_debilitated": False},
    "Saturn":  {"rashi": "Capricorn",   "longitude": 275.0, "is_exalted": False, "is_debilitated": False},
}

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


# ===========================================================================
# 1. planets.json data fix
# ===========================================================================
class TestPlanetsJson:
    @pytest.fixture(scope="class")
    def planets_data(self):
        path = os.path.join(os.path.dirname(__file__), "..", "data", "planets.json")
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def test_moon_enemies_is_empty_list(self, planets_data):
        """Moon has no natural enemies — enemies list must be []."""
        assert planets_data["Moon"]["enemies"] == [], \
            f"Moon enemies should be [], got {planets_data['Moon']['enemies']}"

    def test_rahu_entry_exists(self, planets_data):
        """Rahu must now be present in planets.json."""
        assert "Rahu" in planets_data
        assert planets_data["Rahu"]["nature"] == "Malefic"
        assert "owns" in planets_data["Rahu"]
        assert len(planets_data["Rahu"]["friends"]) > 0

    def test_ketu_entry_exists(self, planets_data):
        """Ketu must now be present in planets.json."""
        assert "Ketu" in planets_data
        assert planets_data["Ketu"]["nature"] == "Malefic"
        assert "owns" in planets_data["Ketu"]
        assert len(planets_data["Ketu"]["friends"]) > 0

    def test_all_nine_grahas_present(self, planets_data):
        """All 9 Vedic grahas (7 classical + Rahu + Ketu) must be present."""
        expected = {"Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"}
        actual = set(planets_data.keys())
        assert expected == actual, f"Missing: {expected - actual}"

    def test_no_none_string_in_enemies(self, planets_data):
        """No planet should have 'None' (string) in its enemies list."""
        for planet, data in planets_data.items():
            assert "None" not in data.get("enemies", []), \
                f"{planet} has 'None' string in enemies"


# ===========================================================================
# 2. Ashtakavarga reductions
# ===========================================================================
class TestTrikonaShodhana:
    @pytest.fixture(scope="class")
    def raw_bav(self):
        result = compute_ashtakavarga(SAMPLE_PLANETS, "Leo")
        return result["BAV"]

    def test_reduction_produces_non_negative(self, raw_bav):
        """Trikona shodhana must never produce negative bindus."""
        reduced = trikona_shodhana(raw_bav)
        for planet, chart in reduced.items():
            for i, val in enumerate(chart):
                assert val >= 0, f"{planet} sign {i}: {val} < 0 after trikona reduction"

    def test_trikona_group_min_becomes_zero(self, raw_bav):
        """Within each trikona group, the minimum value becomes 0 after reduction."""
        reduced = trikona_shodhana(raw_bav)
        for planet, chart in reduced.items():
            for group in _TRIKONA_GROUPS:
                vals = [chart[g] for g in group]
                assert min(vals) == 0, \
                    f"{planet} group {group}: min should be 0, got {min(vals)}"

    def test_reduced_total_less_than_raw(self, raw_bav):
        """Reduced BAV total should be ≤ raw BAV total."""
        reduced = trikona_shodhana(raw_bav)
        for planet in CLASSICAL_PLANETS:
            raw_total = sum(raw_bav[planet])
            red_total = sum(reduced[planet])
            assert red_total <= raw_total, \
                f"{planet}: reduced {red_total} > raw {raw_total}"

    def test_relative_order_preserved(self, raw_bav):
        """Within a trikona group, the relative order of bindus is preserved."""
        reduced = trikona_shodhana(raw_bav)
        for planet in CLASSICAL_PLANETS:
            for group in _TRIKONA_GROUPS:
                raw_vals = [raw_bav[planet][g] for g in group]
                red_vals = [reduced[planet][g] for g in group]
                # Relative differences preserved
                for ia in range(3):
                    for ib in range(ia + 1, 3):
                        assert (raw_vals[ia] - raw_vals[ib]) == (red_vals[ia] - red_vals[ib])


class TestEkadhipathyaShodhana:
    @pytest.fixture(scope="class")
    def planet_signs(self):
        """Sign index for each planet in the sample chart."""
        return {p: sign_name_to_idx(SAMPLE_PLANETS[p]["rashi"]) for p in CLASSICAL_PLANETS}

    @pytest.fixture(scope="class")
    def reduced(self, planet_signs):
        raw = compute_ashtakavarga(SAMPLE_PLANETS, "Leo")
        after_trikona = trikona_shodhana(raw["BAV"])
        return ekadhipathya_shodhana(after_trikona, planet_signs)

    def test_non_negative(self, reduced):
        """All values must be ≥ 0 after ekadhipathya shodhana."""
        for planet, chart in reduced.items():
            for i, val in enumerate(chart):
                assert val >= 0, f"{planet} sign {i}: {val} < 0"

    def test_dual_lord_pair_has_one_zero(self, reduced):
        """For each dual-sign lord pair (Mars: Aries/Scorpio etc.), at least one sign gets zeroed."""
        # Mars owns Aries(0) and Scorpio(7); Jupiter owns Sagittarius(8) and Pisces(11);
        # Saturn owns Capricorn(9) and Aquarius(10); Venus owns Taurus(1) and Libra(6);
        # Mercury owns Gemini(2) and Virgo(5)
        dual_pairs = [(0, 7), (8, 11), (9, 10), (1, 6), (2, 5)]
        for planet in CLASSICAL_PLANETS:
            chart = reduced[planet]
            for s1, s2 in dual_pairs:
                assert chart[s1] == 0 or chart[s2] == 0, \
                    f"{planet}: signs {s1},{s2} both non-zero ({chart[s1]},{chart[s2]})"

    def test_single_lord_signs_untouched(self, reduced):
        """Sun (Leo=4) and Moon (Cancer=3) own only one sign — those signs are not zeroed by ekadhipathya."""
        raw = compute_ashtakavarga(SAMPLE_PLANETS, "Leo")
        after_trikona = trikona_shodhana(raw["BAV"])
        for planet in CLASSICAL_PLANETS:
            # Leo(4) and Cancer(3) should still have same value as after trikona
            assert reduced[planet][4] == after_trikona[planet][4], \
                f"{planet}: Leo bindu changed by ekadhipathya"
            assert reduced[planet][3] == after_trikona[planet][3], \
                f"{planet}: Cancer bindu changed by ekadhipathya"


class TestComputeReducedAshtakavarga:
    @pytest.fixture(scope="class")
    def result(self):
        return compute_reduced_ashtakavarga(SAMPLE_PLANETS, "Leo")

    def test_has_raw_keys(self, result):
        assert "BAV" in result
        assert "SAV" in result
        assert "BAV_total" in result
        assert "SAV_total" in result

    def test_has_reduced_keys(self, result):
        assert "BAV_reduced" in result
        assert "SAV_reduced" in result
        assert "BAV_reduced_total" in result
        assert "SAV_reduced_total" in result

    def test_raw_matches_standalone(self, result):
        """Raw portion should match compute_ashtakavarga output."""
        standalone = compute_ashtakavarga(SAMPLE_PLANETS, "Leo")
        assert result["SAV"] == standalone["SAV"]
        assert result["SAV_total"] == standalone["SAV_total"]

    def test_reduced_total_less_than_raw(self, result):
        """Reduced SAV total must be ≤ raw."""
        assert result["SAV_reduced_total"] <= result["SAV_total"]

    def test_reduced_sav_is_sum_of_reduced_bav(self, result):
        """SAV_reduced[i] == sum of BAV_reduced[planet][i] for all planets."""
        for i in range(12):
            expected = sum(result["BAV_reduced"][p][i] for p in CLASSICAL_PLANETS)
            assert result["SAV_reduced"][i] == expected, f"SAV_reduced[{i}] mismatch"


# ===========================================================================
# 3. Shadbala — Naisargika, Kala, Drik Bala
# ===========================================================================
class TestNaisargikaBala:
    def test_sun_is_strongest(self):
        """Sun should have the highest Naisargika Bala (100)."""
        assert calc_naisargika_bala("Sun") == 100.0

    def test_saturn_is_weakest_classical(self):
        """Saturn should have the lowest Naisargika Bala among classical planets."""
        sat = calc_naisargika_bala("Saturn")
        for p in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus"]:
            assert calc_naisargika_bala(p) > sat, f"{p} should be > Saturn"

    def test_ordering(self):
        """BPHS order: Sun > Moon > Venus > Jupiter > Mercury > Mars > Saturn."""
        vals = {p: calc_naisargika_bala(p) for p in CLASSICAL_PLANETS}
        expected_order = ["Sun", "Moon", "Venus", "Jupiter", "Mercury", "Mars", "Saturn"]
        for i in range(len(expected_order) - 1):
            assert vals[expected_order[i]] > vals[expected_order[i + 1]], \
                f"{expected_order[i]} should be > {expected_order[i+1]}"

    def test_range_0_100(self):
        """All values should be in [0, 100]."""
        for p in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]:
            v = calc_naisargika_bala(p)
            assert 0 <= v <= 100, f"{p}: {v}"


class TestKalaBala:
    def test_returns_50_without_birth_dt(self):
        """Without birth_dt, should return neutral 50."""
        assert calc_kala_bala("Sun") == 50.0

    def test_sunday_boosts_sun(self):
        """On a Sunday, Sun should get Vara Bala boost (higher than on a non-Sunday)."""
        # 2026-03-01 is a Sunday
        sunday = datetime(2026, 3, 1, 10, 0)
        sun_sunday = calc_kala_bala("Sun", sunday)
        # 2026-03-02 is a Monday — Sun should be weaker
        monday = datetime(2026, 3, 2, 10, 0)
        sun_monday = calc_kala_bala("Sun", monday)
        assert sun_sunday > sun_monday, (
            f"Sun on Sunday ({sun_sunday}) should be > Sun on Monday ({sun_monday})")

    def test_monday_boosts_moon(self):
        """On a Monday, Moon should get Vara Bala boost (higher than on a non-Monday)."""
        # 2026-03-02 is a Monday
        monday = datetime(2026, 3, 2, 10, 0)
        moon_monday = calc_kala_bala("Moon", monday)
        # 2026-03-01 is a Sunday — Moon should be weaker
        sunday = datetime(2026, 3, 1, 10, 0)
        moon_sunday = calc_kala_bala("Moon", sunday)
        assert moon_monday > moon_sunday, (
            f"Moon on Monday ({moon_monday}) should be > Moon on Sunday ({moon_sunday})")

    def test_range_0_100(self):
        """All results should be in [0, 100]."""
        dt = datetime(2026, 6, 15, 14, 30)
        for p in ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]:
            v = calc_kala_bala(p, dt)
            assert 0 <= v <= 100, f"{p}: {v}"

    def test_uttarayana_boosts_sun_masa(self):
        """During Uttarayana (Jan-Jun), Sun should get Masa Bala."""
        spring = datetime(2026, 4, 15, 12, 0)
        sun_spring = calc_kala_bala("Sun", spring)
        # In autumn (outside Uttarayana), no Masa Bala
        autumn = datetime(2026, 10, 15, 12, 0)
        sun_autumn = calc_kala_bala("Sun", autumn)
        assert sun_spring > sun_autumn, "Sun should be stronger in Uttarayana"


class TestDrikBala:
    def test_returns_50_for_unaspected(self):
        """A planet with no aspects received should get ~50 (neutral)."""
        lonely = {
            "Sun": {"rashi": "Aries", "longitude": 10.0},
        }
        # Only one planet — cannot aspect itself
        assert calc_drik_bala("Sun", lonely) == 50.0

    def test_benefic_aspect_raises_score(self):
        """Jupiter aspecting (7th house) a planet should push > 50."""
        planets = {
            "Mars":    {"rashi": "Aries",  "longitude": 10.0},
            "Jupiter": {"rashi": "Libra",  "longitude": 190.0},  # 7th from Aries
        }
        score = calc_drik_bala("Mars", planets)
        assert score > 50.0, f"Jupiter's 7th aspect should boost Mars, got {score}"

    def test_malefic_aspect_lowers_score(self):
        """Saturn aspecting (7th house) a planet should push < 50."""
        planets = {
            "Venus":  {"rashi": "Leo",       "longitude": 130.0},
            "Saturn": {"rashi": "Aquarius",  "longitude": 310.0},  # 7th from Leo
        }
        score = calc_drik_bala("Venus", planets)
        assert score < 50.0, f"Saturn's 7th aspect should weaken Venus, got {score}"

    def test_range_0_100(self):
        """Result should always be in [0, 100]."""
        score = calc_drik_bala("Sun", SAMPLE_PLANETS)
        assert 0 <= score <= 100


class TestCalcStrengthShadbala:
    def test_output_has_shadbala_dict(self):
        """calc_strength output should include shadbala sub-components."""
        result = calc_strength(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet, data in result.items():
            assert "shadbala" in data, f"{planet} missing 'shadbala' key"
            sb = data["shadbala"]
            assert "naisargika" in sb
            assert "kala" in sb
            assert "drik" in sb

    def test_birth_dt_affects_kala(self):
        """Providing birth_dt should affect the Kala Bala component."""
        # A Sunday birth
        sunday = datetime(2026, 3, 1, 10, 0)
        result_with = calc_strength(SAMPLE_PLANETS, SAMPLE_HOUSES, birth_dt=sunday)
        result_without = calc_strength(SAMPLE_PLANETS, SAMPLE_HOUSES)
        # Sun's kala bala should differ (Sunday boost vs default 50)
        assert result_with["Sun"]["shadbala"]["kala"] != result_without["Sun"]["shadbala"]["kala"]

    def test_strength_0_to_100(self):
        """All strength values should be in [0, 100]."""
        result = calc_strength(SAMPLE_PLANETS, SAMPLE_HOUSES)
        for planet, data in result.items():
            assert 0 <= data["strength"] <= 100, f"{planet}: {data['strength']}"


# ===========================================================================
# 4. Pratyantardasha
# ===========================================================================
class TestPratyantardasha:
    @pytest.fixture(scope="class")
    def vim_result(self):
        """Generate Vimshottari for Ashwini nakshatra (Moon at 5°)."""
        birth = datetime(1990, 8, 15, 8, 30)
        return generate_vimshottari(5.0, birth)

    def test_antardasha_has_pratyantardasha_key(self, vim_result):
        """Every antardasha dict should contain a 'pratyantardasha' key."""
        for maha in vim_result["mahadasha"]:
            for antar in maha.get("antardasha", []):
                assert "pratyantardasha" in antar, \
                    f"Missing pratyantardasha in {maha['planet']}/{antar['planet']}"

    def test_pratyantardasha_has_9_entries(self, vim_result):
        """Each pratyantardasha list should have exactly 9 entries."""
        for maha in vim_result["mahadasha"][:3]:  # check first 3 mahadashas
            for antar in maha.get("antardasha", []):
                prat = antar.get("pratyantardasha", [])
                assert len(prat) == 9, \
                    f"{maha['planet']}/{antar['planet']}: {len(prat)} pratayantar (expected 9)"

    def test_pratyantardasha_starts_from_antar_lord(self, vim_result):
        """Pratyantardasha sequence starts from the antardasha lord."""
        maha = vim_result["mahadasha"][0]
        for antar in maha.get("antardasha", []):
            prat = antar.get("pratyantardasha", [])
            if prat:
                assert prat[0]["planet"] == antar["planet"], \
                    f"First pratyantar should be {antar['planet']}, got {prat[0]['planet']}"

    def test_pratyantardasha_dates_continuous(self, vim_result):
        """Pratyantardasha dates should be continuous (end of one = start of next)."""
        maha = vim_result["mahadasha"][0]
        for antar in maha.get("antardasha", []):
            prat = antar.get("pratyantardasha", [])
            for i in range(len(prat) - 1):
                assert prat[i]["end"] == prat[i + 1]["start"], \
                    f"Gap: {prat[i]['end']} != {prat[i+1]['start']}"

    def test_pratyantardasha_years_sum_to_antar(self, vim_result):
        """Sum of pratyantardasha years should ≈ antardasha years."""
        maha = vim_result["mahadasha"][0]
        for antar in maha.get("antardasha", []):
            prat_sum = sum(p["years"] for p in antar.get("pratyantardasha", []))
            assert abs(prat_sum - antar["years"]) < 0.001, \
                f"{antar['planet']}: prat_sum={prat_sum:.6f} vs antar={antar['years']:.6f}"

    def test_pratyantardasha_span_matches_antar(self, vim_result):
        """First pratyantar start == antar start, last pratyantar end == antar end."""
        maha = vim_result["mahadasha"][0]
        for antar in maha.get("antardasha", []):
            prat = antar.get("pratyantardasha", [])
            if prat:
                assert prat[0]["start"] == antar["start"]
                assert prat[-1]["end"] == antar["end"]


class TestBuildPratyantardasha:
    def test_basic_structure(self):
        """_build_pratyantardasha returns a list of 9 dicts."""
        start = datetime(2025, 1, 1)
        result = _build_pratyantardasha("Venus", 2.0, start)
        assert len(result) == 9
        for entry in result:
            assert "planet" in entry
            assert "start" in entry
            assert "end" in entry
            assert "years" in entry

    def test_starts_from_given_planet(self):
        """Sequence starts from the given antardasha lord."""
        start = datetime(2025, 1, 1)
        result = _build_pratyantardasha("Mars", 1.0, start)
        assert result[0]["planet"] == "Mars"

    def test_years_sum_to_antar_duration(self):
        """Sum of all pratyantardasha years should ≈ input duration."""
        start = datetime(2025, 1, 1)
        antar_years = 3.5
        result = _build_pratyantardasha("Jupiter", antar_years, start)
        total = sum(r["years"] for r in result)
        assert abs(total - antar_years) < 0.001

    def test_proportions_correct(self):
        """Each pratyantar duration = (lord_years/120) * antar_years."""
        start = datetime(2025, 1, 1)
        antar_years = 2.0
        result = _build_pratyantardasha("Ketu", antar_years, start)
        for entry in result:
            expected = (MAHADASHA_YEARS[entry["planet"]] / 120.0) * antar_years
            assert abs(entry["years"] - expected) < 0.001, \
                f"{entry['planet']}: expected {expected:.6f}, got {entry['years']:.6f}"


# ===========================================================================
# 5. Integration: transit_scorer with pratyantardasha
# ===========================================================================
class TestTransitDashaPratyantarIntegration:
    def test_find_active_dasha_returns_pratyantar(self):
        """_find_active_dasha should return pratyantar key."""
        from app.core.prediction.transit_scorer import _find_active_dasha
        birth = datetime(1990, 8, 15, 8, 30)
        vim = generate_vimshottari(5.0, birth)
        mahas = vim["mahadasha"]

        # Pick a date in the middle of the first antardasha
        first_maha = mahas[0]
        first_antar = first_maha["antardasha"][0]
        # Use a date about 1/3 through the first antardasha
        antar_start = date.fromisoformat(first_antar["start"])
        antar_days = first_antar["years"] * DAYS_PER_YEAR
        test_date = antar_start + timedelta(days=int(antar_days * 0.33))

        result = _find_active_dasha(mahas, test_date)
        assert result["maha"] is not None
        assert result["antar"] is not None
        assert result["pratyantar"] is not None, "pratyantar should be resolved"

    def test_dasha_boost_with_pratyantar(self):
        """_dasha_boost should give +6 for pratyantar lord match."""
        from app.core.prediction.transit_scorer import _dasha_boost
        active = {"maha": "Venus", "antar": "Sun", "pratyantar": "Mars"}
        assert _dasha_boost("Mars", active) == 6   # pratyantar match
        assert _dasha_boost("Venus", active) == 20  # maha match (higher)
        assert _dasha_boost("Sun", active) == 12    # antar match
        assert _dasha_boost("Jupiter", active) == 0  # no match


# ===========================================================================
# 6. Integration: calc_house_strengths uses reduced SAV
# ===========================================================================
class TestHouseStrengthsReducedSAV:
    @pytest.fixture(scope="class")
    def hs(self):
        return calc_house_strengths(SAMPLE_PLANETS, SAMPLE_HOUSES, [])

    def test_returns_12_houses(self, hs):
        assert len(hs) == 12

    def test_each_house_has_sav(self, hs):
        for key, val in hs.items():
            assert "sav" in val
            assert 0 <= val["sav"] <= 56


# ===========================================================================
# Smoke test: everything together
# ===========================================================================
class TestSmokeAll:
    def test_full_pipeline_does_not_crash(self):
        """Run full calc_strength with all Shadbala components and verify no crash."""
        birth_dt = datetime(1990, 8, 15, 8, 30)
        result = calc_strength(SAMPLE_PLANETS, SAMPLE_HOUSES, birth_dt=birth_dt)
        assert len(result) == 7  # 7 classical planets
        for planet, data in result.items():
            assert 0 <= data["strength"] <= 100
            assert data["shadbala"]["naisargika"] >= 0
            assert data["shadbala"]["kala"] >= 0
            assert data["shadbala"]["drik"] >= 0

    def test_reduced_ashtakavarga_does_not_crash(self):
        """Run full reduced ashtakavarga and verify no crash."""
        result = compute_reduced_ashtakavarga(SAMPLE_PLANETS, "Leo")
        assert result["SAV_reduced_total"] <= result["SAV_total"]
        assert result["SAV_reduced_total"] >= 0

    def test_pratyantardasha_does_not_crash(self):
        """Generate full Vimshottari with pratyantardasha and verify structure."""
        birth = datetime(1990, 8, 15, 8, 30)
        vim = generate_vimshottari(5.0, birth)
        assert len(vim["mahadasha"]) >= 1
        maha0 = vim["mahadasha"][0]
        assert len(maha0["antardasha"]) == 9
        assert len(maha0["antardasha"][0]["pratyantardasha"]) == 9
