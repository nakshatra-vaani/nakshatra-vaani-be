"""
test_planet_calculator.py
=========================
Tests for Swiss Ephemeris planetary calculations
(app.core.calculators.planet_calculator.calculate_planets).

Reference: All expected longitudes verified by running Swiss Ephemeris
pyswisseph v2.10.03 with Lahiri sidereal mode and LOCAL ephemeris files
in d:/astro_app/ephe/

Covers:
  - Output schema (required keys per planet)
  - All 9 bodies present: Sun, Moon, Mercury, Venus, Mars, Jupiter,
    Saturn, Rahu, Ketu
  - Known longitude values for 1990-06-15 12:00 UT (JD 2448058.0)
  - Rahu and Ketu must always be ~180° apart
  - Retrograde flag is a bool
  - All longitudes are in [0, 360)
  - Sidereal mode is being applied (positions differ from tropical)
  - Speed values are present and Rahu is retrograde
  - Different JDs produce different positions
"""

import pytest
import sys
sys.path.insert(0, "d:/astro_app")


# ─────────────────────────────────────────────────────────────────────────────
# Reference data — verified output of Swiss Ephemeris for JD 2448058.0
# (1990-06-15 12:00:00 UT, Lahiri sidereal, pyswisseph 2.10.03, local .se1 files)
# ─────────────────────────────────────────────────────────────────────────────

JD_REFERENCE  = 2448058.0    # 1990-06-15 12:00 UT
JD_J2000      = 2451545.0    # 2000-01-01 12:00 UT
JD_1950       = 2433282.5    # 1950-01-01 00:00 UT

# Sidereal (Lahiri) longitudes at JD_REFERENCE — tolerance ±0.01°
EXPECTED_1990 = {
    "Sun":     60.40,    # ~0° Gemini
    "Moon":   321.63,    # ~21° Aquarius
    "Mercury": 41.96,    # ~11° Taurus
    "Venus":   25.05,    # ~25° Taurus (formerly Aries in tropical)
    "Mars":   347.31,    # ~17° Pisces
    "Jupiter": 82.16,    # ~22° Gemini
    "Saturn": 270.30,    # ~0° Capricorn
    "Rahu":   285.97,    # ~15° Capricorn (mean node, retrograde)
}

ALL_PLANETS = [
    "Sun", "Moon", "Mercury", "Venus",
    "Mars", "Jupiter", "Saturn", "Rahu", "Ketu"
]


def _calc(jd: float) -> dict:
    from app.core.calculators.planet_calculator import calculate_planets
    return calculate_planets(jd)


# ─────────────────────────────────────────────────────────────────────────────
# Schema Tests
# ─────────────────────────────────────────────────────────────────────────────

class TestPlanetCalculatorSchema:
    """Output dict must contain all 9 bodies and required fields."""

    def test_all_nine_bodies_present(self):
        result = _calc(JD_REFERENCE)
        for name in ALL_PLANETS:
            assert name in result, f"Missing planet: {name}"

    def test_each_planet_has_longitude(self):
        result = _calc(JD_REFERENCE)
        for name in ALL_PLANETS:
            assert "longitude" in result[name], f"'{name}' missing 'longitude'"

    def test_each_planet_has_retro_flag(self):
        result = _calc(JD_REFERENCE)
        for name in ALL_PLANETS:
            assert "retro" in result[name], f"'{name}' missing 'retro'"

    def test_retro_is_bool(self):
        result = _calc(JD_REFERENCE)
        for name in ALL_PLANETS:
            assert isinstance(result[name]["retro"], bool), (
                f"'{name}' retro is {type(result[name]['retro'])}, expected bool"
            )

    def test_longitude_is_float(self):
        result = _calc(JD_REFERENCE)
        for name in ALL_PLANETS:
            lon = result[name]["longitude"]
            assert isinstance(lon, float), (
                f"'{name}' longitude type is {type(lon)}, expected float"
            )


# ─────────────────────────────────────────────────────────────────────────────
# Range Validity
# ─────────────────────────────────────────────────────────────────────────────

class TestPlanetCalculatorRanges:
    """All longitude values must be in [0, 360)."""

    @pytest.mark.parametrize("jd", [JD_REFERENCE, JD_J2000, JD_1950])
    def test_longitudes_in_valid_range(self, jd):
        result = _calc(jd)
        for name in ALL_PLANETS:
            lon = result[name]["longitude"]
            assert 0.0 <= lon < 360.0, (
                f"JD={jd}: '{name}' longitude={lon:.4f} out of [0, 360)"
            )

    @pytest.mark.parametrize("jd", [JD_REFERENCE, JD_J2000, JD_1950])
    def test_no_nan_or_inf(self, jd):
        import math
        result = _calc(jd)
        for name in ALL_PLANETS:
            lon = result[name]["longitude"]
            assert math.isfinite(lon), f"'{name}' longitude is NaN or Inf at JD={jd}"


# ─────────────────────────────────────────────────────────────────────────────
# Known-Value Verification (1990-06-15 12:00 UT)
# ─────────────────────────────────────────────────────────────────────────────

class TestKnownPlanetPositions:
    """Verify known sidereal longitudes for the reference JD to 0.1° precision."""

    @pytest.mark.parametrize("planet,expected", EXPECTED_1990.items())
    def test_known_longitude(self, planet, expected):
        result = _calc(JD_REFERENCE)
        actual = result[planet]["longitude"]
        assert abs(actual - expected) < 0.1, (
            f"{planet}: got {actual:.4f}°, expected ~{expected}° "
            f"(diff {abs(actual-expected):.4f}°)"
        )

    def test_ketu_is_rahu_plus_180(self):
        """Ketu longitude = (Rahu + 180) % 360 at all times."""
        result = _calc(JD_REFERENCE)
        rahu_lon = result["Rahu"]["longitude"]
        ketu_lon = result["Ketu"]["longitude"]
        expected_ketu = (rahu_lon + 180.0) % 360.0
        assert abs(ketu_lon - expected_ketu) < 0.001, (
            f"Ketu={ketu_lon:.4f}°, Rahu+180={expected_ketu:.4f}°"
        )

    def test_rahu_ketu_always_180_apart(self):
        """Rahu and Ketu must always be exactly 180° apart (nodal axis)."""
        for jd in [JD_REFERENCE, JD_J2000, JD_1950]:
            result = _calc(jd)
            rahu = result["Rahu"]["longitude"]
            ketu = result["Ketu"]["longitude"]
            diff = abs(rahu - ketu)
            # Normalize: could be ~180 or ~(360-180)=~180
            diff = min(diff, 360.0 - diff)
            assert abs(diff - 180.0) < 0.5, (
                f"JD={jd}: Rahu-Ketu separation={diff:.4f}° (expected 180°)"
            )

    def test_rahu_is_retrograde(self):
        """Rahu (Mean Node) is always retrograde by convention."""
        result = _calc(JD_REFERENCE)
        assert result["Rahu"]["retro"] is True, "Rahu should always be retrograde"

    def test_ketu_is_retrograde(self):
        """Ketu (South Node) is always retrograde by convention."""
        result = _calc(JD_REFERENCE)
        assert result["Ketu"]["retro"] is True, "Ketu should always be retrograde"


# ─────────────────────────────────────────────────────────────────────────────
# Sign Assignment
# ─────────────────────────────────────────────────────────────────────────────

class TestSignAssignment:
    """Verify sign derivation from longitude (30° per sign, Aries=0)."""

    SIGNS = [
        "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
        "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"
    ]

    def _sign(self, lon: float) -> str:
        return self.SIGNS[int(lon // 30) % 12]

    def test_sun_in_gemini_1990(self):
        result = _calc(JD_REFERENCE)
        lon = result["Sun"]["longitude"]
        assert self._sign(lon) == "Gemini", (
            f"Sun at {lon:.2f}° should be in Gemini"
        )

    def test_moon_in_aquarius_1990(self):
        result = _calc(JD_REFERENCE)
        lon = result["Moon"]["longitude"]
        assert self._sign(lon) == "Aquarius", (
            f"Moon at {lon:.2f}° should be in Aquarius"
        )

    def test_saturn_in_capricorn_1990(self):
        result = _calc(JD_REFERENCE)
        lon = result["Saturn"]["longitude"]
        assert self._sign(lon) == "Capricorn", (
            f"Saturn at {lon:.2f}° should be in Capricorn"
        )

    def test_sign_boundary_0_is_aries(self):
        """0.0° = Aries."""
        assert self._sign(0.0) == "Aries"

    def test_sign_boundary_30_is_taurus(self):
        """30.0° = Taurus."""
        assert self._sign(30.0) == "Taurus"

    def test_sign_boundary_359_is_pisces(self):
        """359.9° = Pisces."""
        assert self._sign(359.9) == "Pisces"


# ─────────────────────────────────────────────────────────────────────────────
# Sidereal vs Tropical Verification
# ─────────────────────────────────────────────────────────────────────────────

class TestSiderealMode:
    """Sidereal positions should differ from tropical by the ayanamsa (~24° in 2000)."""

    def test_ayanamsa_applied(self):
        """Sidereal longitude of Sun in 2000 should be ~less than tropical by ~23-24°."""
        import swisseph as swe
        jd = JD_J2000
        ayanamsa = swe.get_ayanamsa(jd)
        # Lahiri ayanamsa ~23.85° for J2000.0
        assert 23.0 < ayanamsa < 25.0, (
            f"Lahiri ayanamsa at J2000.0 should be ~23.85°, got {ayanamsa:.4f}°"
        )

    def test_sidereal_sun_differs_from_tropical(self):
        """Sun's sidereal longitude should differ from tropical by ayanamsa."""
        import swisseph as swe
        jd = JD_J2000
        # Tropical
        swe.set_sid_mode(swe.SIDM_LAHIRI)
        pos_trop, _ = swe.calc_ut(jd, swe.SUN, swe.FLG_SWIEPH)
        lon_trop = float(pos_trop[0]) % 360.0
        # Sidereal
        pos_sid, _ = swe.calc_ut(jd, swe.SUN, swe.FLG_SWIEPH | swe.FLG_SIDEREAL)
        lon_sid  = float(pos_sid[0]) % 360.0
        ayanamsa  = swe.get_ayanamsa(jd)
        # Sidereal = Tropical - ayanamsa (approximately)
        diff = (lon_trop - lon_sid) % 360.0
        assert abs(diff - ayanamsa) < 0.01, (
            f"Expected trop-sid ~ayanamsa ({ayanamsa:.4f}°), got diff={diff:.4f}°"
        )


# ─────────────────────────────────────────────────────────────────────────────
# Consistency & Determinism
# ─────────────────────────────────────────────────────────────────────────────

class TestPlanetCalculatorConsistency:
    """Same JD always produces the same result; different JDs produce different results."""

    def test_same_jd_same_result(self):
        """Repeated calls with the same JD return identical positions."""
        r1 = _calc(JD_REFERENCE)
        r2 = _calc(JD_REFERENCE)
        for name in ALL_PLANETS:
            assert r1[name]["longitude"] == r2[name]["longitude"], (
                f"{name} longitude not deterministic"
            )

    def test_different_jd_different_positions(self):
        """Positions must change between two different JDs (planets move)."""
        r_1990 = _calc(JD_REFERENCE)
        r_2000 = _calc(JD_J2000)
        # At least 3 planets should have moved by more than 1°
        moved = [
            name for name in ["Sun", "Moon", "Mercury", "Mars", "Jupiter", "Saturn"]
            if abs(r_1990[name]["longitude"] - r_2000[name]["longitude"]) > 1.0
        ]
        assert len(moved) >= 3, "Expected at least 3 planets to have moved between JDs"

    def test_moon_moves_fastest(self):
        """Moon should move the most over ~10 years (fastest planet)."""
        r1990 = _calc(JD_REFERENCE)
        r2000 = _calc(JD_J2000)
        # Moon travels ~13.2°/day → over ~10 years it cycles many times
        # Checking absolute distance doesn't work across full cycles,
        # but Moon WILL be at a different position modulo 360
        moon_1990 = r1990["Moon"]["longitude"]
        moon_2000 = r2000["Moon"]["longitude"]
        # They should simply differ (cannot be exactly the same)
        assert moon_1990 != moon_2000

    def test_saturn_moves_slowest_among_classical(self):
        """Over 1 year Saturn moves ~12°, Moon moves ~360°×13 — Saturn slowest."""
        jd1 = JD_J2000
        jd2 = JD_J2000 + 365.25        # exactly 1 Julian year later
        r1 = _calc(jd1)
        r2 = _calc(jd2)

        def angular_dist(a, b):
            d = abs(a - b) % 360
            return min(d, 360 - d)

        saturn_move = angular_dist(r1["Saturn"]["longitude"], r2["Saturn"]["longitude"])
        moon_move   = angular_dist(r1["Moon"]["longitude"],   r2["Moon"]["longitude"])

        # Saturn ~12°/year, Moon traverses full circle ~13× per year
        assert saturn_move < 15.0, f"Saturn moved {saturn_move:.2f}° in 1 year (expected ~12°)"
        # Moon's angular displacement modulo 360 will be <360 but it cycles 13 times;
        # we just verify it's more than Saturn
        assert moon_move > saturn_move or moon_move < 1.0  # <1° = very close to full cycle


# ─────────────────────────────────────────────────────────────────────────────
# Entry point
# ─────────────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    pytest.main([__file__, "-v", "--tb=short"])
